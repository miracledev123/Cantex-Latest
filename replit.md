# CANTEX-SWAP Bot

## What this project is

A fully autonomous trading bot and live dashboard for the **Cantex DEX** on the Canton network. The bot executes atomic 2-leg round-trip swaps (USDCx → CC → CBTC, then CBTC → CC → USDCx) across a fleet of accounts in parallel. It watches the Canton gas fee in real time and fires swaps in under 1 second the moment gas drops below a configured ceiling. The dashboard lets an operator add/remove accounts, tune trading parameters, watch every swap and activity log entry, and monitor bot health 24/7.

---

## Monorepo layout

```
/
├── artifacts/
│   ├── cantex-swap/          React + Vite dashboard (serves at /)
│   └── api-server/           Express 5 REST API (serves at /api)
├── bot-worker/               Long-lived Python 3.11 process (trading loop)
│   └── src/cantex_swap_worker/
│       ├── __main__.py       Main tick loop, all tasks
│       ├── db.py             Async Postgres access (psycopg3)
│       ├── cantex_client.py  Wraps the vendored Cantex Python SDK
│       ├── crypto.py         Decrypt operator/trading keys (AES-GCM)
│       └── alerts.py         Gmail SMTP email alerts (heartbeat watchdog)
├── vendor/
│   └── cantex_sdk/           Private Cantex Python SDK (not on PyPI)
├── lib/
│   ├── api-spec/             OpenAPI 3.1 spec (openapi.yaml) — source of truth
│   ├── api-zod/              Zod schemas generated from OpenAPI (DO NOT edit manually)
│   ├── api-client-react/     Orval-generated TanStack Query hooks (DO NOT run orval)
│   └── db/                   Drizzle schema (TypeScript) + migrations
└── replit.md                 This file
```

---

## Workflows (always running)

| Workflow | Command | Port |
|---|---|---|
| `artifacts/cantex-swap: web` | `pnpm --filter @workspace/cantex-swap run dev` | 21775 (proxied at `/`) |
| `artifacts/api-server: API Server` | `pnpm --filter @workspace/api-server run dev` | 8080 (proxied at `/api`) |
| `Bot Worker` | `python -m cantex_swap_worker` | — (DB only) |
| `artifacts/mockup-sandbox: Component Preview Server` | `pnpm --filter @workspace/mockup-sandbox run dev` | 8081 |

---

## Tech stack

- **Frontend** — React 19 + Vite, TanStack Query, wouter routing, Tailwind CSS, shadcn/ui, dark "trading cockpit" theme
- **API** — Express 5, Drizzle ORM, Postgres (psycopg3 on the Python side), pino logging
- **Bot worker** — Python 3.11, asyncio, psycopg3 async pool (`prepare_threshold=None` to prevent cached plan errors)
- **Database** — Postgres (Replit Helium), `DATABASE_URL=postgresql://postgres:password@helium/heliumdb`
- **Shared libs** — `@workspace/api-spec`, `@workspace/api-zod`, `@workspace/api-client-react`, `@workspace/db`
- **Codegen** — Orval reads `lib/api-spec/openapi.yaml` and writes to `lib/api-zod/src/generated/` and `lib/api-client-react/src/generated/` — **never run orval** in this repo; edit generated files directly alongside openapi.yaml

---

## Database schema (`lib/db/src/schema/`)

### `bot_settings` (singleton, id = `'singleton'`)
All 12 tunable trading parameters:
- `maxTradesPerDay` — cap per account per UTC day
- `swapMode` — always `USDCx_CBTC_BACK_AND_FORTH`
- `pollIntervalSec` — main tick cadence (seconds)
- `takeProfitPct` — minimum profit to close a position (0 = disabled)
- `stopLossPct` — maximum loss before forced close (0 = disabled)
- `dailyDrawdownLimitCc` — daily CC gas budget cap (0 = disabled)
- `maxCcPerTrade` — CC cap per swap leg (0 = no cap)
- `gasReservedCc` — minimum CC always kept in wallet, never sold (default 1.0)
- `maxCantonGasFeeCc` — gas ceiling; bot only trades when gas ≤ this (default 0.24)
- `maxSlippagePct` — max tolerated price slippage (default 0.02 = 2%)
- `feeWatchIntervalSec` — how long between ticks when gas is high
- `randomDelayMinSec` / `randomDelayMaxSec` — random inter-account delay to avoid pattern detection

