import { pgTable, text, timestamp, numeric, uuid, integer } from "drizzle-orm/pg-core";

export const swapsTable = pgTable("swaps", {
  id: uuid("id").primaryKey().defaultRandom(),
  accountId: uuid("account_id").notNull(),
  accountName: text("account_name").notNull(),
  leg: text("leg").notNull(), // USDCx_TO_CC | CC_TO_CBTC | CBTC_TO_CC | CC_TO_USDCx
  status: text("status").notNull(), // pending | success | failed
  sellAmount: numeric("sell_amount", { precision: 40, scale: 18 }),
  receivedAmount: numeric("received_amount", { precision: 40, scale: 18 }),
  gasFeeCc: numeric("gas_fee_cc", { precision: 20, scale: 6 }),
  error: text("error"),
  reactionTimeMs: integer("reaction_time_ms"),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export const activityTable = pgTable("activity", {
  id: uuid("id").primaryKey().defaultRandom(),
  accountId: uuid("account_id"),
  accountName: text("account_name"),
  level: text("level").notNull(), // info | warn | error
  message: text("message").notNull(),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export type SwapRow = typeof swapsTable.$inferSelect;
export type ActivityRow = typeof activityTable.$inferSelect;
