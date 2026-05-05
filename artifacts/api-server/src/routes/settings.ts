import { Router, type IRouter } from "express";
import { db, botSettingsTable, type BotSettingsRow } from "@workspace/db";
import { eq } from "drizzle-orm";
import { UpdateSettingsBody } from "@workspace/api-zod";
import { writeLimiter } from "../lib/middleware";

const router: IRouter = Router();

function rowToApi(row: BotSettingsRow) {
  return {
    maxTradesPerDay: row.maxTradesPerDay,
    swapMode: row.swapMode as "USDCx_CBTC_BACK_AND_FORTH",
    pollIntervalSec: Number(row.pollIntervalSec),
    takeProfitPct: Number(row.takeProfitPct),
    stopLossPct: Number(row.stopLossPct),
    dailyDrawdownLimitCc: Number(row.dailyDrawdownLimitCc),
    maxCcPerTrade: Number(row.maxCcPerTrade),
    gasReservedCc: Number(row.gasReservedCc),
    maxCantonGasFeeCc: Number(row.maxCantonGasFeeCc),
    maxSlippagePct: Number(row.maxSlippagePct),
    feeWatchIntervalSec: Number(row.feeWatchIntervalSec),
    randomDelayMinSec: Number(row.randomDelayMinSec),
    randomDelayMaxSec: Number(row.randomDelayMaxSec),
  };
}

async function ensureSettings(): Promise<BotSettingsRow> {
  const existing = await db
    .select()
    .from(botSettingsTable)
    .where(eq(botSettingsTable.id, "singleton"))
    .limit(1);
  if (existing[0]) return existing[0];
  const [created] = await db
    .insert(botSettingsTable)
    .values({ id: "singleton" })
    .returning();
  if (!created) throw new Error("Failed to create settings");
  return created;
}

router.get("/settings", async (_req, res) => {
  const row = await ensureSettings();
  res.json(rowToApi(row));
});

router.put("/settings", writeLimiter, async (req, res) => {
  const parsed = UpdateSettingsBody.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: "Invalid body", details: parsed.error.issues });
    return;
  }
  await ensureSettings();
  const v = parsed.data;
  const [updated] = await db
    .update(botSettingsTable)
    .set({
      maxTradesPerDay: v.maxTradesPerDay,
      swapMode: v.swapMode,
      pollIntervalSec: String(v.pollIntervalSec),
      takeProfitPct: String(v.takeProfitPct),
      stopLossPct: String(v.stopLossPct),
      dailyDrawdownLimitCc: String(v.dailyDrawdownLimitCc),
      maxCcPerTrade: String(v.maxCcPerTrade),
      gasReservedCc: String(v.gasReservedCc),
      maxCantonGasFeeCc: String(v.maxCantonGasFeeCc),
      maxSlippagePct: String(v.maxSlippagePct),
      feeWatchIntervalSec: String(v.feeWatchIntervalSec),
      randomDelayMinSec: String(v.randomDelayMinSec),
      randomDelayMaxSec: String(v.randomDelayMaxSec),
      updatedAt: new Date(),
    })
    .where(eq(botSettingsTable.id, "singleton"))
    .returning();
  if (!updated) {
    res.status(500).json({ error: "Update failed" });
    return;
  }
  res.json(rowToApi(updated));
});

export default router;