### `bot_state` (singleton, id = `'singleton'`)
Live state written by the bot worker:
- `running` — master on/off switch
- `startedAt` — when the bot was last started
- `currentGasFeeCc` — latest polled gas fee
- `lastSwapAt` — timestamp of last successful swap
- `lastWorkerHeartbeatAt` — updated every 5 s by the heartbeat task
- `totalSwapsAllTime`, `swapsTodayCount`, `swapsTodayDate`
- `totalSwapsDeferredAllTime`, `swapsDeferredTodayCount`, `swapsDeferredTodayDate`
- `lastGasDropAt` — when gas last crossed below the ceiling
- `lastGasDropReactionMs` — ms from detection to trading batch completion
- `warmQuoteHits`, `warmQuoteMisses` — pre-cached vs live quote usage
- `gasDropsTodayCount`, `gasDropsTodayDate` — resets at UTC midnight

### `accounts`
One row per trading account:
- `name`, `operatorKeyEnc`, `tradingKeyEnc` — display name + AES-GCM encrypted keys
- `paused` — per-account pause flag
- `status`, `statusMessage`, `partyAddress` — health check results
- `balanceUsdcx`, `balanceCc`, `balanceCbtc` — last known balances
- `swapsToday`, `swapsTodayDate`, `totalSwaps`
- `positionUsdcxSpent` — tracks open position for take-profit / stop-loss

### `swaps`
Every swap leg (one row per leg):
- `accountId`, `accountName`, `leg` (e.g. `USDCx_TO_CC`), `status` (`pending` / `success` / `failed`)
- `sellAmount`, `receivedAmount`, `gasFeeCc`, `error`

### `activity`
Info/warn/error log entries, optionally linked to an account.

---

## API routes (`artifacts/api-server/src/routes/`)

All routes are under `/api`. Security middleware applied globally:
- `helmet()` — HSTS, X-Content-Type-Options, referrer policy, etc.
- `cors()` — allows `*.replit.app`, `*.replit.dev`, `*.repl.co`, same-origin, and `ALLOWED_ORIGINS` env list
- `globalLimiter` — 600 req / 5 min per IP (skips `/api/ping` and `/api/keepalive`)
- `writeLimiter` — 60 req / 5 min per IP applied to all POST/PUT/DELETE routes
- `requireUuidParam` / `requireUuidQuery` — UUID format validation before any DB call
- Body size capped at 64 KB; error messages suppressed to "Internal server error" in production

| Method | Path | Notes |
|---|---|---|
| GET | `/api/ping` | Keepalive (no DB, < 1 ms) |
| GET | `/api/keepalive` | Alternate keepalive, HEAD supported |
| GET | `/api/healthz` | Health check |
| GET | `/api/bot/status` | Full bot state + settings summary |
| POST | `/api/bot/toggle` | `{ running: boolean }` — pause/resume all accounts |
| GET | `/api/accounts` | List all accounts (keys never returned) |
| POST | `/api/accounts` | Add account (encrypts keys immediately, name 1–64 chars) |
| DELETE | `/api/accounts/:id` | Unlink account |
| POST | `/api/accounts/:id/pause` | `{ paused: boolean }` |
| POST | `/api/accounts/:id/reset-count` | Reset today's swap count |
| GET | `/api/settings` | Current bot settings |
| PUT | `/api/settings` | Update settings (Zod-validated) |
| GET | `/api/swaps` | Paginated swap history (`limit`, `offset`, `accountId?`) |
| GET | `/api/activity` | Paginated activity log (`limit`, `offset`, `accountId?`) |

---

## Bot worker tasks (`bot-worker/src/cantex_swap_worker/__main__.py`)

Four async tasks run concurrently via `asyncio.gather`:

### 1. Main tick loop (`tick()`)
- Reads settings + state fresh from DB every tick
- At UTC midnight rolls over `swaps_today_count` and `gas_drops_today_count`
- If paused: refreshes balances only, sleeps `feeWatchIntervalSec`
- If gas > ceiling: logs a hold (throttled to 1/min), sleeps `feeWatchIntervalSec`
- If gas ≤ ceiling: fans out up to `MAX_PARALLEL_ACCOUNTS` (default 50) accounts **in parallel** via `asyncio.gather` + connection pool
- After trading batch: records `last_gas_drop_reaction_ms` if this tick was woken by the gas-watch task

### 2. Heartbeat task (`_heartbeat_task`)
- Writes `last_worker_heartbeat_at = now()` to DB every **5 seconds** (independent of trade load)
- Without this, the API would mark the worker offline after 30 s during long batch runs
- Also keeps `current_gas_fee_cc` live by writing `_LAST_GAS_FEE` cached by the gas-watch task

### 3. Gas-watch task (`_gas_watch_task`)
- Polls the Canton gas fee every **0.5 seconds** (tunable via `CANTEX_GAS_POLL_SEC`)
- Uses cached operator key and ceiling from the last tick — **no DB calls**
- On transition from gas > ceiling to gas ≤ ceiling: sets an asyncio Event that wakes the main tick immediately, achieving **sub-1s reaction time**
- Edge-detector only fires on the transition, not repeatedly while gas stays low

