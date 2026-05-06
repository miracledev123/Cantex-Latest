"""CANTEX-SWAP bot worker entrypoint.

Long-lived process that drives all live trading. Shares the database with the
API server, polls the CC-network gas fee, applies all guardrails (gas ceiling,
per-day cap, take-profit / stop-loss, drawdown, gas reserve, random delay
between accounts), and executes a complete 2-leg round trip per eligible
account per tick. Every leg is persisted as a swap row plus an activity log
entry, and the worker writes a heartbeat to ``bot_state`` every tick so the
dashboard can show "WORKER ONLINE" regardless of whether the bot is running
or paused.

Round-trip rules (enforced here):
  * Forward:  USDCx -> CC -> CBTC. Use the full USDCx balance for leg 1; for
    leg 2 use ONLY the CC just received (never the existing CC balance).
  * Reverse:  CBTC -> CC -> USDCx. Same pattern.
  * Cantex DEX requires a 10 CC minimum ticket. If leg 1 yields < 10 CC, the
    worker logs a warning and waits for the next tick instead of executing
    leg 2 with too little CC.
  * The configured ``gas_reserved_cc`` (default 1 CC) is *never* sold. The
    worker refuses to start a round trip unless the wallet already holds at
    least that much CC for Cantex burn fees.
  * If ``max_cc_per_trade > 0`` it caps the CC sold in leg 2.

Concurrency:
  Up to ``MAX_PARALLEL_ACCOUNTS`` accounts are processed simultaneously via
  ``asyncio.gather`` on a ``psycopg_pool.AsyncConnectionPool`` so a fleet of
  40+ accounts can trade in parallel without one slow account blocking the
  others.

To enable live trading you must:
  1. Upload the ``cantex_sdk`` Python source into the project.
  2. Install it: ``uv pip install ./vendor/cantex_sdk`` (or rely on the
     production build script to install it for you).
  3. Optionally set ``CANTEX_BASE_URL`` (defaults to the testnet endpoint).
"""

from __future__ import annotations

import asyncio
import os
import random
import sys
import traceback
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from psycopg_pool import AsyncConnectionPool

from . import db as dbmod
from . import alerts as alertmod
from .crypto import decrypt_secret
from .cantex_client import (
    CantexClient,
    GasGuardrailViolation,
    SwapSubmittedNoConfirmation,
    fetch_network_gas_fee,
    sdk_available,
    CANTEX_SDK_INSTALL_HINT,
    _format_sdk_error,
)


# Cantex DEX minimum ticket size for any swap involving CC.
MIN_CC_TICKET = Decimal("10")

# Hard upper bound on accounts processed concurrently per tick. The user's
# stated requirement is "manage at least 40 accounts at a time", so we run up
# to 50 in parallel and let the connection pool naturally throttle DB I/O.
MAX_PARALLEL_ACCOUNTS = int(os.environ.get("MAX_PARALLEL_ACCOUNTS", "50"))

# Connection pool sizing — most time per account is spent in the Cantex HTTP
# call, not the DB, so a small pool is sufficient even with 40+ accounts.
DB_POOL_MIN = 2
DB_POOL_MAX = int(os.environ.get("DB_POOL_MAX", "12"))


def _dec(v: Any, default: Decimal = Decimal(0)) -> Decimal:
    if v is None:
        return default
    try:
        return Decimal(str(v))
    except Exception:
        return default


_LAST_OFFLINE_LOG = 0.0
_LAST_GAS_HOLD_LOG = 0.0
_LAST_NO_ACCOUNTS_LOG = 0.0
_LAST_BALANCE_ERROR_LOG = 0.0
_LAST_PAUSED_LOG = 0.0

# Cached gas fee from the most recent successful poll. The independent
# heartbeat task uses this so the dashboard's CANTON GAS card stays fresh
# even while the trading loop is mid-batch.
_LAST_GAS_FEE: Decimal | None = None

# Warm-quote cache: while gas is above the ceiling the bot pre-fetches the
# expected swap quote for every account during each balance-refresh tick.
# When gas finally drops, _do_atomic_round_trip finds a fresh quote here and
# skips the pre-flight network call entirely -- saving ~1-2 s of reaction time.
#
# Format: account_id (str) -> {
#   "sell_token": str, "buy_token": str, "sell_amount": Decimal,
#   "quote": dict (from quote_atomic), "t": float (event loop time)
# }
_warm_quotes: dict[str, dict[str, Any]] = {}

# Maximum age of a warm quote before it's considered stale and discarded.
# Two gas-poll cycles is plenty of margin.
WARM_QUOTE_MAX_AGE_SEC = float(os.environ.get("CANTEX_WARM_QUOTE_MAX_AGE_SEC", "8"))

# How often the independent heartbeat task pings the database. Must be well
# below the API's WORKER_HEARTBEAT_TIMEOUT_MS (currently 30s) so the worker
# is shown ONLINE even during long batches of parallel swaps.
HEARTBEAT_INTERVAL_SEC = float(os.environ.get("HEARTBEAT_INTERVAL_SEC", "5"))

# Fast gas-poll task ---------------------------------------------------------
# How often the dedicated gas-watch task re-polls the CC-network gas fee
# between main ticks. 0.5 s gives ~250 ms average detection lag for a gas
# drop without hammering the node. Tunable via env var.
GAS_WATCH_INTERVAL_SEC = float(os.environ.get("CANTEX_GAS_POLL_SEC", "0.5"))
# If the gas watcher hasn't polled within this many seconds it is considered
# stale (crashed / hung).  All swap submissions are deferred until it recovers.
# Set to 6 × the poll interval so a brief asyncio hiccup never false-triggers.
# Increased from * 6 to * 20: the event loop can be stalled for 3-4 s during
# swap execution (DB + SDK round-trips) without the gas watcher actually being
# dead. 10 s still catches a truly crashed watcher while eliminating false
# stale deferral that was blocking most gas-drop opportunities.
_GAS_POLL_STALE_SEC = GAS_WATCH_INTERVAL_SEC * 20  # 10.0 s for the default 0.5 s interval

# Cached values written by tick() and read by _gas_watch_task so the watcher
# can poll gas between ticks without any DB round-trips.
_CACHED_OP_HEX: str | None = None       # probe operator key (first active account)
_CACHED_MAX_GAS: Decimal | None = None  # current max_canton_gas_fee_cc ceiling
_CACHED_BOT_RUNNING: bool = False        # False while paused → watcher stays quiet

# Edge-detector: True while gas is at/below ceiling. The watcher only sets
# the early-wake event on the TRANSITION (above→below), not repeatedly while
# gas stays low. This prevents a tight re-tick loop after a swap fires.
_GAS_WAS_OK: bool = False

# Set by _gas_watch_task when gas first crosses BELOW the ceiling; consumed
# (cleared to None) by tick() after the trading batch completes, so the
# reaction time is recorded at most once per gas-drop event.
_LAST_GAS_DROP_AT: float | None = None    # asyncio loop time of detection
_LAST_GAS_DROP_WALL: datetime | None = None  # UTC wall-clock time of detection

# Tracks when the gas-watch task last successfully polled a gas reading.
# tick() uses this to decide whether to skip its own gas network call (saving
# ~300 ms on the hot-path) or fall back to a fresh poll when the watcher
# hasn't reported recently.
_LAST_GAS_POLL_T: float = 0.0

# Gas fee captured at the exact moment of the last gas-drop event.  Used by
# the grace-window guard: if gas briefly re-ticks above ceiling within a short
# window after the drop, we know gas WAS good and trust swap_atomic's own
# max_gas_cc enforcement rather than blocking the whole trade.
_GAS_FEE_AT_DROP: Decimal | None = None

# How many seconds after a gas-drop event the grace window is active.
# During this window, a minor spike above ceiling (within _GAS_SPIKE_GRACE_TOLERANCE)
# will NOT defer the swap — swap_atomic enforces max_gas_cc at execution time
# so the actual ceiling can never be breached on-chain.
GAS_DROP_GRACE_SEC = float(os.environ.get("CANTEX_GAS_DROP_GRACE_SEC", "5.0"))

# Maximum fraction above the ceiling that is tolerated during the grace window.
# E.g. 0.02 means up to 2 % above ceiling is allowed through to swap_atomic.
# swap_atomic always enforces max_gas_cc; the tolerance only controls our
# pre-filter aggressiveness, not the real execution ceiling.
_GAS_SPIKE_GRACE_TOLERANCE = float(os.environ.get("CANTEX_GAS_SPIKE_GRACE_TOLERANCE", "0.02"))

# Minimal per-account parameters needed to call quote_atomic, populated by
# _refresh_and_warm_quote during gas-high ticks and consumed by the instant
# drop-prefetch tasks fired from _gas_watch_task at the exact moment gas
# crosses below the ceiling.
# Format: account_id -> {op_hex, trading_hex, sell_token, buy_token, sell_amount}
_CACHED_QUOTE_PARAMS: dict[str, dict[str, Any]] = {}


def _now() -> float:
    return asyncio.get_event_loop().time()


_LEG_TOKENS = {
    "USDCx_TO_CC": ("USDCx", "CC"),
    "CC_TO_CBTC": ("CC", "CBTC"),
    "CBTC_TO_CC": ("CBTC", "CC"),
    "CC_TO_USDCx": ("CC", "USDCx"),
}


_LEG_DEFERRED = "deferred"


async def _execute_leg(
    conn: Any,
    client: Any,
    ctx_id: str,
    ctx_name: str,
    leg: str,
    sell_amount: Decimal,
    *,
    max_gas_cc: Decimal | None = None,
    gas_reserved_cc: Decimal | None = None,
    max_slippage_pct: Decimal | None = None,
    original_expected: Decimal | None = None,
) -> tuple[Decimal, Decimal] | str | None:
    """Execute a single leg.

    Returns:
      * ``(received, gas_fee)`` on success.
      * ``_LEG_DEFERRED`` if the swap was held back by the last-moment gas
        ceiling or gas-reserve guardrail (NEVER submitted, no DB row).
      * ``None`` on failure.

    Tolerates ``CantexTimeoutError`` from the SDK by falling back to balance
    reconciliation inside ``client.swap``: if the on-chain swap actually
    landed (the buy-token balance increased) we still record the leg as a
    success so the dashboard counters stay accurate.
    """
    sell_token, buy_token = _LEG_TOKENS[leg]
    _rxn_ms = int((_now() - _LAST_GAS_DROP_AT) * 1000) if _LAST_GAS_DROP_AT is not None else None
    swap_id = await dbmod.insert_pending_swap(conn, ctx_id, ctx_name, leg, sell_amount, _rxn_ms)
    try:
        result = await client.swap(
            sell_token,
            buy_token,
            sell_amount,
            max_gas_cc=max_gas_cc,
            gas_reserved_cc=gas_reserved_cc,
            max_slippage_pct=max_slippage_pct,
            original_expected=original_expected,
        )
    except GasGuardrailViolation as guard:
        # The swap was NEVER submitted -- delete the pending row so the
        # dashboard doesn't show a phantom failure, and bump the global
        # deferred counter so the user sees how often the safety nets fired.
        await dbmod.delete_swap(conn, swap_id)
        await dbmod.increment_state_after_deferred(conn)
        await dbmod.log_activity(
            conn, "info", f"{leg} deferred ({guard.kind}): {guard}", ctx_id, ctx_name,
        )
        return _LEG_DEFERRED
    except SwapSubmittedNoConfirmation as exc:
        # The intent reached Canton but balance confirmation timed out.
        # Leave the DB row as 'pending' -- the runtime reconciler will
        # resolve it within 60-120 s.  Do NOT mark failed; the swap may
        # have already landed on-chain.
        await dbmod.log_activity(
            conn, "warn",
            f"{leg}: swap submitted but confirmation timed out "
            f"({exc}) -- leaving as PENDING for runtime reconciler.",
            ctx_id, ctx_name,
        )
        return None
    except Exception as exc:
        msg = f"{exc.__class__.__name__}: {exc}"
        await dbmod.mark_swap_failed(conn, swap_id, msg)
        await dbmod.log_activity(conn, "error", f"{leg} failed: {msg}", ctx_id, ctx_name)
        return None
    received = result["received"]
    gas = result["gas_fee_cc"]
    reconciled = bool(result.get("reconciled"))
    await dbmod.mark_swap_success(conn, swap_id, received, gas)
    suffix = " [confirmed via balance reconciliation]" if reconciled else ""
    await dbmod.log_activity(
        conn,
        "info",
        f"{leg}: sold {sell_amount} {sell_token}, received {received} {buy_token} "
        f"(gas {gas} CC){suffix}",
        ctx_id,
        ctx_name,
    )
    return received, gas


