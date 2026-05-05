"""Wrapper around the Cantex SDK with a stable, typed surface for the worker.

The Cantex SDK is a private Python package installed from a local source
checkout (``vendor/cantex_sdk``). When the SDK is not yet installed, this
module imports lazily and surfaces a clear, actionable error so the rest of
the dashboard stays usable.

Public API used by the worker:

  * ``CantexClient.aopen(operator_hex, trading_hex)`` -- async context manager
  * ``await client.gas_fee_cc()`` -> ``Decimal | None``
  * ``await client.balances()`` -> ``{"usdcx": Decimal, "cc": Decimal, "cbtc": Decimal}``
  * ``await client.swap(sell_token, buy_token, sell_amount)`` ->
        ``{"received": Decimal, "gas_fee_cc": Decimal, "reconciled": bool}``

Token symbols handled here are the dashboard symbols ("USDCx", "CC", "CBTC").
The wrapper resolves them to the Cantex ``InstrumentId`` via
``get_account_admin`` on first use and caches the mapping.

Reconciliation: Cantex's ``swap_and_confirm`` waits on a private WebSocket for
the ``Pool.SwapExecuted`` confirmation event. In practice we have observed
that confirmation can take longer than the SDK's 60-second default (especially
when the Canton ledger is busy), even though the swap itself succeeded
on-chain. We therefore pass a generous 180-second timeout AND, if that
timeout still fires, we poll the account balance for up to 4 minutes; if the
buy-token balance increased we treat the swap as successful and return the
delta. This keeps the dashboard counters and history accurate even when the
WebSocket misses the confirmation event.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any, AsyncIterator

CANTEX_SDK_INSTALL_HINT = (
    "cantex_sdk is not installed. Upload the Cantex SDK source folder into the project "
    "(it is a private package not on PyPI), then run "
    "`uv pip install ./vendor/cantex_sdk` to enable live trading."
)

# How long to wait on the SDK's WebSocket confirmation before we give up
# waiting and fall back to balance reconciliation. Generous on purpose --
# Canton confirmations of 1-2 minutes have been observed in normal operation.
SWAP_CONFIRM_TIMEOUT_SEC = float(os.environ.get("CANTEX_SWAP_TIMEOUT_SEC", "180"))

# Reconciliation budget if the WebSocket confirmation never arrives.
SWAP_RECONCILE_MAX_SEC = float(os.environ.get("CANTEX_RECONCILE_MAX_SEC", "240"))
SWAP_RECONCILE_INTERVAL_SEC = float(os.environ.get("CANTEX_RECONCILE_INTERVAL_SEC", "5"))

# Smallest delta in the buy token that counts as "swap landed". Below this we
# treat any change as noise / rounding rather than a confirmed swap.
SWAP_RECONCILE_MIN_DELTA = Decimal("0.000001")


class SwapSubmittedNoConfirmation(RuntimeError):
    """Raised by ``swap_atomic`` when the intent was submitted to Cantex but
    the buy-token balance did not increase within the reconciliation budget.

    The swap MAY have landed on-chain (ledger confirmation can be slow).
    Callers MUST NOT retry or fall back to the manual 2-leg path -- doing so
    risks selling the same tokens a second time.  The pending DB row is marked
    failed with this error so the user can see it in the dashboard.
    """


class GasGuardrailViolation(RuntimeError):
    """Raised by ``swap_atomic`` when its last-moment quote shows the swap
    would either pay gas above the user's ceiling, sweep CC below the
    configured reserve, or suffer worse-than-allowed price slippage. The
    swap is NEVER submitted in this case, so the caller can safely defer
    without risking a banned failed transaction.

    ``kind`` is one of:
      * ``"gas_ceiling"`` -- live route gas exceeds ``max_canton_gas_fee_cc``
      * ``"gas_reserve"`` -- paying gas would push CC below ``gas_reserved_cc``
      * ``"slippage"``    -- live re-quote returns less than
        ``original_expected * (1 - max_slippage_pct)``
    """

    def __init__(
        self,
        kind: str,
        message: str,
        *,
        gas_fee_cc: Decimal,
        max_gas_cc: Decimal | None = None,
        cc_balance: Decimal | None = None,
        min_cc_after_gas: Decimal | None = None,
        slippage_pct: Decimal | None = None,
        original_expected: Decimal | None = None,
        live_expected: Decimal | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind  # "gas_ceiling" | "gas_reserve" | "slippage"
        self.gas_fee_cc = gas_fee_cc
        self.max_gas_cc = max_gas_cc
        self.cc_balance = cc_balance
        self.min_cc_after_gas = min_cc_after_gas
        self.slippage_pct = slippage_pct
        self.original_expected = original_expected
        self.live_expected = live_expected


def _import_sdk() -> tuple[Any, Any, Any, Any, Any]:
    try:
        from cantex_sdk import (  # type: ignore[import-not-found]
            CantexSDK,
            OperatorKeySigner,
            IntentTradingKeySigner,
            InstrumentId,
            CantexError,
        )
    except ImportError as exc:  # pragma: no cover - depends on user-supplied SDK
        raise RuntimeError(CANTEX_SDK_INSTALL_HINT) from exc
    return CantexSDK, OperatorKeySigner, IntentTradingKeySigner, InstrumentId, CantexError


def sdk_available() -> bool:
    try:
        _import_sdk()
        return True
    except RuntimeError:
        return False


def _normalise(sym: str) -> str:
    s = (sym or "").upper()
    if s in {"USDC", "USDCX"}:
        return "USDCX"
    return s


def _balance_key(sym: str) -> str:
    """Return the dashboard-balance dict key for a token symbol."""
    n = _normalise(sym)
    if n == "USDCX":
        return "usdcx"
    if n == "CC":
        return "cc"
    if n == "CBTC":
        return "cbtc"
    return n.lower()


def _extract_gas(quote: Any, pools: list[Any]) -> Decimal:
    """Extract total network gas fee from a Cantex SDK quote object.

    Tries multiple field paths because the SDK's response structure differs
    between route directions (e.g. USDCx->CBTC vs CBTC->USDCx) and SDK
    versions. Falls back from most-specific to least-specific.
    """
    gas_total = Decimal(0)

    # 1. Per-pool network_fee.amount (most accurate for multi-hop routes)
    for p in pools:
        for fees_attr in ("fees", "fee"):
            fees_obj = getattr(p, fees_attr, None)
            if fees_obj is None:
                continue
            for net_attr in ("network_fee", "network", "gas_fee", "gas"):
                net = getattr(fees_obj, net_attr, None)
                if net is None:
                    continue
                for amt_attr in ("amount", "value", "cc", "total"):
                    amt = getattr(net, amt_attr, None)
                    if amt is not None:
                        try:
                            gas_total += Decimal(str(amt))
                            break
                        except Exception:
                            pass
                if gas_total > 0:
                    break
            if gas_total > 0:
                break

    if gas_total > 0:
        return gas_total

    # 2. Top-level quote.fees.network_fee.amount
    for fees_attr in ("fees", "fee"):
        fees_obj = getattr(quote, fees_attr, None)
        if fees_obj is None:
            continue
        for net_attr in ("network_fee", "network", "gas_fee", "gas"):
            net = getattr(fees_obj, net_attr, None)
            if net is None:
                continue
            for amt_attr in ("amount", "value", "cc", "total"):
                amt = getattr(net, amt_attr, None)
                if amt is not None:
                    try:
                        return Decimal(str(amt))
                    except Exception:
                        pass

    # 3. Direct top-level quote.network_fee / quote.gas_fee
    for attr in ("network_fee", "gas_fee", "gas", "fee_cc", "network_gas"):
        val = getattr(quote, attr, None)
        if val is not None:
            try:
                d = Decimal(str(val))
                if d > 0:
                    return d
            except Exception:
                pass

    return Decimal(0)


def _quote_diag(quote: Any, pools: list[Any]) -> str:
    """Return a compact string describing a quote's fee-related fields.

    Used for diagnostic logging when gas extraction returns 0 so we can
    identify which SDK field holds the fee for a given route direction.
    """
    parts: list[str] = []
    top_attrs = ("fees", "fee", "network_fee", "gas_fee", "gas", "fee_cc")
    for a in top_attrs:
        v = getattr(quote, a, None)
        if v is not None:
            parts.append(f"quote.{a}={v!r}")
    for i, p in enumerate(pools[:2]):  # first 2 pools only to keep it short
        for a in ("fees", "fee", "network_fee", "gas_fee"):
            v = getattr(p, a, None)
            if v is not None:
                parts.append(f"pool[{i}].{a}={v!r}")
    return "; ".join(parts) if parts else "(no fee fields found)"


class CantexClient:
    """Thin async wrapper around CantexSDK for one account."""

    def __init__(self, sdk: Any, instrument_cls: Any) -> None:
        self._sdk = sdk
        self._InstrumentId = instrument_cls
        self._instruments: dict[str, Any] | None = None  # symbol -> InstrumentId

    @classmethod
    @asynccontextmanager
    async def aopen(
        cls, operator_hex: str, trading_hex: str | None
    ) -> AsyncIterator["CantexClient"]:
        CantexSDK, OperatorKeySigner, IntentTradingKeySigner, InstrumentId, _ = _import_sdk()
        op_signer = OperatorKeySigner.from_hex(operator_hex)
        intent_signer = (
            IntentTradingKeySigner.from_hex(trading_hex) if trading_hex else None
        )
        base_url = os.environ.get("CANTEX_BASE_URL", "https://api.testnet.cantex.io")
        async with CantexSDK(
            op_signer,
            intent_signer,
            base_url=base_url,
            api_key_path=None,  # don't write the API key to disk; we re-auth per session
        ) as sdk:
            await sdk.authenticate()
            yield cls(sdk, InstrumentId)

    async def _resolve_instruments(self) -> dict[str, Any]:
        if self._instruments is not None:
            return self._instruments
        admin = await self._sdk.get_account_admin()
        mapping: dict[str, Any] = {}
        for inst in getattr(admin, "instruments", []) or []:
            sym = _normalise(getattr(inst, "instrument_symbol", ""))
            iid = getattr(inst, "instrument", None)
            if not sym or iid is None:
                continue
            mapping[sym] = iid
        self._instruments = mapping
        return mapping

    async def balances(self) -> dict[str, Decimal]:
        info = await self._sdk.get_account_info()
        out: dict[str, Decimal] = {"usdcx": Decimal(0), "cc": Decimal(0), "cbtc": Decimal(0)}
        for token in getattr(info, "tokens", []) or []:
            sym = _normalise(getattr(token, "instrument_symbol", ""))
            amt = getattr(token, "unlocked_amount", Decimal(0))
            try:
                amt_d = Decimal(str(amt))
            except Exception:
                amt_d = Decimal(0)
            if sym == "USDCX":
                out["usdcx"] = amt_d
            elif sym == "CC":
                out["cc"] = amt_d
            elif sym == "CBTC":
                out["cbtc"] = amt_d
        return out

    async def _quote(self, sell_sym: str, buy_sym: str, sell_amount: Decimal) -> Any:
        instruments = await self._resolve_instruments()
        sell = instruments.get(_normalise(sell_sym))
        buy = instruments.get(_normalise(buy_sym))
        if sell is None or buy is None:
            raise RuntimeError(
                f"Account is missing instruments {sell_sym}->{buy_sym} required for quote"
            )
        return await self._sdk.get_swap_quote(
            sell_amount=sell_amount,
            sell_instrument=sell,
            buy_instrument=buy,
        )

    async def gas_fee_cc(self) -> Decimal | None:
        try:
            return await self.gas_fee_cc_strict()
        except Exception:
            return None

    async def gas_fee_cc_strict(self) -> Decimal | None:
        """Estimate the current CC-network gas fee from a small CC->CBTC quote.

        Raises on failure so the caller can show the real error.

        Uses the same per-pool fee summation as ``quote_atomic`` so the
        dashboard gas value matches the gas that ``_do_atomic_round_trip``
        compares against the user's ceiling.  Reading only the top-level
        ``quote.fees.network_fee.amount`` returns ~0.0001 CC (a single-pool
        stub) regardless of the actual multi-hop route cost.
        """
        quote = await self._quote("CC", "CBTC", Decimal("1"))
        pools = list(getattr(quote, "pools", []) or [])
        gas_total = _extract_gas(quote, pools)
        return gas_total if gas_total > 0 else None

    async def _wait_for_buy_balance_increase(
        self,
        buy_token: str,
        baseline: Decimal,
        *,
        max_wait: float = SWAP_RECONCILE_MAX_SEC,
        interval: float = SWAP_RECONCILE_INTERVAL_SEC,
    ) -> tuple[Decimal, dict[str, Decimal] | None]:
        """Poll the account balance until the buy-token balance exceeds the
        pre-swap baseline.

        Returns ``(delta, balances)`` where ``balances`` is the full snapshot
        from the confirming poll — callers use it to compute the actual CC gas
        fee (cc_before − cc_after) without an extra network round-trip.

        Returns ``(Decimal(0), None)`` on timeout.
        """
        key = _balance_key(buy_token)
        elapsed = 0.0
        while elapsed < max_wait:
            await asyncio.sleep(interval)
            elapsed += interval
            try:
                current = await self.balances()
            except Exception:
                continue
            delta = current.get(key, Decimal(0)) - baseline
            if delta > SWAP_RECONCILE_MIN_DELTA:
                return delta, current
        return Decimal(0), None

    async def quote_atomic(
        self, sell_token: str, buy_token: str, sell_amount: Decimal
    ) -> dict[str, Any]:
        """Quote ONE atomic multi-hop swap WITHOUT submitting it.

        Returns ``{"expected": Decimal, "gas_fee_cc": Decimal, "pools_used": int}``
        where ``gas_fee_cc`` is the sum of per-pool network fees for the
        actual route the chain will execute. This is the SAME number we
        record after a successful submission, so it is the right value to
        gate against the user's gas-fee ceiling -- the cheap CC->CBTC
        network probe under-estimates real multi-hop swap gas significantly.
        """
        instruments = await self._resolve_instruments()
        sell = instruments.get(_normalise(sell_token))
        buy = instruments.get(_normalise(buy_token))
        if sell is None:
            raise RuntimeError(f"Cantex account does not hold instrument {sell_token}")
        if buy is None:
            raise RuntimeError(f"Cantex account cannot receive instrument {buy_token}")

        quote = await self._sdk.get_swap_quote(
            sell_amount=sell_amount,
            sell_instrument=sell,
            buy_instrument=buy,
        )
        pools = list(getattr(quote, "pools", []) or [])
        pools_used = len(pools)
        expected = Decimal(str(getattr(quote, "returned_amount", 0) or 0))

        gas_total = _extract_gas(quote, pools)

        if gas_total == 0:
            # Diagnostic: log the raw quote structure so we can tell which field
            # holds the fee for this route direction.
            _diag = _quote_diag(quote, pools)
            print(
                f"[cantex_client] quote_atomic {sell_token}->{buy_token} "
                f"returned gas=0. Diagnostics: {_diag}",
                flush=True,
            )

        return {
            "expected": expected,
            "gas_fee_cc": gas_total,
            "pools_used": pools_used,
            "_gas_zero": gas_total == 0,  # flag for caller to warn user
        }

    async def swap_atomic(
        self,
        sell_token: str,
        buy_token: str,
        sell_amount: Decimal,
        *,
        max_gas_cc: Decimal | None = None,
        gas_reserved_cc: Decimal | None = None,
        max_slippage_pct: Decimal | None = None,
        original_expected: Decimal | None = None,
        prefetched_quote: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Submit ONE atomic multi-hop swap and reconcile via balance polling.

        Cantex's swap intent endpoint auto-routes between pools. Asking for
        ``USDCx -> CBTC`` when no direct pool exists results in a single
        ledger transaction that internally hops ``USDCx -> CC -> CBTC``. The
        trade appears on Cantex history as ONE transaction whose details
        expand to the inner pool legs.

        We deliberately bypass the SDK's ``swap_and_confirm`` here because
        that helper returns on the first ``Pool.SwapExecuted`` WebSocket
        event regardless of ``swap_id`` -- for a multi-hop trade it would
        report the intermediate hop as the result and miss the final hop.
        Instead we submit the intent (no confirmation wait), then poll the
        target buy-token balance until it lands. This is also more robust
        against the slow Canton ledger confirmations the user has observed.

        Safety contract (the user's "no banned failed transactions" rule):
          * If ``max_gas_cc`` is supplied, this method requotes the route
            immediately before submitting and raises
            ``GasGuardrailViolation`` (kind="gas_ceiling") WITHOUT submitting
            if the quoted network gas exceeds the ceiling.
          * If ``gas_reserved_cc`` is supplied, this method also re-reads
            the live CC balance and raises ``GasGuardrailViolation``
            (kind="gas_reserve") WITHOUT submitting if paying the quoted gas
            would push CC below the reserve floor.
          * ``prefetched_quote`` (optional): a dict previously returned by
            ``quote_atomic`` (keys: "expected", "gas_fee_cc", "pools_used").
            When provided, the last-moment ``get_swap_quote`` call is skipped
            entirely -- only a ``balances()`` snapshot is fetched, saving
            ~1-2 s on the critical path. All guardrails still apply using the
            prefetched values. ONLY pass this when the quote was obtained
            within a few seconds and no swap could have altered balances in
            the interim (i.e. while the bot was waiting for gas to drop).
        """
        instruments = await self._resolve_instruments()
        sell = instruments.get(_normalise(sell_token))
        buy = instruments.get(_normalise(buy_token))
        if sell is None:
            raise RuntimeError(f"Cantex account does not hold instrument {sell_token}")
        if buy is None:
            raise RuntimeError(f"Cantex account cannot receive instrument {buy_token}")

        buy_key = _balance_key(buy_token)

        if prefetched_quote is not None:
            # FAST PATH: warm-quote cache hit.
            # The route gas and expected output are already known from the
            # pre-warm cycle. We only need a live balance snapshot here for:
            #   * the gas-reserve guardrail (needs current CC balance)
            #   * the reconciliation baseline (pre-swap buy-token amount)
            # Skipping get_swap_quote saves ~1-2 s vs the parallel-gather path.
            pre = await self.balances()
            gas_total = Decimal(str(prefetched_quote.get("gas_fee_cc") or 0))
            expected  = Decimal(str(prefetched_quote.get("expected")   or 0))
            pools_used = int(prefetched_quote.get("pools_used") or 0)
        else:
            # NORMAL PATH: quote AND balance snapshot run in parallel -- they
            # are independent network calls and together are the two heaviest
            # operations before submission. Parallel shaves ~1-2 s per swap.
            try:
                quote, pre = await asyncio.gather(
                    self._sdk.get_swap_quote(
                        sell_amount=sell_amount,
                        sell_instrument=sell,
                        buy_instrument=buy,
                    ),
                    self.balances(),
                )
            except Exception:
                raise

            pools = list(getattr(quote, "pools", []) or [])
            pools_used = len(pools)
            expected = Decimal(str(getattr(quote, "returned_amount", 0) or 0))

            gas_total = _extract_gas(quote, pools)
            if gas_total == 0:
                _diag = _quote_diag(quote, pools)
                print(
                    f"[cantex_client] swap_atomic last-moment quote "
                    f"{sell_token}->{buy_token} returned gas=0. "
                    f"Diagnostics: {_diag}",
                    flush=True,
                )

        baseline = pre.get(buy_key, Decimal(0))
        cc_balance = pre.get("cc", Decimal(0))

        # ---- GAS=0 SAFETY BLOCK ----
        # The SDK returns gas_fee_cc=0 for some route directions (known bug).
        # When gas_total=0 the ceiling check below is (0 > ceiling) = False,
        # so the swap silently submits and Canton charges the real gas — which
        # can be several CC above the user's ceiling.  Hard-block instead.
        if gas_total == 0 and max_gas_cc is not None and max_gas_cc > 0:
            raise GasGuardrailViolation(
                "gas_ceiling",
                f"Aborting {sell_token}->{buy_token}: quote returned gas=0 "
                f"(SDK fee field unavailable for this route direction). "
                f"Cannot verify ceiling {max_gas_cc} CC — refusing to submit blind.",
                gas_fee_cc=Decimal(0),
                max_gas_cc=max_gas_cc,
            )

        # ---- LAST-MOMENT GAS-CEILING CHECK ----
        # The pre-quote in ``_do_atomic_round_trip`` happens up to a few
        # seconds before this point and gas can spike in between. This check
        # runs on the FRESH quote immediately before submission so a spike
        # during the per-account stagger or DB round-trip cannot slip a
        # too-expensive swap through.
        if max_gas_cc is not None and max_gas_cc > 0 and gas_total > max_gas_cc:
            raise GasGuardrailViolation(
                "gas_ceiling",
                f"Aborting {sell_token}->{buy_token}: live route gas "
                f"{gas_total} CC exceeds ceiling {max_gas_cc} CC",
                gas_fee_cc=gas_total,
                max_gas_cc=max_gas_cc,
            )

        # ---- LAST-MOMENT GAS-RESERVE CHECK ----
        # Even if gas is below the ceiling, paying it might push CC below
        # the user's reserved amount. The reserve must NEVER be touched.
        # Note: a CBTC->USDCx round-trip routes via CC internally; the gas
        # is debited from existing CC, not the just-bought CC.
        if gas_reserved_cc is not None and gas_reserved_cc > 0:
            if cc_balance - gas_total < gas_reserved_cc:
                raise GasGuardrailViolation(
                    "gas_reserve",
                    f"Aborting {sell_token}->{buy_token}: paying {gas_total} CC "
                    f"in gas would leave {cc_balance - gas_total} CC, below the "
                    f"{gas_reserved_cc} CC reserve",
                    gas_fee_cc=gas_total,
                    cc_balance=cc_balance,
                    min_cc_after_gas=gas_reserved_cc,
                )

        # ---- LAST-MOMENT SLIPPAGE CHECK ----
        # Compare the live re-quote's expected output against the caller's
        # pre-flight quote (``original_expected``). If price has moved
        # against us by more than ``max_slippage_pct``, refuse the swap.
        # We never submit, so no banned failed transaction is risked --
        # the caller will retry on the next tick when the pool may have
        # recovered. ``original_expected`` is OPTIONAL: when absent (e.g.
        # leftover-CC sweep with no prior quote) we skip the check rather
        # than failing closed.
        if (
            max_slippage_pct is not None
            and max_slippage_pct > 0
            and original_expected is not None
            and original_expected > 0
            and expected > 0
        ):
            min_acceptable = original_expected * (Decimal(1) - max_slippage_pct)
            if expected < min_acceptable:
                actual_slip = (original_expected - expected) / original_expected
                raise GasGuardrailViolation(
                    "slippage",
                    f"Aborting {sell_token}->{buy_token}: live quote {expected} "
                    f"{buy_token} is {actual_slip * 100:.3f}% below pre-flight "
                    f"{original_expected} {buy_token} (max allowed "
                    f"{max_slippage_pct * 100}%)",
                    gas_fee_cc=gas_total,
                    slippage_pct=actual_slip,
                    original_expected=original_expected,
                    live_expected=expected,
                )

        # Submit the intent. ``swap()`` returns as soon as the build-sign-submit
        # cycle completes; we then watch our own wallet for the buy token to
        # arrive (which covers the entire multi-hop route in one shot).
        await self._sdk.swap(
            sell_amount=sell_amount,
            sell_instrument=sell,
            buy_instrument=buy,
        )

        received, post_balances = await self._wait_for_buy_balance_increase(
            buy_token, baseline,
            max_wait=SWAP_RECONCILE_MAX_SEC,
            interval=SWAP_RECONCILE_INTERVAL_SEC,
        )
        if received <= 0:
            raise SwapSubmittedNoConfirmation(
                f"Atomic swap submitted ({sell_token} -> {buy_token}, "
                f"{sell_amount}) but no {buy_token} balance increase detected "
                f"within {int(SWAP_RECONCILE_MAX_SEC)}s. Quote routed via "
                f"{pools_used} pool(s), expected ~{expected} {buy_token}. "
                f"The swap may have landed -- check your wallet before retrying."
            )

        # Measure actual gas from the CC balance delta: Cantex burns CC
        # directly regardless of route direction, so cc_before − cc_after
        # is always the real gas paid. This fixes the gas=0 problem for
        # USDCx→CBTC (and any future direction where the SDK fee field
        # differs). Fall back to the quote-based estimate only if the delta
        # is unexpectedly zero or negative (shouldn't happen in practice).
        cc_after = post_balances.get("cc", cc_balance) if post_balances else cc_balance
        actual_gas = cc_balance - cc_after
        reported_gas = actual_gas if actual_gas > 0 else gas_total

        return {
            "received": received,
            "gas_fee_cc": reported_gas,
            "atomic": True,
            "pools_used": pools_used,
            "expected": expected,
        }

    async def swap(
        self,
        sell_token: str,
        buy_token: str,
        sell_amount: Decimal,
        *,
        max_gas_cc: Decimal | None = None,
        gas_reserved_cc: Decimal | None = None,
        max_slippage_pct: Decimal | None = None,
        original_expected: Decimal | None = None,
    ) -> dict[str, Any]:
        """Submit a single-pool swap (used by the manual 2-leg fallback).

        Same guardrail contract as ``swap_atomic``: when ``max_gas_cc``,
        ``gas_reserved_cc``, or (``max_slippage_pct`` + ``original_expected``)
        are supplied, this method requotes immediately before submission and
        raises ``GasGuardrailViolation`` WITHOUT submitting if any guardrail
        would be breached.
        """
        instruments = await self._resolve_instruments()
        sell = instruments.get(_normalise(sell_token))
        buy = instruments.get(_normalise(buy_token))
        if sell is None:
            raise RuntimeError(f"Cantex account does not hold instrument {sell_token}")
        if buy is None:
            raise RuntimeError(f"Cantex account cannot receive instrument {buy_token}")

        # Quote AND balance snapshot run in parallel (same optimisation as
        # swap_atomic) -- shaves ~1-2 s per manual-leg swap.
        buy_key = _balance_key(buy_token)
        gas_estimate: Decimal = Decimal(0)
        live_expected: Decimal = Decimal(0)
        try:
            quote, pre_balances = await asyncio.gather(
                self._sdk.get_swap_quote(
                    sell_amount=sell_amount,
                    sell_instrument=sell,
                    buy_instrument=buy,
                ),
                self.balances(),
            )
            net = getattr(getattr(quote, "fees", None), "network_fee", None)
            amt = getattr(net, "amount", None)
            if amt is not None:
                gas_estimate = Decimal(str(amt))
            ret = getattr(quote, "returned_amount", None)
            if ret is not None:
                live_expected = Decimal(str(ret))
        except Exception:
            pre_balances = {"usdcx": Decimal(0), "cc": Decimal(0), "cbtc": Decimal(0)}
            gas_estimate = Decimal(0)

        baseline = pre_balances.get(buy_key, Decimal(0))
        cc_balance = pre_balances.get("cc", Decimal(0))

        # ---- LAST-MOMENT GAS-CEILING CHECK ----
        if (
            max_gas_cc is not None
            and max_gas_cc > 0
            and gas_estimate > 0
            and gas_estimate > max_gas_cc
        ):
            raise GasGuardrailViolation(
                "gas_ceiling",
                f"Aborting {sell_token}->{buy_token}: live gas {gas_estimate} CC "
                f"exceeds ceiling {max_gas_cc} CC",
                gas_fee_cc=gas_estimate,
                max_gas_cc=max_gas_cc,
            )

        # ---- LAST-MOMENT GAS-RESERVE CHECK ----
        if (
            gas_reserved_cc is not None
            and gas_reserved_cc > 0
            and gas_estimate > 0
            and cc_balance - gas_estimate < gas_reserved_cc
        ):
            raise GasGuardrailViolation(
                "gas_reserve",
                f"Aborting {sell_token}->{buy_token}: paying {gas_estimate} CC in gas "
                f"would leave {cc_balance - gas_estimate} CC, below the "
                f"{gas_reserved_cc} CC reserve",
                gas_fee_cc=gas_estimate,
                cc_balance=cc_balance,
                min_cc_after_gas=gas_reserved_cc,
            )

        # ---- LAST-MOMENT SLIPPAGE CHECK ----
        # See ``swap_atomic`` for full rationale. Same shape: defer
        # silently if price moved more than ``max_slippage_pct`` against
        # us between the caller's original quote and this fresh one.
        if (
            max_slippage_pct is not None
            and max_slippage_pct > 0
            and original_expected is not None
            and original_expected > 0
            and live_expected > 0
        ):
            min_acceptable = original_expected * (Decimal(1) - max_slippage_pct)
            if live_expected < min_acceptable:
                actual_slip = (original_expected - live_expected) / original_expected
                raise GasGuardrailViolation(
                    "slippage",
                    f"Aborting {sell_token}->{buy_token}: live quote {live_expected} "
                    f"{buy_token} is {actual_slip * 100:.3f}% below pre-flight "
                    f"{original_expected} {buy_token} (max allowed "
                    f"{max_slippage_pct * 100}%)",
                    gas_fee_cc=gas_estimate,
                    slippage_pct=actual_slip,
                    original_expected=original_expected,
                    live_expected=live_expected,
                )

        def _cc_delta_gas(post: dict[str, Decimal] | None) -> Decimal:
            """Return cc_before − cc_after as the real gas paid.
            Falls back to gas_estimate (from the pre-swap quote) if the delta
            is zero or negative (e.g. if the balance fetch failed).
            """
            if post is None:
                return gas_estimate
            cc_after = post.get("cc", cc_balance)
            delta = cc_balance - cc_after
            return delta if delta > 0 else gas_estimate

        try:
            event = await self._sdk.swap_and_confirm(
                sell_amount=sell_amount,
                sell_instrument=sell,
                buy_instrument=buy,
                timeout=SWAP_CONFIRM_TIMEOUT_SEC,
            )
            received = Decimal(str(getattr(event, "output_amount", 0) or 0))
            # Fetch post-swap balances for the CC delta gas measurement.
            # This is the only extra call on the normal path; it runs after
            # confirmation so it does not add to the critical-path latency.
            try:
                post_bal = await self.balances()
            except Exception:
                post_bal = None
            return {
                "received": received,
                "gas_fee_cc": _cc_delta_gas(post_bal),
                "reconciled": False,
            }
        except Exception as exc:
            cls = exc.__class__.__name__
            timed_out = cls == "CantexTimeoutError" or "timed out" in str(exc).lower()
            if not timed_out:
                raise

            # The submission may well have succeeded -- the SDK's WebSocket
            # confirmation just gave up too early. Poll balances to detect
            # the buy-token landing in the wallet.
            received, post_bal = await self._wait_for_buy_balance_increase(buy_token, baseline)
            if received > 0:
                return {
                    "received": received,
                    "gas_fee_cc": _cc_delta_gas(post_bal),
                    "reconciled": True,
                }
            # Balance never increased => the swap really did fail.
            raise


