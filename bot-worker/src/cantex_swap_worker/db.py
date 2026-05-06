"""Async Postgres access shared with the API server.

Reads bot settings/state and account rows; writes balances, swap rows,
activity log entries, and worker heartbeats. Schema lives in
``lib/db/src/schema/`` and is owned by Drizzle on the Node side; this module
talks to the same tables read-only-where-possible and uses parameterised SQL
for everything else.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL must be set")


async def connect() -> psycopg.AsyncConnection[Any]:
    return await psycopg.AsyncConnection.connect(DATABASE_URL, autocommit=True, row_factory=dict_row)


def utc_day_str(d: datetime | None = None) -> str:
    d = d or datetime.now(timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%d")


async def ensure_singletons(conn: psycopg.AsyncConnection[Any]) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO bot_settings (id) VALUES ('singleton') ON CONFLICT (id) DO NOTHING"
        )
        await cur.execute(
            "INSERT INTO bot_state (id, running, started_at) VALUES ('singleton', true, now()) "
            "ON CONFLICT (id) DO NOTHING"
        )


async def fetch_settings(conn: psycopg.AsyncConnection[Any]) -> dict[str, Any]:
    async with conn.cursor() as cur:
        await cur.execute("SELECT * FROM bot_settings WHERE id = 'singleton'")
        row = await cur.fetchone()
        if not row:
            raise RuntimeError("bot_settings singleton missing")
        return row


async def fetch_state(conn: psycopg.AsyncConnection[Any]) -> dict[str, Any]:
    async with conn.cursor() as cur:
        await cur.execute("SELECT * FROM bot_state WHERE id = 'singleton'")
        row = await cur.fetchone()
        if not row:
            raise RuntimeError("bot_state singleton missing")
        return row


async def fetch_active_accounts(conn: psycopg.AsyncConnection[Any]) -> list[dict[str, Any]]:
    async with conn.cursor() as cur:
        await cur.execute(
            "SELECT * FROM accounts WHERE paused = false ORDER BY created_at"
        )
        return list(await cur.fetchall())


async def update_heartbeat(
    conn: psycopg.AsyncConnection[Any], gas_fee: Decimal | None
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            "UPDATE bot_state SET last_worker_heartbeat_at = now(), "
            "current_gas_fee_cc = %s, updated_at = now() WHERE id = 'singleton'",
            (gas_fee,),
        )


async def clear_sync_balances_request(conn: psycopg.AsyncConnection[Any]) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            "UPDATE bot_state SET sync_balances_requested_at = NULL, updated_at = now() WHERE id = 'singleton'"
        )


async def rollover_state_if_needed(conn: psycopg.AsyncConnection[Any], state: dict[str, Any]) -> dict[str, Any]:
    today = utc_day_str()
    needs = (
        state.get("swaps_today_date") != today
        or state.get("swaps_deferred_today_date") != today
    )
    if not needs:
        return state
    async with conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE bot_state SET
                swaps_today_count = CASE WHEN swaps_today_date IS DISTINCT FROM %s THEN 0 ELSE swaps_today_count END,
                swaps_today_date = %s,
                swaps_deferred_today_count = CASE WHEN swaps_deferred_today_date IS DISTINCT FROM %s THEN 0 ELSE swaps_deferred_today_count END,
                swaps_deferred_today_date = %s
            WHERE id = 'singleton' RETURNING *
            """,
            (today, today, today, today),
        )
        row = await cur.fetchone()
        return row or state


async def rollover_account_if_needed(
    conn: psycopg.AsyncConnection[Any],
    account: dict[str, Any],
    current_cc: Decimal,
) -> dict[str, Any]:
    today = utc_day_str()
    needs = (
        account.get("swaps_today_date") != today
        or account.get("opening_cc_date") != today
    )
    if not needs:
        return account
    async with conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE accounts SET
                swaps_today = CASE WHEN swaps_today_date IS DISTINCT FROM %s THEN 0 ELSE swaps_today END,
                swaps_today_date = %s,
                opening_cc_today = CASE WHEN opening_cc_date IS DISTINCT FROM %s THEN %s ELSE opening_cc_today END,
                opening_cc_date = %s
            WHERE id = %s
            RETURNING *
            """,
            (today, today, today, current_cc, today, account["id"]),
        )
        row = await cur.fetchone()
        return row or account


async def update_balances(
    conn: psycopg.AsyncConnection[Any],
    account_id: str,
    balances: dict[str, Decimal],
    status: str,
    status_message: str | None,
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE accounts SET
                balance_usdcx = %s,
                balance_cc = %s,
                balance_cbtc = %s,
                status = %s,
                status_message = %s,
                last_checked_at = now()
            WHERE id = %s
            """,
            (
                balances["usdcx"],
                balances["cc"],
                balances["cbtc"],
                status,
                status_message,
                account_id,
            ),
        )