async def _process_account(
    pool: AsyncConnectionPool,
    account: dict[str, Any],
    settings: dict[str, Any],
) -> bool:
    """Execute a complete 2-leg round trip for one account.

    Acquires its own DB connection from the shared pool so many accounts can
    run in parallel without serialising on a single connection.

    Returns True if any swap was attempted (even if it failed), False if
    the account was skipped entirely.
    """
    global _LAST_OFFLINE_LOG
    ctx_id = str(account["id"])
    ctx_name = account["name"]

    # Per-account stagger so many accounts don't all hit Cantex on the exact
    # same millisecond. However: if we have a fresh warm quote for this account
    # it means the bot was pre-warming while waiting for gas to drop -- the
    # work is already done and we should fire immediately to catch the gas
    # window rather than sleeping away the opportunity.
    warm_for_delay = _warm_quotes.get(ctx_id)
    has_fresh_warm = (
        warm_for_delay is not None
        and (_now() - warm_for_delay["t"]) < WARM_QUOTE_MAX_AGE_SEC
    )
    if not has_fresh_warm:
        min_delay = float(_dec(settings.get("random_delay_min_sec"), Decimal(0)))
        max_delay = float(_dec(settings.get("random_delay_max_sec"), Decimal(0)))
        if max_delay > 0:
            await asyncio.sleep(random.uniform(0, max(min_delay, max_delay)))

    async with pool.connection() as conn:
        if int(account.get("swaps_today") or 0) >= int(settings["max_trades_per_day"]):
            return False

        # Guard: if a previous swap for this account is still pending chain
        # confirmation, do NOT fire another one.  The runtime reconciler will
        # resolve the pending row within 60–120 s; we just wait for it.
        if await dbmod.has_pending_swap_for_account(conn, ctx_id):
            return False

        try:
            operator_hex = decrypt_secret(account["operator_key_enc"])
            trading_hex = decrypt_secret(account["trading_key_enc"])
        except Exception as exc:
            await dbmod.log_activity(
                conn, "error", f"Failed to decrypt account keys: {exc}", ctx_id, ctx_name
            )
            return False

        # On the gas-drop hot-path, _refresh_and_warm_quote() already fetched
        # fresh balances during the last gas-high tick and wrote them to the DB.
        # Reuse them here to skip the extra network call (~300 ms) before the
        # swap. Falls back to a live fetch when no warm cache is available.
        _pre_warm = _warm_quotes.get(ctx_id)  # peek — pop happens in _execute_leg
        _cached_balances: dict[str, Decimal] | None = (
            _pre_warm.get("balances")
            if _pre_warm is not None and (_now() - _pre_warm["t"]) < WARM_QUOTE_MAX_AGE_SEC
            else None
        )
        try:
            async with CantexClient.aopen(operator_hex, trading_hex) as client:
                if _cached_balances is not None:
                    # DB was already updated in the warm phase; skip fetch+write.
                    balances = _cached_balances
                else:
                    balances = await client.balances()
                    await dbmod.update_balances(conn, ctx_id, balances, "ok", None)

                account = await dbmod.rollover_account_if_needed(conn, account, balances["cc"])

                # Daily drawdown.
                drawdown_limit = _dec(settings["daily_drawdown_limit_cc"])
                opening_cc = account.get("opening_cc_today")
                if drawdown_limit > 0 and opening_cc is not None:
                    drawdown = _dec(opening_cc) - balances["cc"]
                    if drawdown >= drawdown_limit:
                        note = f"Daily drawdown {drawdown:.6f} CC reached limit {drawdown_limit} CC"
                        if not (account.get("status_message") or "").lower().startswith("daily drawdown"):
                            await dbmod.set_status_message(conn, ctx_id, note)
                            await dbmod.log_activity(conn, "warn", f"{note}; pausing for the day", ctx_id, ctx_name)
                        return False

                # ---- Gas reserve guard: NEVER touch the reserved CC ----
                # The user's spec: "1 CC must be reserved for burning by Cantex".
                # We refuse to start any round trip if the current CC balance
                # is below the configured reserve, since each leg needs gas
                # paid out of CC. (Round trips themselves only sell freshly
                # received CC, so the existing reserve is preserved.)
                gas_reserve = _dec(settings.get("gas_reserved_cc"), Decimal(0))
                max_gas_now = _dec(settings.get("max_canton_gas_fee_cc"), Decimal(0))

                if gas_reserve > 0 and balances["cc"] < gas_reserve:
                    if (account.get("status_message") or "") != "Gas reserve depleted":
                        await dbmod.set_status_message(
                            conn, ctx_id, "Gas reserve depleted"
                        )
                        await dbmod.log_activity(
                            conn, "warn",
                            f"CC balance {balances['cc']:.4f} below reserved {gas_reserve} CC; "
                            f"holding to preserve gas budget.",
                            ctx_id, ctx_name,
                        )
                    return False

                # ---- Available-CC-for-gas signal ----
                # Gas is paid from CC. Only the CC above the reserve is
                # spendable on gas. If that spendable amount is less than the
                # user's gas ceiling, signal it clearly so the dashboard shows
                # the gap and the user knows to top up CC.
                #
                # Example: balance=1.11 CC, reserve=1.0 CC → available=0.11 CC.
                # Ceiling=0.45 CC → 0.11 < 0.45, so even if gas drops to the
                # ceiling the account still cannot afford it.
                #
                # Hard-block: only when the CURRENT gas fee also exceeds what
                # is available. This lets an ultra-low-gas window (gas < 0.11)
                # still fire; the last-moment guardrail inside swap_atomic will
                # catch it with live numbers if anything slips through.
                available_cc_for_gas = balances["cc"] - gas_reserve
                if max_gas_now > 0 and available_cc_for_gas < max_gas_now:
                    need_more = max_gas_now - available_cc_for_gas
                    note = (
                        f"Low gas budget: {balances['cc']:.4f} − {gas_reserve:.4f} reserve"
                        f" = {available_cc_for_gas:.4f} CC available"
                        f" (ceiling {max_gas_now:.4f} CC, need +{need_more:.4f} CC more)"
                    )
                    if (account.get("status_message") or "") != note:
                        await dbmod.set_status_message(conn, ctx_id, note)
                        await dbmod.log_activity(conn, "warn", note, ctx_id, ctx_name)
                    # Hard-block: current gas also unaffordable → skip this tick.
                    if _LAST_GAS_FEE is not None and available_cc_for_gas < _LAST_GAS_FEE:
                        return False
                else:
                    # Condition resolved — clear any stale low-budget message.
                    if (account.get("status_message") or "").startswith("Low gas budget:"):
                        await dbmod.set_status_message(conn, ctx_id, None)

                # Decide round-trip direction.
                cbtc_held = _dec(account.get("position_cbtc_held"))
                has_cbtc = cbtc_held > 0 or balances["cbtc"] > 0
                has_usdcx = balances["usdcx"] > 0

                # Re-check the gas fee RIGHT BEFORE submitting an atomic
                # swap. The tick gas check happened up to ``fee_watch_interval``
                # ago, plus the per-account random delay above could add more.
                #
                # Grace-window logic: gas-drop events are often shorter than
                # the 0.5 s poll interval, so the watcher may re-poll and
                # see gas back above ceiling before the swap even starts.
                # If we are still within GAS_DROP_GRACE_SEC of the drop AND
                # the spike is within _GAS_SPIKE_GRACE_TOLERANCE of the
                # ceiling, let swap_atomic decide at execution time — it
                # enforces max_gas_cc on-chain so the real ceiling is safe.
                if _LAST_GAS_FEE is not None and max_gas_now > 0 and _LAST_GAS_FEE > max_gas_now:
                    _drop_elapsed = (
                        (_now() - _LAST_GAS_DROP_AT) if _LAST_GAS_DROP_AT is not None
                        else float("inf")
                    )
                    _grace_ceil = max_gas_now * Decimal(str(1 + _GAS_SPIKE_GRACE_TOLERANCE))
                    if _drop_elapsed < GAS_DROP_GRACE_SEC and _LAST_GAS_FEE <= _grace_ceil:
                        await dbmod.log_activity(
                            conn, "info",
                            f"Gas at {_LAST_GAS_FEE} CC is slightly above ceiling "
                            f"{max_gas_now} CC but within grace window "
                            f"({_drop_elapsed:.1f}s since drop, "
                            f"{_GAS_SPIKE_GRACE_TOLERANCE*100:.0f}% tolerance) "
                            f"-- proceeding to swap_atomic",
                            ctx_id, ctx_name,
                        )
                        # Fall through; swap_atomic enforces max_gas_cc at execution
                    else:
                        await dbmod.increment_state_after_deferred(conn)
                        await dbmod.log_activity(
                            conn, "info",
                            f"Deferring swap: gas spiked to {_LAST_GAS_FEE} CC "
                            f"(ceiling {max_gas_now} CC) since the tick started.",
                            ctx_id, ctx_name,
                        )
                        return False

                # Gas watcher staleness guard: if the watcher task has stopped
                # updating _LAST_GAS_FEE (crashed / event-loop starvation) we
                # have no reliable gas reading and must not submit blind.
                if _LAST_GAS_POLL_T > 0 and (_now() - _LAST_GAS_POLL_T) > _GAS_POLL_STALE_SEC:
                    await dbmod.log_activity(
                        conn, "warn",
                        f"Deferring swap: gas watcher stale "
                        f"({_now() - _LAST_GAS_POLL_T:.1f}s since last poll, "
                        f"threshold {_GAS_POLL_STALE_SEC:.1f}s) -- waiting for recovery",
                        ctx_id, ctx_name,
                    )
                    return False

                # When ``max_cc_per_trade`` is set we MUST route through the
                # manual 2-leg path: the atomic multi-hop endpoint executes
                # the entire route in one transaction and gives us no way to
                # cap the intermediate CC sold. The manual path lets us
                # apply the cap precisely between leg 1 and leg 2.
                cc_cap = _dec(settings.get("max_cc_per_trade"), Decimal(0))
                use_manual = cc_cap > 0

                if has_cbtc:
                    # Reverse: CBTC -> USDCx in ONE atomic multi-hop swap
                    # (Cantex routes via CC internally).
                    # Always use the FULL wallet CBTC balance so manually added
                    # CBTC and accumulated balances from prior cycles are all
                    # included -- not just the portion tracked by position_cbtc_held.
                    sell1 = balances["cbtc"]
                    if sell1 <= 0:
                        return False
                    if use_manual:
                        return await _do_manual_round_trip(
                            conn, client, ctx_id, ctx_name, account, settings,
                            leg1="CBTC_TO_CC", leg2="CC_TO_USDCx",
                            sell_amount_leg1=sell1, current_cc_balance=balances["cc"],
                        )
                    return await _do_atomic_round_trip(
                        conn, client, ctx_id, ctx_name, account, settings,
                        sell_token="CBTC", buy_token="USDCx", sell_amount=sell1,
                        manual_legs=("CBTC_TO_CC", "CC_TO_USDCx"),
                        current_cc_balance=balances["cc"],
                    )

                if has_usdcx:
                    # Forward: USDCx -> CBTC in ONE atomic multi-hop swap
                    # (Cantex routes via CC internally).
                    sell1 = balances["usdcx"]
                    if use_manual:
                        return await _do_manual_round_trip(
                            conn, client, ctx_id, ctx_name, account, settings,
                            leg1="USDCx_TO_CC", leg2="CC_TO_CBTC",
                            sell_amount_leg1=sell1, current_cc_balance=balances["cc"],
                        )
                    return await _do_atomic_round_trip(
                        conn, client, ctx_id, ctx_name, account, settings,
                        sell_token="USDCx", buy_token="CBTC", sell_amount=sell1,
                        manual_legs=("USDCx_TO_CC", "CC_TO_CBTC"),
                        current_cc_balance=balances["cc"],
                    )

                # No USDCx and no CBTC. If there is leftover CC from a prior
                # half-completed round trip (>= 10 CC + reserve), sweep it
                # into CBTC so the bot can resume the cycle.
                if balances["cc"] >= MIN_CC_TICKET + gas_reserve:
                    spendable_cc = balances["cc"] - gas_reserve
                    if spendable_cc >= MIN_CC_TICKET:
                        await dbmod.log_activity(
                            conn, "info",
                            f"Sweeping leftover {spendable_cc} CC into CBTC to recover round trip "
                            f"(reserved {gas_reserve} CC for gas)",
                            ctx_id, ctx_name,
                        )
                        max_gas_now = _dec(settings.get("max_canton_gas_fee_cc"), Decimal(0))
                        max_slip = _dec(settings.get("max_slippage_pct"), Decimal(0))
                        res = await _execute_leg(
                            conn, client, ctx_id, ctx_name, "CC_TO_CBTC", spendable_cc,
                            max_gas_cc=max_gas_now or None,
                            gas_reserved_cc=gas_reserve or None,
                            max_slippage_pct=max_slip or None,
                            # No pre-flight quote on the sweep path -- the
                            # slippage check inside swap() will skip cleanly
                            # when original_expected is None.
                            original_expected=None,
                        )
                        if isinstance(res, tuple):
                            received, _ = res
                            await dbmod.increment_account_after_swap(
                                conn, ctx_id, Decimal(0), received,
                            )
                            await dbmod.increment_state_after_swap(conn)
                            return True
                        # Deferred or failed -- nothing further this tick.
                        return res is not None
                return False

        except RuntimeError as exc:
            msg = str(exc)
            await dbmod.update_balances(
                conn,
                ctx_id,
                {
                    "usdcx": _dec(account.get("balance_usdcx")),
                    "cc": _dec(account.get("balance_cc")),
                    "cbtc": _dec(account.get("balance_cbtc")),
                },
                "error",
                msg,
            )
            if _now() - _LAST_OFFLINE_LOG > 60:
                await dbmod.log_activity(conn, "warn", f"Cannot reach Cantex: {msg}", ctx_id, ctx_name)
                _LAST_OFFLINE_LOG = _now()
            return False
        except Exception as exc:
            await dbmod.log_activity(
                conn, "error", f"Unexpected error: {exc.__class__.__name__}: {exc}", ctx_id, ctx_name
            )
            return False