### 4. Watchdog task (`_watchdog_task`)
- Checks `last_worker_heartbeat_at` in the DB every **60 seconds**
- If heartbeat is stale by > 2 minutes: sends email alert to `olowookerejohnmbg@gmail.com` via Gmail SMTP (App Password in `GMAIL_APP_PASSWORD` secret), throttled to once per 10 minutes
- Sends a recovery email when the heartbeat resumes
- Crash alert also sent from `__main__` block if `asyncio.run(main())` raises

---

## Per-account trading (guardrails, never bypassed)

For each account the worker runs `_do_atomic_round_trip`:

1. **Pre-flight quote** — fetches live multi-hop quote, checks:
   - Quoted gas ≤ `max_canton_gas_fee_cc`
   - Post-gas CC balance ≥ `gas_reserved_cc`
   - Defers cleanly (no DB row) if either fails
2. **Warm quote cache** — quotes fetched during gas-high polling are cached for 8 s. If valid, the pre-flight step is skipped, saving ~1–2 s on the hot path
3. **Last-moment re-quote** (inside `CantexClient.swap`) — re-quotes immediately before signing the intent. Raises `GasGuardrailViolation` without submitting if gas spiked between pre-flight and submission
4. **Slippage check** — if fresh quote < `expected * (1 − maxSlippagePct)`, raises `GasGuardrailViolation(kind="slippage")`; trade is never submitted
5. **Take-profit / stop-loss** on the closing leg

Deferred swaps are **never submitted** to the chain — they cannot count as failed transactions.

---

## Encryption

Account keys (`operatorKey`, `tradingKey`) are encrypted with **AES-256-GCM**:
- Key derived from `SESSION_SECRET` via HKDF-SHA256
- Stored as `iv:tag:ciphertext` (base64, colon-separated) in `accounts.operator_key_enc` / `trading_key_enc`
- Keys are **never returned to the frontend** at any point
- TypeScript side: `artifacts/api-server/src/lib/crypto.ts`
- Python side: `bot-worker/src/cantex_swap_worker/crypto.py`

---

## Keepalive / 24-7 operation

On startup the API server calls `registerKeepalive()` (`artifacts/api-server/src/lib/cronjob-keepalive.ts`):
- Uses the `CRONJOB_API_KEY` secret to call the cron-job.org API
- Auto-creates or updates job ID `7555169` to ping `KEEPALIVE_URL` (`https://cantex-s-mainzip--miracledevparod.replit.app/api/ping`) every **1 minute**
- This keeps the Autoscale instance warm so the Python bot worker process never gets killed

---

## Environment variables / secrets

| Name | Type | Required | Purpose |
|---|---|---|---|
| `DATABASE_URL` | Env | Yes | Postgres connection string |
| `SESSION_SECRET` | Secret | Yes | AES key derivation for account key encryption |
| `CRONJOB_API_KEY` | Secret | Yes | cron-job.org API key for keepalive job management |
| `GMAIL_APP_PASSWORD` | Secret | Yes | Gmail App Password for offline/crash alert emails |
| `KEEPALIVE_URL` | Env (shared) | Yes | Public URL the cron-job pings (set to deployed `/api/ping`) |
| `ALLOWED_ORIGINS` | Env | No | Extra CORS origins (comma-separated) |
| `MAX_PARALLEL_ACCOUNTS` | Env | No | Default 50; max accounts per tick batch |
| `DB_POOL_MAX` | Env | No | Default 12; max psycopg3 pool connections |
| `CANTEX_GAS_POLL_SEC` | Env | No | Default 0.5; gas-watch poll interval |
| `CANTEX_WARM_QUOTE_MAX_AGE_SEC` | Env | No | Default 8; max age of a pre-cached quote |
| `HEARTBEAT_INTERVAL_SEC` | Env | No | Default 5; heartbeat DB write interval |

---

## Frontend pages (`artifacts/cantex-swap/src/pages/`)

| File | Route | Purpose |
|---|---|---|
| `overview.tsx` | `/` | Dashboard: 5 KPI cards, account fleet chips, recent swaps, activity log, gas-drop reaction banner, warm-quote cache stats |
| `accounts.tsx` | `/accounts` | Full account management: add, pause/resume, unlink, per-account balance cards |
| `swaps-history.tsx` | `/swaps` | Paginated swap history, account filter dropdown, status tabs, gas-this-page total |
| `activity-history.tsx` | `/activity` | Paginated activity log, account filter, level filter |
| `settings.tsx` | `/settings` | All 12 bot settings, save with optimistic update |
| `not-found.tsx` | `*` | 404 page |

