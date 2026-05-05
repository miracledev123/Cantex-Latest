import { Router, type IRouter } from "express";
import { db, accountsTable, type AccountRow } from "@workspace/db";
import { eq } from "drizzle-orm";
import { CreateAccountBody, ToggleAccountPauseBody } from "@workspace/api-zod";
import { encryptSecret } from "../lib/crypto";
import { utcDayStr } from "../lib/utc";
import { requireUuidParam, requireUuidQuery, writeLimiter } from "../lib/middleware";

const router: IRouter = Router();

function rowToApi(row: AccountRow) {
  const today = utcDayStr();
  const swapsToday = row.swapsTodayDate === today ? row.swapsToday : 0;
  return {
    id: row.id,
    name: row.name,
    paused: row.paused,
    status: row.status as "unknown" | "ok" | "error",
    statusMessage: row.statusMessage ?? null,
    partyAddress: row.partyAddress ?? null,
    createdAt: row.createdAt.toISOString(),
    lastCheckedAt: row.lastCheckedAt ? row.lastCheckedAt.toISOString() : null,
    swapsToday,
    totalSwaps: row.totalSwaps,
    balanceUsdcx: row.balanceUsdcx,
    balanceCc: row.balanceCc,
    balanceCbtc: row.balanceCbtc,
  };
}

router.get("/accounts", async (_req, res) => {
  const rows = await db.select().from(accountsTable).orderBy(accountsTable.createdAt);
  res.json(rows.map(rowToApi));
});

router.post("/accounts", writeLimiter, async (req, res) => {
  const parsed = CreateAccountBody.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: "Invalid body", details: parsed.error.issues });
    return;
  }
  const { name, operatorKey, tradingKey } = parsed.data;
  if (name.trim().length === 0 || name.length > 64) {
    res.status(400).json({ error: "Name must be 1–64 characters" });
    return;
  }
  const operatorKeyEnc = encryptSecret(operatorKey.trim());
  const tradingKeyEnc = encryptSecret(tradingKey.trim());
  const [row] = await db
    .insert(accountsTable)
    .values({ name: name.trim(), operatorKeyEnc, tradingKeyEnc })
    .returning();
  if (!row) {
    res.status(500).json({ error: "Insert failed" });
    return;
  }
  res.status(201).json(rowToApi(row));
});

router.delete("/accounts/:id", writeLimiter, requireUuidParam("id"), async (req, res) => {
  const id = req.params["id"] as string;
  await db.delete(accountsTable).where(eq(accountsTable.id, id));
  res.status(204).end();
});

router.post("/accounts/:id/pause", writeLimiter, requireUuidParam("id"), async (req, res) => {
  const id = req.params["id"] as string;
  const parsed = ToggleAccountPauseBody.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: "Invalid body", details: parsed.error.issues });
    return;
  }
  const [row] = await db
    .update(accountsTable)
    .set({ paused: parsed.data.paused })
    .where(eq(accountsTable.id, id))
    .returning();
  if (!row) {
    res.status(404).json({ error: "Account not found" });
    return;
  }
  res.json(rowToApi(row));
});

router.post("/accounts/:id/reset-count", writeLimiter, requireUuidParam("id"), async (req, res) => {
  const id = req.params["id"] as string;
  const [row] = await db
    .update(accountsTable)
    .set({ swapsToday: 0, swapsTodayDate: utcDayStr() })
    .where(eq(accountsTable.id, id))
    .returning();
  if (!row) {
    res.status(404).json({ error: "Account not found" });
    return;
  }
  res.json(rowToApi(row));
});

export default router;