async def _do_atomic_round_trip(
    conn: Any,
    client: Any,
    ctx_id: str,
    ctx_name: str,
    account: dict[str, Any],
    settings: dict[str, Any],
    *,
    sell_token: str,
    buy_token: str,
    sell_amount: Decimal,
    manual_legs: tuple[str, str],
    current_cc_balance: Decimal,
) -> bool:
    """Execute ONE atomic multi-hop swap (sell_token -> buy_token).

    Cantex's swap intent endpoint auto-routes via CC internally, so a single
    submission produces ONE transaction on Cantex history that expands to two
    inner pool legs (USDCx<->CC and CC<->CBTC). This is what the user's
    friend's bot does and is the correct way to use the API for paired
    tokens that don't share a direct pool.

    Guardrails enforced here (no submission happens if any fail):
      * ``max_canton_gas_fee_cc`` -- both pre-flight (this function) AND
        last-moment (inside ``client.swap_atomic``) on a fresh quote.
      * ``gas_reserved_cc`` -- last-moment (inside ``client.swap_atomic``)
        with the live CC balance, so paying gas can never push the wallet
        below the reserve.
      * ``take_profit_pct`` / ``stop_loss_pct`` -- only on the closing leg
        (CBTC -> USDCx) using the quoted USDCx output vs the recorded
        ``position_usdcx_spent`` from the prior forward leg.

    If the atomic call fails (e.g. no route, or temporary error), we fall
    back to the legacy two-submission manual chain so the bot keeps trading.
    Counts as ONE swap toward the daily cap either way.
    """
    label = f"{sell_token}_TO_{buy_token}"

    # Pre-flight: quote the REAL multi-hop route (not the cheap CC->CBTC
    # network probe used for the dashboard heartbeat). The chain charges
    # whatever this quote says, so it is the only fair number to compare
    # against the user's gas-fee ceiling. Skip the swap entirely if it is
    # too expensive -- and do NOT insert a pending row, so deferred swaps
    # don't pollute the dashboard with phantom failures.
    #
    # FAST-PATH: if a warm pre-quote was fetched while the bot was waiting for
    # gas to drop, reuse it here and skip the network call entirely.  The
    # last-moment requote inside ``swap_atomic`` still runs for safety.
    max_gas_now = _dec(settings.get("max_canton_gas_fee_cc"), Decimal(0))
    gas_reserve = _dec(settings.get("gas_reserved_cc"), Decimal(0))
    max_slip = _dec(settings.get("max_slippage_pct"), Decimal(0))

    # Check for a warm pre-fetched quote (written during gas-high ticks).
    # A hit skips BOTH the pre-flight call here AND the last-moment requote
    # inside swap_atomic -- the only remaining pre-submit work becomes a
    # single balances() snapshot (~0.5 s) rather than parallel(quote+balances)
    # (~1-2 s), cutting total reaction time by another ~1 s.
    warm = _warm_quotes.pop(ctx_id, None)  # consume -- never reuse for the next tick
    _warm_quote_for_swap: dict[str, Any] | None = None  # forwarded to swap_atomic
    if (
        warm is not None
        and (_now() - warm["t"]) < WARM_QUOTE_MAX_AGE_SEC
        and warm.get("sell_token") == sell_token
        and warm.get("buy_token") == buy_token
    ):
        pre_quote = warm["quote"]
        _warm_quote_for_swap = warm["quote"]
        await dbmod.log_activity(
            conn, "info",
            f"Atomic {label}: warm quote hit (age {_now() - warm['t']:.1f}s) "
            f"-- skipping pre-flight and last-moment requote",
            ctx_id, ctx_name,
        )
        try:
            await dbmod.increment_warm_hit(conn)
        except Exception:
            pass
    else:
        try:
            await dbmod.increment_warm_miss(conn)
        except Exception:
            pass
        try:
            pre_quote = await client.quote_atomic(sell_token, buy_token, sell_amount)
        except Exception as exc:
            await dbmod.log_activity(
                conn, "warn",
                f"Atomic {label} pre-quote failed ({exc.__class__.__name__}: {exc}); "
                f"falling back to manual 2-leg chain",
                ctx_id, ctx_name,
            )
            leg1, leg2 = manual_legs
            return await _do_manual_round_trip(
                conn, client, ctx_id, ctx_name, account, settings,
                leg1=leg1, leg2=leg2, sell_amount_leg1=sell_amount,
                current_cc_balance=current_cc_balance,
            )

    quoted_gas = _dec(pre_quote.get("gas_fee_cc"), Decimal(0))
    quoted_out = _dec(pre_quote.get("expected"), Decimal(0))

    # Safety: if the quote returned gas=0 but a ceiling is configured, the
    # ceiling check below would silently pass (0 > ceiling is always False).
    # Force a fresh requote so we have a real gas number before proceeding.
    if quoted_gas == 0 and max_gas_now > 0:
        _was_warm = _warm_quote_for_swap is not None
        await dbmod.log_activity(
            conn, "warn",
            f"Atomic {label}: {'warm ' if _was_warm else ''}quote returned gas=0 "
            f"(SDK fee field may differ for {label} direction) -- "
            f"requoting to get real gas before ceiling check",
            ctx_id, ctx_name,
        )
        try:
            _fresh0 = await client.quote_atomic(sell_token, buy_token, sell_amount)
            _fresh_gas0 = _dec(_fresh0.get("gas_fee_cc"), Decimal(0))
            if _fresh_gas0 > 0:
                quoted_gas = _fresh_gas0
                quoted_out = _dec(_fresh0.get("expected"), quoted_out)
                _warm_quote_for_swap = _fresh0
            else:
                await dbmod.log_activity(
                    conn, "warn",
                    f"Atomic {label}: fresh requote also returned gas=0 -- "
                    f"proceeding; gas ceiling cannot be pre-screened for this route. "
                    f"Check bot worker logs for SDK diagnostics.",
                    ctx_id, ctx_name,
                )
        except Exception as _exc0:
            await dbmod.log_activity(
                conn, "warn",
                f"Atomic {label}: gas=0 requote failed ({_exc0.__class__.__name__}: {_exc0}) "
                f"-- proceeding without gas ceiling pre-check",
                ctx_id, ctx_name,
            )

    if max_gas_now > 0 and quoted_gas > max_gas_now:
        # Warm-quote fast path: the cached gas_fee_cc was recorded BEFORE the
        # gas drop event, so it reflects gas conditions from a gas-HIGH tick.
        # Deferring on that stale value would waste every gas-drop opportunity.
        # Instead, requote NOW to get the real current route gas and decide
        # with live data. If the requote also fails the ceiling, then defer.
        if _warm_quote_for_swap is not None:
            await dbmod.log_activity(
                conn, "info",
                f"Atomic {label}: warm quote gas {quoted_gas:.4f} CC > ceiling "
                f"{max_gas_now} CC (quote predates gas drop) -- requoting for "
                f"current route gas",
                ctx_id, ctx_name,
            )
            try:
                fresh = await client.quote_atomic(sell_token, buy_token, sell_amount)
                quoted_gas = _dec(fresh.get("gas_fee_cc"), Decimal(0))
                quoted_out = _dec(fresh.get("expected"), quoted_out)
                _warm_quote_for_swap = fresh  # forward fresh quote to swap_atomic
            except Exception as exc:
                await dbmod.increment_state_after_deferred(conn)
                await dbmod.log_activity(
                    conn, "info",
                    f"Deferring {label}: warm quote gas stale; fresh requote failed "
                    f"({exc.__class__.__name__}: {exc})",
                    ctx_id, ctx_name,
                )
                return False
            # Re-check the ceiling with the fresh route gas.
            if max_gas_now > 0 and quoted_gas > max_gas_now:
                # Grace-window: the fresh requote itself takes ~0.5-1 s.
                # If we are still within GAS_DROP_GRACE_SEC of the drop and
                # the route gas is within tolerance, null out the prefetched
                # quote so swap_atomic does a live last-moment quote at
                # submission (which may be fresher and below ceiling).
                # This avoids throwing away the trade on a stale requote.
                _drop_elapsed2 = (
                    (_now() - _LAST_GAS_DROP_AT) if _LAST_GAS_DROP_AT is not None
                    else float("inf")
                )
                _grace_ceil2 = max_gas_now * Decimal(str(1 + _GAS_SPIKE_GRACE_TOLERANCE))
                if _drop_elapsed2 < GAS_DROP_GRACE_SEC and quoted_gas <= _grace_ceil2:
                    await dbmod.log_activity(
                        conn, "info",
                        f"Atomic {label}: fresh route gas {quoted_gas:.4f} CC slightly "
                        f"above ceiling {max_gas_now} CC but within grace window "
                        f"({_drop_elapsed2:.1f}s since drop) -- clearing prefetched "
                        f"quote so swap_atomic uses live last-moment quote",
                        ctx_id, ctx_name,
                    )
                    # Clear warm quote so swap_atomic fetches its own live quote
                    _warm_quote_for_swap = None
                    # Fall through to submission
                else:
                    await dbmod.increment_state_after_deferred(conn)
                    await dbmod.log_activity(
                        conn, "info",
                        f"Deferring {label}: fresh route gas {quoted_gas:.4f} CC still "
                        f"exceeds ceiling {max_gas_now} CC",
                        ctx_id, ctx_name,
                    )
                    return False
            await dbmod.log_activity(
                conn, "info",
                f"Atomic {label}: fresh route gas {quoted_gas:.4f} CC is within "
                f"ceiling {max_gas_now} CC -- proceeding",
                ctx_id, ctx_name,
            )
        else:
            await dbmod.increment_state_after_deferred(conn)
            await dbmod.log_activity(
                conn, "info",
                f"Deferring {label}: route gas {quoted_gas:.4f} CC exceeds "
                f"ceiling {max_gas_now} CC",
                ctx_id, ctx_name,
            )
            return False

    # Pre-flight gas-reserve check. ``swap_atomic`` re-checks this on a
    # fresh quote/balance just before submission, but doing it here too
    # avoids inserting a pending swap row only to delete it.
    if gas_reserve > 0 and current_cc_balance - quoted_gas < gas_reserve:
        await dbmod.increment_state_after_deferred(conn)
        await dbmod.log_activity(
            conn, "info",
            f"Deferring {label}: paying {quoted_gas} CC in gas would leave "
            f"{current_cc_balance - quoted_gas} CC, below {gas_reserve} CC reserve",
            ctx_id, ctx_name,
        )
        return False

    # Take-profit / stop-loss gating on the closing leg (CBTC -> USDCx).
    if buy_token == "USDCx":
        if await _check_profit_loss_gate(
            conn, ctx_id, ctx_name, account, settings,
            quoted_usdcx_out=quoted_out, label=label,
        ):
            return False

    # Final gas-watcher guard — last line of defence immediately before the
    # intent is submitted.  Catches two failure modes:
    #   1. Gas spiked AFTER the pre-flight ceiling check above (e.g. during
    #      the per-account stagger delay or a slow DB round-trip).
    #   2. USDCx→CBTC direction where quote_atomic returns gas=0 (SDK bug),
    #      causing the ceiling check above to silently pass even when the real
    #      network gas exceeds the ceiling.  _LAST_GAS_FEE is always the correct
    #      current network fee regardless of route direction.
    #
    # Grace-window: same logic as _process_account's pre-check above.
    # swap_atomic is called with max_gas_cc so the ceiling is enforced at
    # execution time regardless of what we decide here.
    if _LAST_GAS_FEE is not None and max_gas_now > 0 and _LAST_GAS_FEE > max_gas_now:
        _drop_elapsed3 = (
            (_now() - _LAST_GAS_DROP_AT) if _LAST_GAS_DROP_AT is not None
            else float("inf")
        )
        _grace_ceil3 = max_gas_now * Decimal(str(1 + _GAS_SPIKE_GRACE_TOLERANCE))
        if _drop_elapsed3 < GAS_DROP_GRACE_SEC and _LAST_GAS_FEE <= _grace_ceil3:
            await dbmod.log_activity(
                conn, "info",
                f"Gas watcher at {_LAST_GAS_FEE:.4f} CC slightly above ceiling "
                f"{max_gas_now:.4f} CC but within grace window "
                f"({_drop_elapsed3:.1f}s since drop) -- submitting; "
                f"swap_atomic enforces max_gas_cc at execution",
                ctx_id, ctx_name,
            )
            # Fall through — swap_atomic will enforce max_gas_cc on Canton
        else:
            await dbmod.increment_state_after_deferred(conn)
            await dbmod.log_activity(
                conn, "info",
                f"Deferring {label}: gas watcher reports {_LAST_GAS_FEE:.4f} CC "
                f"above ceiling {max_gas_now:.4f} CC -- not submitting",
                ctx_id, ctx_name,
            )
            return False

    # Staleness guard: if the watcher hasn't polled recently it may have
    # crashed, giving us a dangerously stale gas reading.  Defer rather than
    # submit blind.  _LAST_GAS_POLL_T == 0.0 means the worker just started
    # and the watcher hasn't run yet -- also defer in that case.
    if _LAST_GAS_POLL_T == 0.0 or (_now() - _LAST_GAS_POLL_T) > _GAS_POLL_STALE_SEC:
        await dbmod.increment_state_after_deferred(conn)
        await dbmod.log_activity(
            conn, "warn",
            f"Deferring {label}: gas watcher stale "
            f"({_now() - _LAST_GAS_POLL_T:.1f}s since last poll, "
            f"threshold {_GAS_POLL_STALE_SEC:.1f}s) -- not submitting blind",
            ctx_id, ctx_name,
        )
        return False

    _rxn_ms = int((_now() - _LAST_GAS_DROP_AT) * 1000) if _LAST_GAS_DROP_AT is not None else None
    swap_id = await dbmod.insert_pending_swap(conn, ctx_id, ctx_name, label, sell_amount, _rxn_ms)
    try:
        result = await client.swap_atomic(
            sell_token,
            buy_token,
            sell_amount,
            max_gas_cc=(max_gas_now or None),
            gas_reserved_cc=(gas_reserve or None),
            max_slippage_pct=(max_slip or None),
            original_expected=quoted_out if quoted_out > 0 else None,
            prefetched_quote=_warm_quote_for_swap,
        )
    except GasGuardrailViolation as guard:
        # Live quote/balance breached the ceiling, the reserve, or the
        # slippage tolerance at the very last moment. The swap was NEVER
        # submitted, so we delete the pending row, bump the deferred
        # counter, and try again on the next tick.
        await dbmod.delete_swap(conn, swap_id)
        await dbmod.increment_state_after_deferred(conn)
        await dbmod.log_activity(
            conn, "info",
            f"{label} deferred at submission ({guard.kind}): {guard}",
            ctx_id, ctx_name,
        )
        return False
    except SwapSubmittedNoConfirmation as exc:
        # The intent was sent to Cantex but balance reconciliation timed out.
        # Critically: the swap MAY HAVE ALREADY LANDED on-chain (confirmed by
        # the user's own screenshots).  Do NOT mark it failed and do NOT retry
        # via the manual 2-leg path — both would be wrong.
        #
        # Leave the DB row as 'pending' and kick the runtime reconciler
        # immediately (fire-and-forget task) so the dashboard updates in
        # ~10-20 s instead of waiting for the next 10 s reconcile cycle.
        await dbmod.log_activity(
            conn, "warn",
            f"Atomic {label}: swap submitted but confirmation timed out "
            f"({exc}) -- leaving as PENDING; triggering immediate reconcile check.",
            ctx_id, ctx_name,
        )
        asyncio.create_task(
            _resolve_pending_swap(pool, {"id": swap_id, "leg": label,
                                         "sell_amount": sell_amount,
                                         "account_id": ctx_id,
                                         "account_name": ctx_name,
                                         "age_sec": 0.0}),
            name=f"immediate-reconcile-{swap_id[:8]}",
        )
        return False
    except Exception as exc:
        msg = f"{exc.__class__.__name__}: {exc}"
        await dbmod.mark_swap_failed(conn, swap_id, msg)
        await dbmod.log_activity(
            conn, "warn",
            f"Atomic {label} failed ({msg}); falling back to manual 2-leg chain",
            ctx_id, ctx_name,
        )
        leg1, leg2 = manual_legs
        return await _do_manual_round_trip(
            conn, client, ctx_id, ctx_name, account, settings,
            leg1=leg1, leg2=leg2, sell_amount_leg1=sell_amount,
            current_cc_balance=current_cc_balance,
        )

    received = result["received"]
    gas = result["gas_fee_cc"]
    pools = int(result.get("pools_used", 0) or 0)
    await dbmod.mark_swap_success(conn, swap_id, received, gas)
    pool_note = f"{pools}-pool route" if pools else "atomic"
    await dbmod.log_activity(
        conn, "info",
        f"{label}: sold {sell_amount} {sell_token}, received {received} {buy_token} "
        f"({pool_note}, gas {gas} CC)",
        ctx_id, ctx_name,
    )

    if buy_token == "CBTC":
        new_usdcx_spent = sell_amount
        new_cbtc_held = received
    else:  # closing the round trip back to USDCx
        new_usdcx_spent = Decimal(0)
        new_cbtc_held = Decimal(0)
    await dbmod.increment_account_after_swap(
        conn, ctx_id, new_usdcx_spent, new_cbtc_held,
    )
    await dbmod.increment_state_after_swap(conn)
    return True


