import { pgTable, text, timestamp, integer, boolean, numeric, uuid } from "drizzle-orm/pg-core";

export const accountsTable = pgTable("accounts", {
  id: uuid("id").primaryKey().defaultRandom(),
  name: text("name").notNull(),
  // AES-256-GCM ciphertexts encoded as iv:tag:ct (base64 segments)
  operatorKeyEnc: text("operator_key_enc").notNull(),
  tradingKeyEnc: text("trading_key_enc").notNull(),
  partyAddress: text("party_address"),
  paused: boolean("paused").notNull().default(false),
  status: text("status").notNull().default("unknown"), // unknown | ok | error
  statusMessage: text("status_message"),
  // running counters
  swapsToday: integer("swaps_today").notNull().default(0),
  totalSwaps: integer("total_swaps").notNull().default(0),
  swapsTodayDate: text("swaps_today_date"), // YYYY-MM-DD UTC; rolled over by worker
  // last known balances (Decimal stored as numeric strings)
  balanceUsdcx: numeric("balance_usdcx", { precision: 40, scale: 18 }).notNull().default("0"),
  balanceCc: numeric("balance_cc", { precision: 40, scale: 18 }).notNull().default("0"),
  balanceCbtc: numeric("balance_cbtc", { precision: 40, scale: 18 }).notNull().default("0"),
  // for daily drawdown: opening CC balance for the current UTC day
  openingCcToday: numeric("opening_cc_today", { precision: 40, scale: 18 }),
  openingCcDate: text("opening_cc_date"),
  // position tracking for take-profit / stop-loss on cBTC->USDCx leg
  // total USDCx spent buying current cBTC position, and current cBTC held from that position
  positionUsdcxSpent: numeric("position_usdcx_spent", { precision: 40, scale: 18 }).notNull().default("0"),
  positionCbtcHeld: numeric("position_cbtc_held", { precision: 40, scale: 18 }).notNull().default("0"),
  lastCheckedAt: timestamp("last_checked_at", { withTimezone: true }),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export type AccountRow = typeof accountsTable.$inferSelect;
export type InsertAccountRow = typeof accountsTable.$inferInsert;
