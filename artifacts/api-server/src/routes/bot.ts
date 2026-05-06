import { Router, type IRouter } from "express";
import { db, botStateTable, botSettingsTable, accountsTable, activityTable, swapsTable, type BotStateRow } from "@workspace/db";
import { eq, count, desc, sql, avg, min, isNotNull } from "drizzle-orm";
import { ToggleBotBody } from "@workspace/api-zod";
import { utcDayStr } from "../lib/utc";
import { requireUuidQuery, writeLimiter } from "../lib/middleware";

const router: IRouter = Router();

const WORKER_HEARTBEAT_TIMEOUT_MS = 30_000;

async function ensureState(): Promise<BotStateRow> {
  const existing = await db
    .select()
    .from(botStateTable)
    .where(eq(botStateTable.id, "singleton"))
    .limit(1);
  if (existing[0]) return existing[0];
  const [created] = await db
    .insert(botStateTable)
    .values({ id: "singleton", running: true, startedAt: new Date() })
    .returning();
  if (!created) throw new Error("Failed to create bot state");
  return created;
}

async function ensureSettings() {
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

function today() {
  return utcDayStr();
}

function stateToStatus(state: BotStateRow, settings: { maxCantonGasFeeCc: string | null }, totalAccounts: number, activeAccounts: number) {
  const t = today();
  const maxGas = Number(settings.maxCantonGasFeeCc);
  const gas = state.currentGasFeeCc !== null ? Number(state.currentGasFeeCc) : null;
  const workerOnline = state.lastWorkerHeartbeatAt
    ? Date.now() - state.lastWorkerHeartbeatAt.getTime() < WORKER_HEARTBEAT_TIMEOUT_MS
    : false;
  const swapsToday = state.swapsTodayDate === t ? state.swapsTodayCount : 0;
  const swapsDeferredToday = state.swapsDeferredTodayDate === t ? state.swapsDeferredTodayCount : 0;
  const gasDropsToday = state.gasDropsTodayDate === t ? (state.gasDropsTodayCount ?? 0) : 0;

  return {
    running: state.running,
    startedAt: state.startedAt ? state.startedAt.toISOString() : null,
    currentGasFeeCc: gas,
    gasFeeOk: gas !== null ? gas <= maxGas : false,
    maxGasFeeCc: maxGas,
    totalAccounts,
    activeAccounts,
    swapsToday,
    totalSwaps: state.totalSwapsAllTime,
    swapsDeferredToday,
    totalSwapsDeferred: state.totalSwapsDeferredAllTime,
    lastSwapAt: state.lastSwapAt ? state.lastSwapAt.toISOString() : null,
    workerOnline,
    lastWorkerHeartbeatAt: state.lastWorkerHeartbeatAt
      ? state.lastWorkerHeartbeatAt.toISOString()
      : null,
    lastGasDropAt: state.lastGasDropAt ? state.lastGasDropAt.toISOString() : null,
    lastGasDropReactionMs: state.lastGasDropReactionMs ?? null,
    warmQuoteHits: state.warmQuoteHits ?? 0,
    warmQuoteMisses: state.warmQuoteMisses ?? 0,
    gasDropsToday,
  };
}

async function accountCounts() {
  const [{ value: total }] = await db.select({ value: count() }).from(accountsTable);
  const [{ value: active }] = await db
    .select({ value: count() })
    .from(accountsTable)
    .where(eq(accountsTable.paused, false));
  return { total: Number(total), active: Number(active) };
}

async function reactionTimeStats(): Promise<{
  avgMs: number | null;
  bestMs: number | null;
  lastMs: number | null;
}> {
  const [agg, lastRow] = await Promise.all([
    db
      .select({
        avgMs: avg(swapsTable.reactionTimeMs).mapWith(Number),
        bestMs: min(swapsTable.reactionTimeMs),
      })
      .from(swapsTable)
      .where(isNotNull(swapsTable.reactionTimeMs)),
    db
      .select({ reactionTimeMs: swapsTable.reactionTimeMs })
      .from(swapsTable)
      .where(isNotNull(swapsTable.reactionTimeMs))
      .orderBy(desc(swapsTable.createdAt))
      .limit(1),
  ]);
  const row = agg[0];
  if (!row) return { avgMs: null, bestMs: null, lastMs: null };
  return {
    avgMs: row.avgMs != null && !isNaN(row.avgMs) ? Math.round(row.avgMs) : null,
    bestMs: row.bestMs ?? null,
    lastMs: lastRow[0]?.reactionTimeMs ?? null,
  };
}

router.get("/bot/status", async (_req, res) => {
  const [state, settings, { total, active }, { avgMs, bestMs, lastMs }] = await Promise.all([
    ensureState(),
    ensureSettings(),
    accountCounts(),
    reactionTimeStats(),
  ]);
  res.json({
    ...stateToStatus(state, settings, total, active),
    avgReactionTimeMs: avgMs,
    bestReactionTimeMs: bestMs,
    lastSwapReactionTimeMs: lastMs,
  });
});

router.post("/bot/toggle", writeLimiter, async (req, res) => {
  const parsed = ToggleBotBody.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: "Invalid body", details: parsed.error.issues });
    return;
  }
  await ensureState();
  const newRunning = parsed.data.running;
  const [updated] = await db
    .update(botStateTable)
    .set({
      running: newRunning,
      startedAt: newRunning ? new Date() : null,
      updatedAt: new Date(),
    })
    .where(eq(botStateTable.id, "singleton"))
    .returning();

  await db.update(accountsTable).set({ paused: !newRunning });
  await db.insert(activityTable).values({
    level: "info",
    message: newRunning
      ? "Bot resumed by user (all accounts resumed)"
      : "Bot paused by user (all accounts paused)",
  });

  if (!updated) {
    res.status(500).json({ error: "Update failed" });
    return;
  }

  const [settings, { total, active }] = await Promise.all([ensureSettings(), accountCounts()]);
  res.json(stateToStatus(updated, settings, total, active));
});

router.post("/bot/sync-balances", writeLimiter, async (_req, res) => {
  await db
    .update(botStateTable)
    .set({ syncBalancesRequestedAt: new Date(), updatedAt: new Date() })
    .where(eq(botStateTable.id, "singleton"));
  res.json({ queued: true });
});

router.get("/activity", requireUuidQuery("accountId"), async (req, res) => {
  const limitRaw = req.query["limit"];
  const offsetRaw = req.query["offset"];
  const limit = Math.min(500, Math.max(1, Number(limitRaw) || 100));
  const offset = Math.max(0, Number(offsetRaw) || 0);
  const accountId = req.query["accountId"];

  const where =
    typeof accountId === "string" ? eq(activityTable.accountId, accountId) : undefined;

  const rowsQuery = db
    .select()
    .from(activityTable)
    .orderBy(desc(activityTable.createdAt))
    .limit(limit)
    .offset(offset);
  const countQuery = db.select({ n: sql<number>`count(*)::int` }).from(activityTable);

  const [rows, countRows] = await Promise.all([
    where ? rowsQuery.where(where) : rowsQuery,
    where ? countQuery.where(where) : countQuery,
  ]);

  res.json({
    items: rows.map((r) => ({
      id: r.id,
      accountId: r.accountId,
      accountName: r.accountName,
      level: r.level as "info" | "warn" | "error",
      message: r.message,
      createdAt: r.createdAt.toISOString(),
    })),
    total: countRows[0]?.n ?? 0,
    limit,
    offset,
  });
});

export default router;