async def _check_profit_loss_gate(
    conn: Any,
    ctx_id: str,
    ctx_name: str,
    account: dict[str, Any],
    settings: dict[str, Any],
    *,
    quoted_usdcx_out: Decimal,
    label: str,
) -> bool:
    """Apply ``take_profit_pct`` / ``stop_loss_pct`` to the closing leg.

    Returns True to DEFER the swap, False to proceed.

    Logic (matches the description in the Settings UI):
      * If stop_loss_pct > 0 and the loss vs ``position_usdcx_spent`` is
        worse than -stop_loss_pct, sell immediately (overrides take-profit).
      * Else if take_profit_pct > 0 and the gain is below take_profit_pct,
        defer.
      * Otherwise, proceed normally.

    If we have no recorded ``position_usdcx_spent`` (e.g. the bot was just
    set up and the wallet already had cBTC), we cannot compute a P/L --
    skip the gate and let the trade run.
    """
    spent = _dec(account.get("position_usdcx_spent"), Decimal(0))
    if spent <= 0 or quoted_usdcx_out <= 0:
        return False

    take_profit_pct = _dec(settings.get("take_profit_pct"), Decimal(0))
    stop_loss_pct = _dec(settings.get("stop_loss_pct"), Decimal(0))
    if take_profit_pct <= 0 and stop_loss_pct <= 0:
        return False

    # P/L expressed in percent of the originally spent USDCx.
    pnl_pct = (quoted_usdcx_out - spent) / spent * Decimal(100)

    # Stop-loss overrides take-profit and forces the trade through.
    if stop_loss_pct > 0 and pnl_pct <= -stop_loss_pct:
        await dbmod.log_activity(
            conn, "warn",
            f"{label}: stop-loss triggered ({pnl_pct:.2f}% vs "
            f"-{stop_loss_pct}% threshold) -- selling now",
            ctx_id, ctx_name,
        )
        return False

    # Take-profit not yet met -- hold for a better quote.
    if take_profit_pct > 0 and pnl_pct < take_profit_pct:
        await dbmod.log_activity(
            conn, "info",
            f"{label} held: P/L {pnl_pct:.2f}% below take-profit "
            f"{take_profit_pct}% (would receive {quoted_usdcx_out} USDCx, "
            f"originally spent {spent} USDCx)",
            ctx_id, ctx_name,
        )
        return True

    return False