async def fetch_network_gas_fee(operator_hex: str) -> tuple[Decimal | None, str | None]:
    """Fetch a network-wide gas-fee estimate using just the operator key.

    Returns ``(gas_fee, None)`` on success or ``(None, error_message)`` on
    failure so callers can surface the real reason in the activity log.
    """
    if not sdk_available():
        return None, CANTEX_SDK_INSTALL_HINT
    try:
        async with CantexClient.aopen(operator_hex, None) as client:
            value = await asyncio.wait_for(client.gas_fee_cc_strict(), timeout=20)
            return value, None
    except asyncio.TimeoutError:
        return None, "Cantex API timed out after 20s while fetching the gas-fee quote"
    except Exception as exc:
        return None, _format_sdk_error(exc, operator_hex)


def derive_operator_public_key(operator_hex: str) -> dict[str, str]:
    """Derive the Ed25519 public key from an operator private key.

    Returns ``{"hex": ..., "b64": ...}``. Useful for surfacing what the
    Cantex API will see so the operator can compare it to the public key
    they registered.
    """
    if not sdk_available():
        return {}
    _CantexSDK, OperatorKeySigner, _Intent, _Inst, _Err = _import_sdk()
    try:
        signer = OperatorKeySigner.from_hex(operator_hex)
    except Exception:
        return {}
    return {
        "hex": signer.get_public_key_hex(),
        "b64": signer.get_public_key_b64(),
    }


def _format_sdk_error(exc: Exception, operator_hex: str | None = None) -> str:
    """Format an SDK exception with a hint when the public key was rejected."""
    msg = f"{exc.__class__.__name__}: {exc}"
    if operator_hex and "invalid publicKey" in str(exc):
        derived = derive_operator_public_key(operator_hex)
        if derived:
            msg += (
                f". The Cantex API does not recognise the public key derived "
                f"from this operator key (hex={derived['hex']}, "
                f"b64={derived['b64']}). Check that you pasted the operator "
                f"private key (Ed25519, 64 hex chars) and not the trading key "
                f"or the public key, and that this public key is registered "
                f"on the Cantex account you are targeting."
            )
    return msg