async def insert_pending_swap(
    conn: psycopg.AsyncConnection[Any],
    account_id: str,
    account_name: str,
    leg: str,
    sell_amount: Decimal,
    reaction_time_ms: int | None = None,
) -> str:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO swaps (account_id, account_name, leg, status, sell_amount, reaction_time_ms)
            VALUES (%s, %s, %s, 'pending', %s, %s)
            RETURNING id
            """,
            (account_id, account_name, leg, sell_amount, reaction_time_ms),
        )
        row = await cur.fetchone()
        if not row:
            raise RuntimeError("Failed to insert pending swap")
        return str(row["id"])


async def mark_swap_success(
    conn: psycopg.AsyncConnection[Any],
    swap_id: str,
    received: Decimal,
    gas_fee: Decimal,
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            "UPDATE swaps SET status = 'success', received_amount = %s, gas_fee_cc = %s WHERE id = %s",
            (received, gas_fee, swap_id),
        )


async def mark_swap_failed(
    conn: psycopg.AsyncConnection[Any], swap_id: str, error: str
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            "UPDATE swaps SET status = 'failed', error = %s WHERE id = %s",
            (error, swap_id),
        )


async def has_pending_swap_for_account(
    conn: psycopg.AsyncConnection[Any], account_id: str
) -> bool:
    """Return True if there is already a pending swap row for this account.

    Used as a guard in ``_process_account`` to prevent double-firing while a
    previous submission is still awaiting chain confirmation.
    """
    async with conn.cursor() as cur:
        await cur.execute(
            "SELECT 1 FROM swaps WHERE account_id = %s AND status = 'pending' LIMIT 1",
            (account_id,),
        )
        return await cur.fetchone() is not None


async def fetch_pending_swaps_older_than(
    conn: psycopg.AsyncConnection[Any], min_age_sec: float
) -> list[dict[str, Any]]:
    """Return pending swap rows older than ``min_age_sec`` seconds.

    Used by the runtime reconciler to find swaps whose confirmation polling
    timed out and that still need to be resolved via a live balance check.
    """
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT s.id, s.leg, s.sell_amount, s.account_id, s.account_name,
                   EXTRACT(EPOCH FROM (now() - s.created_at)) AS age_sec
            FROM swaps s
            WHERE s.status = 'pending'
              AND s.created_at < now() - make_interval(secs => %s)
            ORDER BY s.created_at
            """,
            (min_age_sec,),
        )
        return list(await cur.fetchall())


async def delete_swap(conn: psycopg.AsyncConnection[Any], swap_id: str) -> None:
    """Drop a swap row that never made it to the chain (e.g. deferred by a
    last-moment guardrail). We deliberately do NOT mark it failed: the swap
    was never submitted, so showing it in history as a failure is misleading
    and would dirty the dashboard.
    """
    async with conn.cursor() as cur:
        await cur.execute("DELETE FROM swaps WHERE id = %s", (swap_id,))


async def increment_account_after_swap(
    conn: psycopg.AsyncConnection[Any],
    account_id: str,
    new_position_usdcx_spent: Decimal,
    new_position_cbtc_held: Decimal,
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE accounts SET
                swaps_today = swaps_today + 1,
                swaps_today_date = %s,
                total_swaps = total_swaps + 1,
                position_usdcx_spent = %s,
                position_cbtc_held = %s
            WHERE id = %s
            """,
            (utc_day_str(), new_position_usdcx_spent, new_position_cbtc_held, account_id),
        )


async def increment_state_after_swap(
    conn: psycopg.AsyncConnection[Any],
    count: int = 1,
) -> None:
    """Increment swap counters by *count* legs (default 1).

    Pass ``count=2`` for paths that complete two legs in one call (e.g. the
    manual two-leg round-trip), so that ``total_swaps_all_time`` tracks
    individual legs rather than round-trips.  ``swaps_today_count`` is also
    incremented by the same amount so the dashboard stays consistent.
    """
    async with conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE bot_state SET
                swaps_today_count = swaps_today_count + %s,
                swaps_today_date = %s,
                total_swaps_all_time = total_swaps_all_time + %s,
                last_swap_at = now(),
                updated_at = now()
            WHERE id = 'singleton'
            """,
            (count, utc_day_str(), count),
        )