async def _do_manual_round_trip(
    conn: Any,
    client: Any,
    ctx_id: str,
    ctx_name: str,
    account: dict[str, Any],
    settings: dict[str, Any],
    *,
    leg1: str,
    leg2: str,
    sell_amount_leg1: Decimal,
    current_cc_balance: Decimal = Decimal(0),
) -> bool:
    """Manual 2-leg fallback (and primary path when ``max_cc_per_trade > 0``).

    Runs leg 1 + leg 2 back-to-back as two separate intent submissions, so
    we can apply ``max_cc_per_trade`` precisely between the legs. Each leg
    re-quotes immediately before submission and refuses to send if the
    user's gas-fee ceiling or gas-reserve floor would be breached.
    Counts as ONE swap toward the daily cap.
    """
    max_gas = _dec(settings.get("max_canton_gas_fee_cc"), Decimal(0)) or None
    gas_reserve = _dec(settings.get("gas_reserved_cc"), Decimal(0)) or None
    max_slip = _dec(settings.get("max_slippage_pct"), Decimal(0)) or None

    # ---- Leg 1 ----
    # Pre-flight quote so swap() can compare a fresh re-quote against this
    # baseline and enforce ``max_slippage_pct``. A failed quote is non-fatal:
    # we proceed without slippage protection rather than blocking the trade,
    # since the per-leg gas-ceiling and gas-reserve checks are still active.
    leg1_sell_token, leg1_buy_token = _LEG_TOKENS[leg1]
    leg1_pre_expected: Decimal | None = None
    if max_slip is not None:
        try:
            q1 = await client.quote_atomic(leg1_sell_token, leg1_buy_token, sell_amount_leg1)
            v = _dec(q1.get("expected"), Decimal(0))
            leg1_pre_expected = v if v > 0 else None
        except Exception:
            leg1_pre_expected = None

    res1 = await _execute_leg(
        conn, client, ctx_id, ctx_name, leg1, sell_amount_leg1,
        max_gas_cc=max_gas, gas_reserved_cc=gas_reserve,
        max_slippage_pct=max_slip, original_expected=leg1_pre_expected,
    )
    if res1 is None:
        return True
    if res1 == _LEG_DEFERRED:
        # Nothing was submitted; try again next tick.
        return False
    received_cc, _gas1 = res1  # type: ignore[misc]

    # Track partial state immediately so a crash between legs doesn't lose info.
    if leg1 == "USDCx_TO_CC":
        await _record_partial_progress(
            conn, ctx_id, sell_amount_leg1, _dec(account.get("position_cbtc_held"))
        )
    elif leg1 == "CBTC_TO_CC":
        await _record_partial_progress(
            conn, ctx_id, _dec(account.get("position_usdcx_spent")), Decimal(0)
        )

    # Apply max-CC-per-trade cap (0 = unlimited).
    leg2_sell = received_cc
    cap = _dec(settings.get("max_cc_per_trade"), Decimal(0))
    if cap > 0 and leg2_sell > cap:
        await dbmod.log_activity(
            conn, "info",
            f"Capping leg 2 at {cap} CC (received {received_cc:.6f} CC, max-per-trade)",
            ctx_id, ctx_name,
        )
        leg2_sell = cap

    # Enforce the 10 CC minimum ticket before executing leg 2.
    if leg2_sell < MIN_CC_TICKET:
        await dbmod.log_activity(
            conn, "warn",
            f"Holding leg 2: only {leg2_sell:.6f} CC eligible from {leg1}, "
            f"below the 10 CC minimum. Will retry next cycle.",
            ctx_id, ctx_name,
        )
        return True

    # Take-profit / stop-loss gating on the closing leg (CC -> USDCx).
    # We need a quote for leg 2 to know the expected USDCx output -- and
    # we reuse the same quote as the slippage baseline for ``swap()``.
    leg2_sell_token, leg2_buy_token = _LEG_TOKENS[leg2]
    leg2_pre_expected: Decimal | None = None
    try:
        leg2_quote = await client.quote_atomic(leg2_sell_token, leg2_buy_token, leg2_sell)
        v = _dec(leg2_quote.get("expected"), Decimal(0))
        leg2_pre_expected = v if v > 0 else None
    except Exception:
        leg2_pre_expected = None
    if leg2 == "CC_TO_USDCx" and leg2_pre_expected is not None and await _check_profit_loss_gate(
        conn, ctx_id, ctx_name, account, settings,
        quoted_usdcx_out=leg2_pre_expected, label=leg2,
    ):
        # Leg 1 has already converted USDCx (or CBTC) into CC. We hold
        # leg 2 here; the next tick will see the leftover CC as a
        # half-completed round trip and resume cleanly.
        return True

    # Execute leg 2 with EXACTLY the eligible CC (per user spec).
    res2 = await _execute_leg(
        conn, client, ctx_id, ctx_name, leg2, leg2_sell,
        max_gas_cc=max_gas, gas_reserved_cc=gas_reserve,
        max_slippage_pct=max_slip, original_expected=leg2_pre_expected,
    )
    if res2 is None:
        return True
    if res2 == _LEG_DEFERRED:
        # Leg 2 deferred -- the leftover CC will be resumed next tick by
        # the leftover-sweep path in _process_account.
        return True
    received_buy2, _gas2 = res2  # type: ignore[misc]

    # Account daily-cap counter: one round trip = one trade against the cap.
    # State all-time counter: count=2 because two individual legs completed.
    if leg2 == "CC_TO_CBTC":
        new_usdcx_spent = sell_amount_leg1
        new_cbtc_held = received_buy2
    else:  # CC_TO_USDCx
        new_usdcx_spent = Decimal(0)
        new_cbtc_held = Decimal(0)
    await dbmod.increment_account_after_swap(conn, ctx_id, new_usdcx_spent, new_cbtc_held)
    await dbmod.increment_state_after_swap(conn, count=2)
    return True


async def _record_partial_progress(
    conn: Any, account_id: str, usdcx_spent: Decimal, cbtc_held: Decimal
) -> None:
    """Persist position fields without incrementing swap counters."""
    async with conn.cursor() as cur:
        await cur.execute(
            "UPDATE accounts SET position_usdcx_spent = %s, position_cbtc_held = %s "
            "WHERE id = %s",
            (usdcx_spent, cbtc_held, account_id),
        )