### Dashboard KPI cards (5)
1. **Total Accounts** — total + active count
2. **Total Swaps** — all-time + deferred today / all-time
3. **Gas Drops Today** — times gas crossed below ceiling today (resets midnight UTC)
4. **Uptime** — how long since bot was last started (from `startedAt` in DB, not browser session)
5. **Canton Gas** — live gas fee, green/red vs ceiling

---

## Shared libraries

### `lib/api-spec/openapi.yaml`
The single source of truth for all API types. When you add a field:
1. Add it to the YAML schema
2. Add it to `lib/api-zod/src/generated/` (Zod schema + TypeScript type)
3. Add it to `lib/api-client-react/src/generated/api.schemas.ts`
4. Rebuild: `cd lib/api-client-react && pnpm exec tsc --build`
5. Add it to the API route response (Express)
6. **Do NOT run orval** — it overwrites files and breaks customizations

### `lib/db/src/schema/`
Drizzle schema. After changing a schema file:
- Run `pnpm --filter @workspace/db run push --force` to push to the dev DB (non-destructive)
- Rebuild: `cd lib/db && pnpm exec tsc --build`

---

## Key conventions

- **Never run orval** — the API client is generated but then manually maintained. Running orval will overwrite `lib/api-client-react` and `lib/api-zod` and break customizations.
- **Never hardcode port numbers** — the API reads `PORT` from env; the frontend Vite config reads `PORT` from env.
- **`prepare_threshold: None`** on the psycopg3 pool — prevents "cached plan must not change result type" crashes after schema migrations.
- **All write routes use `writeLimiter`** — import from `lib/middleware.ts` and apply to every POST/PUT/DELETE.
- **All `:id` params use `requireUuidParam`** — validate UUID format before any DB query.
- **Account keys never leave the server** — `rowToApi()` in accounts.ts deliberately omits `operatorKeyEnc` and `tradingKeyEnc`.
- **Bot worker talks to the DB directly** (psycopg3), not to the API server. It writes heartbeats, swap rows, and activity log entries.
- **The Cantex SDK** is at `vendor/cantex_sdk`, installed via `uv pip install ./vendor/cantex_sdk`. It is not on PyPI. Without it, `sdk_available()` returns False and the worker logs a hint but stays alive (heartbeat, dashboard, settings, account management all work).

---

## Production deployment

The project is deployed on **Replit Autoscale** at:
`https://cantex-s-mainzip--miracledevparod.replit.app`

- `scripts/build-prod.sh` — installs `cantex_sdk` + bot-worker, builds the Node API
- `scripts/start-prod.sh` — starts Node API in foreground, supervises Python worker in background with auto-restart on crash
- cron-job.org job 7555169 pings `/api/ping` every 60 s to keep Autoscale warm
- Alert emails sent to `olowookerejohnmbg@gmail.com` when heartbeat goes stale > 2 min

To republish after changes: use the **Publish** button in the Replit header and select Autoscale.

### uv / Python build fix (important)

Replit's production build container sets `UV_PROJECT_ENVIRONMENT=/home/runner/workspace/.pythonlibs` via Nix but creates that directory with only a `lib/` subdirectory (no Python binary). This causes `uv lock` to fail with "not a valid Python environment".

**Fix applied**: A production-scoped `UV_PROJECT_ENVIRONMENT=/home/runner/workspace/.venv` env var is set via Replit's environment-secrets system. In the build container this overrides the Nix-set value, so uv creates a fresh venv at `.venv` and `uv lock` succeeds. `.venv` is in `.gitignore`.

---

## Common tasks

### Add a new field to the bot status API
1. Add column to `lib/db/src/schema/settings.ts` (`botStateTable`)
2. Push schema: `pnpm --filter @workspace/db run push --force`
3. Rebuild db lib: `cd lib/db && pnpm exec tsc --build`
4. Add field to `openapi.yaml` under `BotStatus`
5. Add field to `lib/api-client-react/src/generated/api.schemas.ts` (`BotStatus` interface)
6. Add field to `lib/api-zod/src/generated/types/botStatus.ts` and the Zod schema in `lib/api-zod/src/generated/api.ts`
7. Rebuild api-client: `cd lib/api-client-react && pnpm exec tsc --build`
8. Return the field from both GET `/api/bot/status` and POST `/api/bot/toggle` in `bot.ts` (they share `stateToStatus()`)
9. Write the field from the Python worker in `db.py`
10. Use it in `overview.tsx`

### Add a new account action
1. Add route to `artifacts/api-server/src/routes/accounts.ts` with `writeLimiter` + `requireUuidParam("id")`
2. Add endpoint to `lib/api-spec/openapi.yaml`
3. Add the hook manually to `lib/api-client-react/src/generated/api.ts` and types to `api.schemas.ts`
4. Rebuild api-client, use the hook in the frontend

### Change a bot setting default
Edit `lib/db/src/schema/settings.ts` (`botSettingsTable` defaults), push schema, rebuild db lib.