async def increment_state_after_deferred(conn: psycopg.AsyncConnection[Any]) -> None:
    """Bump the deferred-trade counters (held-back-by-guardrail).

    Called whenever a swap is refused at the very last moment by the
    gas-ceiling, gas-reserve, or slippage guardrail and was therefore
    never submitted to Cantex. These never count toward the daily trade
    cap (since no trade was placed), but the user wants visibility into
    how often the safety nets save them.
    """
    today = utc_day_str()
    async with conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE bot_state SET
                swaps_deferred_today_count = CASE
                    WHEN swaps_deferred_today_date IS DISTINCT FROM %s THEN 1
                    ELSE swaps_deferred_today_count + 1
                END,
                swaps_deferred_today_date = %s,
                total_swaps_deferred_all_time = total_swaps_deferred_all_time + 1,
                updated_at = now()
            WHERE id = 'singleton'
            """,
            (today, today),
        )


async def log_activity(
    conn: psycopg.AsyncConnection[Any],
    level: str,
    message: str,
    account_id: str | None = None,
    account_name: str | None = None,
) -> None:
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO activity (level, message, account_id, account_name) "
                "VALUES (%s, %s, %s, %s)",
                (level, message, account_id, account_name),
            )
            # Keep at most 50 rows — delete oldest beyond the cap.
            await cur.execute(
                "DELETE FROM activity WHERE id NOT IN ("
                "  SELECT id FROM activity ORDER BY created_at DESC LIMIT 50"
                ")"
            )
    except Exception as exc:  # pragma: no cover - logging is best-effort
        print(f"[worker] failed to write activity log: {exc!r}")


async def record_gas_drop_reaction(
    conn: psycopg.AsyncConnection[Any],
    drop_wall: datetime,
    reaction_ms: int,
) -> None:
    """Persist the last gas-drop detection timestamp and the time from drop
    to trading-batch completion so the dashboard can show reaction speed."""
    async with conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE bot_state SET
                last_gas_drop_at = %s,
                last_gas_drop_reaction_ms = %s,
                updated_at = now()
            WHERE id = 'singleton'
            """,
            (drop_wall, reaction_ms),
        )


async def increment_gas_drop_today(conn: psycopg.AsyncConnection[Any]) -> None:
    """Bump today's gas-drop-below-threshold counter (resets at UTC midnight)."""
    today = utc_day_str()
    async with conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE bot_state SET
                gas_drops_today_count = CASE
                    WHEN gas_drops_today_date IS DISTINCT FROM %s THEN 1
                    ELSE gas_drops_today_count + 1
                END,
                gas_drops_today_date = %s,
                updated_at = now()
            WHERE id = 'singleton'
            """,
            (today, today),
        )


async def increment_warm_hit(conn: psycopg.AsyncConnection[Any]) -> None:
    """Bump the all-time warm-quote hit counter (pre-cached quote was used)."""
    async with conn.cursor() as cur:
        await cur.execute(
            "UPDATE bot_state SET warm_quote_hits = warm_quote_hits + 1, "
            "updated_at = now() WHERE id = 'singleton'"
        )


async def increment_warm_miss(conn: psycopg.AsyncConnection[Any]) -> None:
    """Bump the all-time warm-quote miss counter (live quote had to be fetched)."""
    async with conn.cursor() as cur:
        await cur.execute(
            "UPDATE bot_state SET warm_quote_misses = warm_quote_misses + 1, "
            "updated_at = now() WHERE id = 'singleton'"
        )


async def set_status_message(
    conn: psycopg.AsyncConnection[Any], account_id: str, message: str | None
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            "UPDATE accounts SET status_message = %s WHERE id = %s",
            (message, account_id),
        )