async def tick(pool: AsyncConnectionPool) -> float:
    global _LAST_OFFLINE_LOG, _LAST_GAS_HOLD_LOG, _LAST_NO_ACCOUNTS_LOG, _LAST_PAUSED_LOG, _LAST_GAS_FEE
    global _LAST_GAS_DROP_AT, _LAST_GAS_DROP_WALL

    async with pool.connection() as conn:
        settings = await dbmod.fetch_settings(conn)
        state = await dbmod.fetch_state(conn)
        state = await dbmod.rollover_state_if_needed(conn, state)

        accounts = await dbmod.fetch_active_accounts(conn)
        # Even when paused we still need ONE account to poll the gas fee.
        all_accounts = accounts
        if not all_accounts:
            async with conn.cursor() as cur:
                await cur.execute("SELECT * FROM accounts ORDER BY created_at LIMIT 1")
                row = await cur.fetchone()
                if row:
                    all_accounts = [row]

        # Manual balance sync request: if the dashboard user pressed "Force Sync
        # Balances", the API sets sync_balances_requested_at in bot_state.
        # We check it here (before the gas poll) so it fires on every tick
        # regardless of whether the bot is running or gas is above ceiling.
        _sync_req = state.get("sync_balances_requested_at")
        if _sync_req is not None:
            from datetime import timezone as _tz
            _sync_dt = _sync_req if _sync_req.tzinfo else _sync_req.replace(tzinfo=_tz.utc)
            _sync_age = (datetime.now(_tz.utc) - _sync_dt).total_seconds()
            if _sync_age < 60:
                await dbmod.clear_sync_balances_request(conn)
                _all_accts_for_sync = await dbmod.fetch_active_accounts(conn)
                if _all_accts_for_sync:
                    await asyncio.gather(
                        *(_refresh_balances_only(pool, acc) for acc in _all_accts_for_sync),
                        return_exceptions=True,
                    )
                    await dbmod.log_activity(
                        conn, "info",
                        f"Manual balance sync complete ({len(_all_accts_for_sync)} account(s) refreshed).",
                    )

        # Gas fee: always poll (even when paused) so the dashboard shows it live.
        gas_fee: Decimal | None = None
        gas_error: str | None = None
        if sdk_available() and all_accounts:
            try:
                op_hex = decrypt_secret(all_accounts[0]["operator_key_enc"])
            except Exception as exc:
                gas_error = (
                    f"Cannot decrypt operator key for account "
                    f"'{all_accounts[0]['name']}': {exc}"
                )
            else:
                # Cache for the fast gas-watch task so it can poll between
                # ticks without a DB round-trip.
                global _CACHED_OP_HEX
                _CACHED_OP_HEX = op_hex
                # If the gas-watch task polled successfully within its last
                # 3 cycles, reuse that reading instead of issuing a redundant
                # network call. On the gas-drop hot-path this skips ~300 ms
                # of round-trip latency. Falls back to a fresh poll when the
                # watcher hasn't reported recently (e.g. SDK unavailable).
                if (
                    _LAST_GAS_FEE is not None
                    and _LAST_GAS_POLL_T > 0
                    and (_now() - _LAST_GAS_POLL_T) < GAS_WATCH_INTERVAL_SEC * 3
                ):
                    gas_fee = _LAST_GAS_FEE
                else:
                    gas_fee, gas_error = await fetch_network_gas_fee(op_hex)

        # Cache for the independent heartbeat task so the dashboard keeps
        # showing the current gas fee while the trading batch is in flight.
        if gas_fee is not None:
            _LAST_GAS_FEE = gas_fee

        # Heartbeat ALWAYS goes through, regardless of running/paused state.
        # (The independent heartbeat task also writes this every few seconds
        # so the worker stays ONLINE during long swap batches.)
        await dbmod.update_heartbeat(conn, gas_fee)

        # The user's "Fee-watch interval" is the single source of truth for
        # how often the worker wakes up: it polls the gas fee, refreshes
        # balances, and decides whether to fire a swap. Previously we used
        # ``min(poll_interval, fee_watch_interval)`` which silently overrode
        # the user's fee-watch setting whenever poll_interval was lower.
        fee_watch_interval = float(_dec(settings.get("fee_watch_interval_sec"), Decimal(3)))
        next_tick = max(1.0, fee_watch_interval)

        if not state.get("running"):
            # Tell the gas-watch task to stay quiet while paused.
            global _CACHED_BOT_RUNNING
            _CACHED_BOT_RUNNING = False
            # Even when paused, refresh balances so the UI stays accurate.
            await asyncio.gather(
                *(_refresh_balances_only(pool, acc) for acc in all_accounts),
                return_exceptions=True,
            )
            if _now() - _LAST_PAUSED_LOG > 60:
                await dbmod.log_activity(
                    conn, "info",
                    f"Bot is paused. Worker still online; gas {gas_fee if gas_fee is not None else '—'} CC.",
                )
                _LAST_PAUSED_LOG = _now()
            return next_tick

        if not sdk_available():
            if _now() - _LAST_OFFLINE_LOG > 60:
                await dbmod.log_activity(conn, "warn", CANTEX_SDK_INSTALL_HINT)
                _LAST_OFFLINE_LOG = _now()
            return next_tick

        if not accounts:
            if _now() - _LAST_NO_ACCOUNTS_LOG > 300:
                await dbmod.log_activity(
                    conn, "info",
                    "No active accounts. Add or resume an account to start trading.",
                )
                _LAST_NO_ACCOUNTS_LOG = _now()
            return next_tick

        if gas_fee is None:
            if _now() - _LAST_OFFLINE_LOG > 60:
                base = (
                    f"Could not read CC network gas fee via account "
                    f"'{all_accounts[0]['name']}'"
                )
                detail = f": {gas_error}" if gas_error else ""
                await dbmod.log_activity(conn, "warn", base + detail)
                _LAST_OFFLINE_LOG = _now()
            await asyncio.gather(
                *(_refresh_balances_only(pool, acc) for acc in accounts),
                return_exceptions=True,
            )
            return next_tick

        max_gas = _dec(settings["max_canton_gas_fee_cc"])
        # Update gas-watch cache so the fast poller knows the current ceiling
        # and that the bot is actively running.
        global _CACHED_MAX_GAS
        _CACHED_MAX_GAS = max_gas
        _CACHED_BOT_RUNNING = True

        # ── Grace-window gate ─────────────────────────────────────────────
        # Gas drops are often shorter than the holding-phase tick (~3 s of
        # balance-refresh + warm-quote work). By the time the NEW tick starts,
        # _LAST_GAS_FEE has already rebounded above the ceiling even though
        # a real sub-ceiling drop just happened.
        #
        # If a confirmed gas-drop (GAS_FEE_AT_DROP ≤ max_gas) was detected
        # within GAS_DROP_GRACE_SEC seconds, we bypass the "holding" branch
        # and let the trading path run. swap_atomic enforces max_gas_cc at
        # execution time so no trade can ever land above the ceiling on-chain.
        # ─────────────────────────────────────────────────────────────────
        _drop_age = (
            (_now() - _LAST_GAS_DROP_AT)
            if _LAST_GAS_DROP_AT is not None
            else float("inf")
        )
        _in_drop_grace = (
            _drop_age < GAS_DROP_GRACE_SEC
            and _GAS_FEE_AT_DROP is not None
            and _GAS_FEE_AT_DROP <= max_gas  # confirmed gas was actually below ceiling
        )

        if gas_fee > max_gas and not _in_drop_grace:
            if _now() - _LAST_GAS_HOLD_LOG > 10:
                await dbmod.log_activity(
                    conn, "info", f"Gas fee {gas_fee} CC exceeds ceiling {max_gas} CC; holding"
                )
                _LAST_GAS_HOLD_LOG = _now()
            # Pre-warm quotes for every account while we wait for gas to drop.
            # Uses the same authenticated SDK session as the balance refresh so
            # there is no extra overhead. When gas finally falls below the ceiling
            # the next tick will find a fresh quote in _warm_quotes and skip the
            # pre-flight network call, cutting ~1-2 s off the reaction window.
            await asyncio.gather(
                *(_refresh_and_warm_quote(pool, acc, settings) for acc in accounts),
                return_exceptions=True,
            )
            return next_tick

        if _in_drop_grace and gas_fee > max_gas:
            # Log once per grace-window attempt so the activity log shows
            # the bot is trying — and shows clearly if swap_atomic defers it.
            await dbmod.log_activity(
                conn, "info",
                f"Grace window: gas now {gas_fee} CC (ceiling {max_gas} CC) but drop "
                f"of {_GAS_FEE_AT_DROP} CC detected {_drop_age:.1f}s ago — attempting trade.",
            )

    # Drop the tick connection before fanning out to per-account workers so
    # the pool isn't pinned by this coroutine while 40 accounts try to grab
    # connections of their own.
    sem = asyncio.Semaphore(MAX_PARALLEL_ACCOUNTS)

    async def _bounded(acc: dict[str, Any]) -> bool:
        async with sem:
            try:
                return await _process_account(pool, acc, settings)
            except Exception as exc:
                # Best-effort error logging via a fresh connection.
                try:
                    async with pool.connection() as c:
                        await dbmod.log_activity(
                            c, "error",
                            f"Account loop crashed: {exc.__class__.__name__}: {exc}",
                            str(acc["id"]), acc["name"],
                        )
                except Exception:
                    pass
                return False

    await asyncio.gather(*(_bounded(acc) for acc in accounts), return_exceptions=True)

    # If this batch was woken early by a gas-drop event, compute and persist
    # the end-to-end reaction time (drop detected → trading batch completed).
    # We consume the globals here so we record at most once per gas-drop event.
    _drop_at_loop = _LAST_GAS_DROP_AT
    _drop_at_wall = _LAST_GAS_DROP_WALL
    if _drop_at_loop is not None and _drop_at_wall is not None:
        reaction_ms = int((_now() - _drop_at_loop) * 1000)
        _LAST_GAS_DROP_AT = None
        _LAST_GAS_DROP_WALL = None
        try:
            async with pool.connection() as conn:
                await dbmod.record_gas_drop_reaction(conn, _drop_at_wall, reaction_ms)
                await dbmod.increment_gas_drop_today(conn)
        except Exception:
            pass

    return next_tick


async def _refresh_balances_only(
    pool: AsyncConnectionPool, account: dict[str, Any]
) -> None:
    """Refresh balances for an account without attempting a swap.

    Used when the bot is paused, the gas fee is unknown, or the gas ceiling
    was exceeded -- the dashboard should still reflect on-chain balances.
    """
    ctx_id = str(account["id"])
    ctx_name = account["name"]
    async with pool.connection() as conn:
        try:
            operator_hex = decrypt_secret(account["operator_key_enc"])
            trading_hex = decrypt_secret(account["trading_key_enc"])
        except Exception as exc:
            await dbmod.update_balances(
                conn,
                ctx_id,
                {
                    "usdcx": _dec(account.get("balance_usdcx")),
                    "cc": _dec(account.get("balance_cc")),
                    "cbtc": _dec(account.get("balance_cbtc")),
                },
                "error",
                f"Cannot decrypt keys: {exc}",
            )
            return
        try:
            async with CantexClient.aopen(operator_hex, trading_hex) as client:
                balances = await client.balances()
                await dbmod.update_balances(conn, ctx_id, balances, "ok", None)
        except Exception as exc:
            msg = _format_sdk_error(exc, operator_hex)
            await dbmod.update_balances(
                conn,
                ctx_id,
                {
                    "usdcx": _dec(account.get("balance_usdcx")),
                    "cc": _dec(account.get("balance_cc")),
                    "cbtc": _dec(account.get("balance_cbtc")),
                },
                "error",
                msg,
            )
            global _LAST_BALANCE_ERROR_LOG
            if _now() - _LAST_BALANCE_ERROR_LOG > 60:
                await dbmod.log_activity(
                    conn, "error", f"Cannot refresh balances: {msg}", ctx_id, ctx_name
                )
                _LAST_BALANCE_ERROR_LOG = _now()


async def _drop_instant_prefetch(acc_id: str, params: dict[str, Any]) -> None:
    """Fire a fresh quote_atomic the instant gas crosses below the ceiling.

    Called as a fire-and-forget asyncio.Task by _gas_watch_task at the exact
    moment the gas-drop event is set.  Runs concurrently with the main loop
    waking up (~100 ms later) so by the time _do_atomic_round_trip checks
    _warm_quotes the fresh below-ceiling quote is already cached -- completely
    eliminating the 0.5-1 s requote latency on the hot-path.

    Silently swallows all errors: this is a best-effort optimisation and the
    main loop always falls back to its own live quote if the cache is empty.
    """
    try:
        async with CantexClient.aopen(params["op_hex"], params["trading_hex"]) as client:
            quote = await client.quote_atomic(
                params["sell_token"], params["buy_token"], params["sell_amount"]
            )
            _warm_quotes[acc_id] = {
                "sell_token": params["sell_token"],
                "buy_token": params["buy_token"],
                "sell_amount": params["sell_amount"],
                "quote": quote,
                "balances": None,  # speed path — no balance fetch, main loop handles it
                "t": _now(),
            }
    except Exception:
        pass  # best-effort; main loop requotes if cache is still empty


