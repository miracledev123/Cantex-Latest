import { pgTable, text, integer, numeric, boolean, timestamp } from "drizzle-orm/pg-core";

// Singleton row keyed by id = 'singleton'
export const botSettingsTable = pgTable("bot_settings", {
  id: text("id").primaryKey().default("singleton"),
  maxTradesPerDay: integer("max_trades_per_day").notNull().default(30),
  swapMode: text("swap_mode").notNull().default("USDCx_CBTC_BACK_AND_FORTH"),
  pollIntervalSec: numeric("poll_interval_sec", { precision: 10, scale: 3 }).notNull().default("3"),
  takeProfitPct: numeric("take_profit_pct", { precision: 12, scale: 6 }).notNull().default("0"),
  stopLossPct: numeric("stop_loss_pct", { precision: 12, scale: 6 }).notNull().default("0"),
  dailyDrawdownLimitCc: numeric("daily_drawdown_limit_cc", { precision: 20, scale: 6 }).notNull().default("0"),
  maxCcPerTrade: numeric("max_cc_per_trade", { precision: 20, scale: 6 }).notNull().default("0"),
  gasReservedCc: numeric("gas_reserved_cc", { precision: 20, scale: 6 }).notNull().default("1.0"),
  maxCantonGasFeeCc: numeric("max_canton_gas_fee_cc", { precision: 20, scale: 6 }).notNull().default("0.24"),
  maxSlippagePct: numeric("max_slippage_pct", { precision: 8, scale: 6 }).notNull().default("0.02"),
  feeWatchIntervalSec: numeric("fee_watch_interval_sec", { precision: 10, scale: 3 }).notNull().default("3"),
  randomDelayMinSec: numeric("random_delay_min_sec", { precision: 10, scale: 3 }).notNull().default("60"),
  randomDelayMaxSec: numeric("random_delay_max_sec", { precision: 10, scale: 3 }).notNull().default("300"),
  updatedAt: timestamp("updated_at", { withTimezone: true }).notNull().defaultNow(),
});

// Bot global state — also a singleton
export const botStateTable = pgTable("bot_state", {
  id: text("id").primaryKey().default("singleton"),
  running: boolean("running").notNull().default(true),
  startedAt: timestamp("started_at", { withTimezone: true }),
  currentGasFeeCc: numeric("current_gas_fee_cc", { precision: 20, scale: 6 }),
  lastSwapAt: timestamp("last_swap_at", { withTimezone: true }),
  lastWorkerHeartbeatAt: timestamp("last_worker_heartbeat_at", { withTimezone: true }),
  totalSwapsAllTime: integer("total_swaps_all_time").notNull().default(0),
  swapsTodayCount: integer("swaps_today_count").notNull().default(0),
  swapsTodayDate: text("swaps_today_date"),
  totalSwapsDeferredAllTime: integer("total_swaps_deferred_all_time").notNull().default(0),
  swapsDeferredTodayCount: integer("swaps_deferred_today_count").notNull().default(0),
  swapsDeferredTodayDate: text("swaps_deferred_today_date"),
  lastGasDropAt: timestamp("last_gas_drop_at", { withTimezone: true }),
  lastGasDropReactionMs: integer("last_gas_drop_reaction_ms"),
  warmQuoteHits: integer("warm_quote_hits").notNull().default(0),
  warmQuoteMisses: integer("warm_quote_misses").notNull().default(0),
  gasDropsTodayCount: integer("gas_drops_today_count").notNull().default(0),
  gasDropsTodayDate: text("gas_drops_today_date"),
  syncBalancesRequestedAt: timestamp("sync_balances_requested_at", { withTimezone: true }),
  updatedAt: timestamp("updated_at", { withTimezone: true }).notNull().defaultNow(),
});

export type BotSettingsRow = typeof botSettingsTable.$inferSelect;
export type BotStateRow = typeof botStateTable.$inferSelect;