async def _refresh_and_warm_quote(
    pool: AsyncConnectionPool,
    account: dict[str, Any],
    settings: dict[str, Any],
) -> None:
    """Refresh balances AND pre-fetch the next swap quote while gas is high.

    Reuses the same authenticated SDK session for both calls so there is no
    extra authentication overhead vs. _refresh_balances_only.  The quote is
    cached in ``_warm_quotes``; when gas finally drops the first
    ``_do_atomic_round_trip`` call finds it here and skips its pre-flight
    network round-trip entirely, cutting ~1-2 s off the reaction time.

    Falls back to balance-only refresh if the direction cannot be determined
    or the quote call fails (errors are silently swallowed -- the warm quote
    is an optimisation, not a correctness requirement).
    """
    global _warm_quotes
    ctx_id = str(account["id"])
    ctx_name = account["name"]
    async with pool.connection() as conn:
        try:
            operator_hex = decrypt_secret(account["operator_key_enc"])
            trading_hex = decrypt_secret(account["trading_key_enc"])
        except Exception as exc:
            await dbmod.update_balances(
                conn,
                ctx_id,
                {
                    "usdcx": _dec(account.get("balance_usdcx")),
                    "cc": _dec(account.get("balance_cc")),
                    "cbtc": _dec(account.get("balance_cbtc")),
                },
                "error",
                f"Cannot decrypt keys: {exc}",
            )
            return
        try:
            async with CantexClient.aopen(operator_hex, trading_hex) as client:
                balances = await client.balances()
                await dbmod.update_balances(conn, ctx_id, balances, "ok", None)

                # ---- Available-CC-for-gas signal (during gas-hold pre-warm) ----
                # Gas is still above the ceiling here, but we can already tell
                # whether the account will have enough spendable CC to cover gas
                # when it does drop. Surface this NOW so the dashboard shows the
                # warning immediately rather than waiting for gas to dip first.
                _gas_reserve_now = _dec(settings.get("gas_reserved_cc"), Decimal(0))
                _gas_ceiling_now = _dec(settings.get("max_canton_gas_fee_cc"), Decimal(0))
                _avail_cc = balances["cc"] - _gas_reserve_now
                if _gas_ceiling_now > 0 and _avail_cc < _gas_ceiling_now:
                    _need_more = _gas_ceiling_now - _avail_cc
                    _low_note = (
                        f"Low gas budget: {balances['cc']:.4f} − {_gas_reserve_now:.4f} reserve"
                        f" = {_avail_cc:.4f} CC available"
                        f" (ceiling {_gas_ceiling_now:.4f} CC, need +{_need_more:.4f} CC more)"
                    )
                    if (account.get("status_message") or "") != _low_note:
                        await dbmod.set_status_message(conn, ctx_id, _low_note)
                        await dbmod.log_activity(conn, "warn", _low_note, ctx_id, ctx_name)
                else:
                    # Clear stale low-budget message when CC is topped up.
                    if (account.get("status_message") or "").startswith("Low gas budget:"):
                        await dbmod.set_status_message(conn, ctx_id, None)

                # Determine the expected next swap direction using fresh balances.
                # Skip warm-quote if max_cc_per_trade is set (manual 2-leg path
                # doesn't benefit from an atomic route pre-quote).
                cc_cap = _dec(settings.get("max_cc_per_trade"), Decimal(0))
                if cc_cap > 0:
                    return

                cbtc_held = _dec(account.get("position_cbtc_held"))
                has_cbtc = cbtc_held > 0 or balances["cbtc"] > 0
                has_usdcx = balances["usdcx"] > 0

                if has_cbtc:
                    sell_token, buy_token = "CBTC", "USDCx"
                    # Always warm-quote the FULL CBTC balance, same as _process_account.
                    sell_amount = balances["cbtc"]
                elif has_usdcx:
                    sell_token, buy_token = "USDCx", "CBTC"
                    sell_amount = balances["usdcx"]
                else:
                    return  # nothing to trade -- no warm quote needed

                if sell_amount <= 0:
                    return

                # Cache the minimal params needed for the instant drop-prefetch
                # so _gas_watch_task can fire a fresh quote the moment gas falls.
                global _CACHED_QUOTE_PARAMS
                _CACHED_QUOTE_PARAMS[ctx_id] = {
                    "op_hex": operator_hex,
                    "trading_hex": trading_hex,
                    "sell_token": sell_token,
                    "buy_token": buy_token,
                    "sell_amount": sell_amount,
                }

                try:
                    quote = await client.quote_atomic(sell_token, buy_token, sell_amount)
                    _warm_quotes[ctx_id] = {
                        "sell_token": sell_token,
                        "buy_token": buy_token,
                        "sell_amount": sell_amount,
                        "quote": quote,
                        # Cache fresh balances so _process_account() can skip
                        # its own network call on the gas-drop hot-path.
                        "balances": balances,
                        "t": _now(),
                    }
                except Exception:
                    # Warm-quote fetch failed -- no problem, will fall back to
                    # a live quote when the swap actually fires.
                    _warm_quotes.pop(ctx_id, None)

        except Exception as exc:
            msg = _format_sdk_error(exc, operator_hex)
            await dbmod.update_balances(
                conn,
                ctx_id,
                {
                    "usdcx": _dec(account.get("balance_usdcx")),
                    "cc": _dec(account.get("balance_cc")),
                    "cbtc": _dec(account.get("balance_cbtc")),
                },
                "error",
                msg,
            )
            global _LAST_BALANCE_ERROR_LOG
            if _now() - _LAST_BALANCE_ERROR_LOG > 60:
                await dbmod.log_activity(
                    conn, "error", f"Cannot refresh balances: {msg}", ctx_id, ctx_name
                )
                _LAST_BALANCE_ERROR_LOG = _now()


_RECONCILE_AFTER_SEC  = 15.0    # only check rows older than this (s)
_RECONCILE_GIVE_UP    = 900.0   # mark failed if still unresolved after 15 min
_RECONCILE_INTERVAL   = 10.0    # how often the runtime reconciler runs (s)

# leg → (sell_token, buy_token) — duplicated from the startup reconciler so
# the runtime reconciler can be standalone.
_SWAP_TOKENS_MAP: dict[str, tuple[str, str]] = {
    "USDCx_TO_CBTC": ("USDCx", "CBTC"),
    "CBTC_TO_USDCx": ("CBTC",  "USDCx"),
    "USDCx_TO_CC":   ("USDCx", "CC"),
    "CC_TO_CBTC":    ("CC",    "CBTC"),
    "CBTC_TO_CC":    ("CBTC",  "CC"),
    "CC_TO_USDCx":   ("CC",    "USDCx"),
}


async def _resolve_pending_swap(
    pool: AsyncConnectionPool,
    row: dict[str, Any],
) -> None:
    """Resolve a single pending swap row using live Cantex balance data.

    Called by the runtime reconciler for each pending row older than
    ``_RECONCILE_AFTER_SEC``.  Uses live balance fetches (not DB snapshots)
    so it can detect settlement that happened after the bot's polling window
    expired.

    Resolution rules:
    * sell-token balance dropped significantly (below 50 % of sell_amount)
      OR buy-token balance > dust threshold → swap landed → mark success.
    * Row age > ``_RECONCILE_GIVE_UP`` and neither condition → mark failed
      (chain has definitely settled by then).
    * Otherwise leave pending and retry on the next cycle (60 s).
    """
    swap_id   = str(row["id"])
    leg       = row["leg"]
    sell_amt  = _dec(row.get("sell_amount"))
    acct_id   = str(row["account_id"])
    acct_name = row.get("account_name") or ""
    age_sec   = float(row.get("age_sec") or 0)

    tokens = _SWAP_TOKENS_MAP.get(leg)
    if tokens is None:
        async with pool.connection() as conn:
            await dbmod.mark_swap_failed(
                conn, swap_id,
                f"Runtime reconciler: unknown leg type '{leg}'"
            )
        return

    sell_token, buy_token = tokens
    buy_key  = _balance_key(buy_token)
    sell_key = _balance_key(sell_token)

    # If extremely old, give up without hitting Cantex.
    if age_sec > _RECONCILE_GIVE_UP:
        async with pool.connection() as conn:
            await dbmod.mark_swap_failed(
                conn, swap_id,
                f"Runtime reconciler: swap still pending after {int(age_sec)}s "
                f"({leg}) — assumed failed. Check Cantex history."
            )
            await dbmod.log_activity(
                conn, "warn",
                f"Pending {leg} swap {swap_id[:8]} unresolved after "
                f"{int(age_sec)}s — marked failed (chain settled long ago).",
                acct_id, acct_name,
            )
        print(f"[worker]   reconciler {swap_id[:8]} {leg} → gave up ({int(age_sec)}s old)", flush=True)
        return

    # Fetch account keys.
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT * FROM accounts WHERE id = %s", (acct_id,))
            acct_row = await cur.fetchone()
    if not acct_row:
        return

    try:
        op_hex      = decrypt_secret(acct_row["operator_key_enc"])
        trading_hex = decrypt_secret(acct_row["trading_key_enc"])
    except Exception as exc:
        print(f"[worker] reconciler: key decrypt failed for {acct_id}: {exc}", flush=True)
        return

    # Live balance fetch.
    try:
        async with CantexClient.aopen(op_hex, trading_hex) as client:
            live = await client.balances()
    except Exception as exc:
        print(f"[worker] reconciler: balance fetch failed for {acct_id}: {exc}", flush=True)
        return

    buy_bal  = live.get(buy_key,  Decimal(0))
    sell_bal = live.get(sell_key, Decimal(0))

    # Heuristic: sell-token spent → swap executed.
    sell_spent  = sell_amt > 0 and sell_bal < sell_amt * Decimal("0.5")
    buy_arrived = buy_bal > Decimal("0.000001")
    landed      = sell_spent or buy_arrived

    async with pool.connection() as conn:
        if landed:
            received = buy_bal
            await dbmod.mark_swap_success(conn, swap_id, received, Decimal(0))
            # Update position fields exactly as the normal success path does.
            if leg == "USDCx_TO_CBTC":
                await dbmod.increment_account_after_swap(conn, acct_id, sell_amt, received)
                await dbmod.increment_state_after_swap(conn)
            elif leg == "CBTC_TO_USDCx":
                await dbmod.increment_account_after_swap(conn, acct_id, Decimal(0), Decimal(0))
                await dbmod.increment_state_after_swap(conn)
            # Update live balances into DB so dashboard reflects reality.
            await dbmod.update_balances(conn, acct_id, live, "ok", None)
            await dbmod.log_activity(
                conn, "info",
                f"Runtime reconciler: {leg} swap {swap_id[:8]} → SUCCESS "
                f"(received {received} {buy_token}; swap landed after confirmation timeout).",
                acct_id, acct_name,
            )
            print(f"[worker]   reconciler {swap_id[:8]} {leg} → success ({received} {buy_token})", flush=True)
        else:
            # Not yet settled — leave pending, retry next cycle.
            print(
                f"[worker]   reconciler {swap_id[:8]} {leg} → still pending "
                f"(buy={buy_bal} {buy_token}, sell_remaining={sell_bal} {sell_token}, "
                f"age={int(age_sec)}s)",
                flush=True,
            )


async def _reconcile_pending_runtime(pool: AsyncConnectionPool) -> None:
    """Background task: resolve pending swap rows that timed out during
    ``_wait_for_buy_balance_increase``.

    Wakes every ``_RECONCILE_INTERVAL`` seconds (default 60 s).  For each
    pending row older than ``_RECONCILE_AFTER_SEC`` it fetches live Cantex
    balances and marks the row success or failed.

    This is the complement to ``_reconcile_pending_on_startup`` which only
    runs once; this task covers swaps that time out while the bot stays alive.
    """
    while True:
        await asyncio.sleep(_RECONCILE_INTERVAL)
        try:
            async with pool.connection() as conn:
                rows = await dbmod.fetch_pending_swaps_older_than(conn, _RECONCILE_AFTER_SEC)
            if not rows:
                continue
            print(f"[worker] runtime reconciler: {len(rows)} pending swap(s) to check", flush=True)
            for row in rows:
                try:
                    await _resolve_pending_swap(pool, row)
                except Exception as exc:
                    print(
                        f"[worker] reconciler error for swap {str(row.get('id', '?'))[:8]}: "
                        f"{exc.__class__.__name__}: {exc}",
                        flush=True,
                    )
        except Exception as exc:
            print(f"[worker] runtime reconciler loop error: {exc.__class__.__name__}: {exc}", flush=True)


async def _reconcile_pending_on_startup(pool: AsyncConnectionPool) -> None:
    """Heal orphaned pending swap rows left by a previous worker that was
    killed mid-reconciliation.

    When the bot process is restarted while ``_wait_for_buy_balance_increase``
    is still polling (up to 4 minutes), the in-flight ``swap_id`` is lost and
    the DB row stays 'pending' forever.  This function runs once at startup,
    before the first tick, and resolves every stale pending row by comparing
    the account's current DB balances against what the swap was expecting:

    * If the buy-token balance is > 0 we assume the swap landed → mark success,
      update position fields, and bump the daily swap counter.
    * Otherwise mark failed with a clear note so the dashboard shows why.

    We use DB balances (not a live Cantex call) because they are already
    accurate: the last tick before the restart refreshed them.  The very first
    tick after startup will refresh them again anyway.

    Only rows older than 60 s are touched -- a truly-in-flight pending row
    from within the current process startup window is left alone.
    """
    # Leg → (sell_token, buy_token) mapping for all known leg types.
    _SWAP_TOKENS: dict[str, tuple[str, str]] = {
        "USDCx_TO_CBTC": ("USDCx", "CBTC"),
        "CBTC_TO_USDCx": ("CBTC", "USDCx"),
        "USDCx_TO_CC":   ("USDCx", "CC"),
        "CC_TO_CBTC":    ("CC",    "CBTC"),
        "CBTC_TO_CC":    ("CBTC",  "CC"),
        "CC_TO_USDCx":   ("CC",    "USDCx"),
    }
    # balance column name for each buy token
    _BAL_COL = {"USDCx": "balance_usdcx", "CC": "balance_cc", "CBTC": "balance_cbtc"}

    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT s.id, s.leg, s.sell_amount, s.account_id,
                       a.balance_usdcx, a.balance_cc, a.balance_cbtc,
                       a.position_usdcx_spent, a.position_cbtc_held
                FROM swaps s
                JOIN accounts a ON a.id = s.account_id
                WHERE s.status = 'pending'
                  AND s.created_at < now() - interval '60 seconds'
                ORDER BY s.created_at
                """
            )
            rows = list(await cur.fetchall())

        if not rows:
            return

        print(f"[worker] startup reconciliation: found {len(rows)} stale pending swap(s)", flush=True)

        for row in rows:
            swap_id   = str(row["id"])
            leg       = row["leg"]
            sell_amt  = _dec(row["sell_amount"])
            acct_id   = str(row["account_id"])
            bal = {
                "USDCx": _dec(row["balance_usdcx"]),
                "CC":    _dec(row["balance_cc"]),
                "CBTC":  _dec(row["balance_cbtc"]),
            }

            tokens = _SWAP_TOKENS.get(leg)
            if tokens is None:
                # Unknown leg type — mark failed, log, move on.
                await dbmod.mark_swap_failed(
                    conn, swap_id,
                    "Interrupted by bot restart; unrecognised leg type, marked failed on startup."
                )
                await dbmod.log_activity(
                    conn, "warn",
                    f"Startup reconciliation: unknown leg '{leg}' (swap {swap_id[:8]}) → marked failed",
                )
                continue

            _sell_token, buy_token = tokens
            buy_bal = bal.get(buy_token, Decimal(0))
            buy_col = _BAL_COL.get(buy_token, "")

            if buy_bal > 0:
                # Buy token arrived → swap succeeded while bot was not watching.
                received = buy_bal
                await dbmod.mark_swap_success(conn, swap_id, received, Decimal(0))

                # Update position fields for the atomic round-trip legs.
                if leg == "USDCx_TO_CBTC":
                    await dbmod.increment_account_after_swap(
                        conn, acct_id, sell_amt, received
                    )
                    await dbmod.increment_state_after_swap(conn)
                elif leg == "CBTC_TO_USDCx":
                    await dbmod.increment_account_after_swap(
                        conn, acct_id, Decimal(0), Decimal(0)
                    )
                    await dbmod.increment_state_after_swap(conn)
                # Manual legs: position was already updated between legs;
                # just mark success without touching position again.

                await dbmod.log_activity(
                    conn, "info",
                    f"Startup reconciliation: {leg} swap {swap_id[:8]} → SUCCESS "
                    f"(found {received} {buy_token} in wallet; swap landed while bot was restarting)",
                )
                print(
                    f"[worker]   {swap_id[:8]} {leg} → success ({received} {buy_token})",
                    flush=True,
                )
            else:
                # Buy token not found — swap did not land (or already settled in
                # a later leg). Mark failed so the dashboard shows it clearly.
                msg = (
                    f"Interrupted by bot restart; no {buy_token} balance found "
                    f"on startup — swap may not have landed. Check Cantex history."
                )
                await dbmod.mark_swap_failed(conn, swap_id, msg)
                await dbmod.log_activity(
                    conn, "warn",
                    f"Startup reconciliation: {leg} swap {swap_id[:8]} → FAILED "
                    f"(no {buy_token} balance after restart; {buy_col}={buy_bal})",
                )
                print(
                    f"[worker]   {swap_id[:8]} {leg} → failed (no {buy_token} balance)",
                    flush=True,
                )


async def _gas_watch_task(gas_ok_event: asyncio.Event) -> None:
    """Dedicated fast gas-fee poller that enables sub-tick swap reaction.

    Runs alongside the heartbeat task and polls the CC-network gas fee every
    ``GAS_WATCH_INTERVAL_SEC`` (default 0.5 s) using the operator key and
    ceiling cached by the last main tick -- no DB round-trips required.

    On detecting a gas-fee TRANSITION from above the ceiling to at/below it,
    the event is set immediately, waking the main loop from its inter-tick
    sleep.  The transition detector prevents the event being re-set repeatedly
    while gas stays low (which would cause a tight re-tick loop post-swap).

    Why transition-only?  After a swap fires the accounts need a moment for
    the chain to settle; triggering immediately again on the same low-gas
    reading would just hit per-account guardrails and waste a tick.  The
    normal fee_watch_interval cadence handles the next round.
    """
    global _LAST_GAS_FEE, _GAS_WAS_OK

    while True:
        try:
            if (
                sdk_available()
                and _CACHED_OP_HEX is not None
                and _CACHED_MAX_GAS is not None
                and _CACHED_BOT_RUNNING
                and not gas_ok_event.is_set()   # already signalled this cycle
            ):
                gas, _ = await fetch_network_gas_fee(_CACHED_OP_HEX)
                if gas is not None:
                    _LAST_GAS_FEE = gas
                    global _LAST_GAS_POLL_T
                    _LAST_GAS_POLL_T = _now()
                    gas_now_ok = gas <= _CACHED_MAX_GAS
                    if gas_now_ok and not _GAS_WAS_OK:
                        # Gas just crossed BELOW the ceiling → wake the main
                        # loop immediately so the swap fires without waiting
                        # the rest of the fee_watch_interval sleep.
                        global _LAST_GAS_DROP_AT, _LAST_GAS_DROP_WALL, _GAS_FEE_AT_DROP
                        _LAST_GAS_DROP_AT = _now()
                        _LAST_GAS_DROP_WALL = datetime.now(timezone.utc)
                        _GAS_FEE_AT_DROP = gas  # snapshot for grace-window guard
                        gas_ok_event.set()
                        # Instantly fire fresh quote_atomic tasks for every
                        # cached account.  These run concurrently with the main
                        # loop waking up so the warm-quote cache holds a
                        # below-ceiling price by the time _do_atomic_round_trip
                        # checks it -- zero latency added to the hot-path.
                        for _aid, _qp in list(_CACHED_QUOTE_PARAMS.items()):
                            asyncio.create_task(
                                _drop_instant_prefetch(_aid, _qp),
                                name=f"drop-prefetch-{_aid[:8]}",
                            )
                    _GAS_WAS_OK = gas_now_ok
        except Exception:
            pass
        await asyncio.sleep(GAS_WATCH_INTERVAL_SEC)


async def _heartbeat_task(pool: AsyncConnectionPool) -> None:
    """Independent heartbeat coroutine.

    A round of 40 parallel swaps can hold the trading loop for 1-3 minutes
    while waiting on Cantex confirmations. Without an independent heartbeat
    the API would mark the worker offline after just 30 seconds and the
    dashboard would flash WORKER OFFLINE every batch.

    This task runs alongside ``tick`` and pings the database every
    ``HEARTBEAT_INTERVAL_SEC`` regardless of trade load, using the most
    recent gas-fee value cached by the trading loop.
    """
    while True:
        try:
            async with pool.connection() as conn:
                await dbmod.update_heartbeat(conn, _LAST_GAS_FEE)
        except Exception:
            # Best-effort: the next tick or next heartbeat will retry.
            pass
        await asyncio.sleep(HEARTBEAT_INTERVAL_SEC)


# How long (seconds) with no heartbeat DB update before we alert.
_WATCHDOG_STALE_SEC = 120.0   # 2 minutes
_WATCHDOG_CHECK_SEC = 60.0    # check every minute


async def _watchdog_task(pool: AsyncConnectionPool) -> None:
    """Monitors the heartbeat timestamp in the DB and sends an email alert
    when it goes stale (worker appears frozen or dead).

    Runs as a sibling task so even if the main loop hangs, the watchdog can
    still read the DB and fire the alert. A recovery alert is sent when the
    heartbeat resumes.
    """
    was_offline = False
    await asyncio.sleep(_WATCHDOG_CHECK_SEC)   # give worker time to write first hb
    while True:
        try:
            async with pool.connection() as conn:
                state = await dbmod.fetch_state(conn)
            hb_at = state.get("last_worker_heartbeat_at")
            if hb_at is None:
                stale_sec = _WATCHDOG_STALE_SEC + 1
            else:
                hb_dt = hb_at if hb_at.tzinfo else hb_at.replace(tzinfo=timezone.utc)
                stale_sec = (datetime.now(timezone.utc) - hb_dt).total_seconds()

            if stale_sec >= _WATCHDOG_STALE_SEC:
                if not was_offline:
                    print(f"[watchdog] heartbeat stale {stale_sec:.0f}s — sending alert", flush=True)
                    was_offline = True
                alertmod.send_worker_offline(stale_sec)
            else:
                if was_offline:
                    print("[watchdog] heartbeat resumed — sending recovery alert", flush=True)
                    alertmod.send_worker_recovered()
                    was_offline = False
        except Exception as exc:
            print(f"[watchdog] check failed: {exc}", flush=True)
        await asyncio.sleep(_WATCHDOG_CHECK_SEC)


async def main() -> None:
    print("[worker] starting CANTEX-SWAP bot worker", flush=True)
    if not sdk_available():
        print(f"[worker] {CANTEX_SDK_INSTALL_HINT}", flush=True)

    pool = AsyncConnectionPool(
        conninfo=dbmod.DATABASE_URL,
        min_size=DB_POOL_MIN,
        max_size=DB_POOL_MAX,
        kwargs={
            "autocommit": True,
            "row_factory": dbmod.dict_row,
            # Disable prepared-statement caching so schema changes (new columns,
            # etc.) never cause "cached plan must not change result type" errors.
            "prepare_threshold": None,
        },
        open=False,
    )
    await pool.open(wait=True, timeout=15)

    hb_task = asyncio.create_task(_heartbeat_task(pool))
    wd_task = asyncio.create_task(_watchdog_task(pool))

    # Gas-watch task: polls gas every GAS_WATCH_INTERVAL_SEC and sets the
    # event immediately when gas transitions from above to at/below the
    # ceiling, cutting worst-case swap reaction time to ~0.5 s instead of
    # the full fee_watch_interval_sec.
    gas_ok_event = asyncio.Event()
    gw_task = asyncio.create_task(_gas_watch_task(gas_ok_event))
    rc_task = asyncio.create_task(_reconcile_pending_runtime(pool))

    try:
        async with pool.connection() as conn:
            await dbmod.ensure_singletons(conn)
            await dbmod.log_activity(conn, "info", "Bot worker started")

        # Heal any pending swap rows left by a previous worker that was killed
        # mid-reconciliation. Runs once before the first tick so the dashboard
        # shows accurate state immediately after a restart.
        await _reconcile_pending_on_startup(pool)

        while True:
            # Arm the event: the gas-watcher must re-signal after each tick.
            gas_ok_event.clear()
            try:
                interval = await tick(pool)
            except Exception as exc:
                traceback.print_exc()
                try:
                    async with pool.connection() as conn:
                        await dbmod.log_activity(
                            conn, "error",
                            f"Worker tick failed: {exc.__class__.__name__}: {exc}",
                        )
                except Exception:
                    pass
                interval = 3.0
            # Sleep for fee_watch_interval, but wake up immediately if the
            # gas-watch task detects gas ≤ ceiling between now and then.
            try:
                await asyncio.wait_for(
                    gas_ok_event.wait(), timeout=max(0.5, interval)
                )
            except asyncio.TimeoutError:
                pass
    finally:
        gw_task.cancel()
        rc_task.cancel()
        hb_task.cancel()
        wd_task.cancel()
        for t in (gw_task, rc_task, hb_task, wd_task):
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass
        await pool.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except Exception as _crash:
        alertmod.send_worker_crashed(_crash)
        raise
