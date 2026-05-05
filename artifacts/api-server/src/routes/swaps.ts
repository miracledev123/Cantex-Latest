import { Router, type IRouter } from "express";
import { db, swapsTable, accountsTable, botStateTable } from "@workspace/db";
import { eq, desc, sql } from "drizzle-orm";
import { requireUuidQuery } from "../lib/middleware";

const RECONCILE_MIN_AGE_SEC = 240;

const LEG_TOKENS: Record<string, { sell: "usdcx" | "cc" | "cbtc"; buy: "usdcx" | "cc" | "cbtc" }> = {
  USDCx_TO_CC:   { sell: "usdcx", buy: "cc" },
  CC_TO_CBTC:    { sell: "cc",    buy: "cbtc" },
  CBTC_TO_CC:    { sell: "cbtc",  buy: "cc" },
  CC_TO_USDCx:   { sell: "cc",    buy: "usdcx" },
  USDCx_TO_CBTC: { sell: "usdcx", buy: "cbtc" },
  CBTC_TO_USDCx: { sell: "cbtc",  buy: "usdcx" },
};

const BALANCE_COL = {
  usdcx: accountsTable.balanceUsdcx,
  cc:    accountsTable.balanceCc,
  cbtc:  accountsTable.balanceCbtc,
} as const;

const router: IRouter = Router();

router.get("/swaps", requireUuidQuery("accountId"), async (req, res) => {
  const limitRaw = req.query["limit"];
  const offsetRaw = req.query["offset"];
  const limit = Math.min(500, Math.max(1, Number(limitRaw) || 100));
  const offset = Math.max(0, Number(offsetRaw) || 0);
  const accountId = req.query["accountId"];

  const where =
    typeof accountId === "string" ? eq(swapsTable.accountId, accountId) : undefined;

  const rowsQuery = db
    .select()
    .from(swapsTable)
    .orderBy(desc(swapsTable.createdAt))
    .limit(limit)
    .offset(offset);
  const countQuery = db
    .select({ n: sql<number>`count(*)::int` })
    .from(swapsTable);

  const [rows, countRows] = await Promise.all([
    where ? rowsQuery.where(where) : rowsQuery,
    where ? countQuery.where(where) : countQuery,
  ]);

  res.json({
    items: rows.map((r) => ({
      id: r.id,
      accountId: r.accountId,
      accountName: r.accountName,
      leg: r.leg as "USDCx_TO_CC" | "CC_TO_CBTC" | "CBTC_TO_CC" | "CC_TO_USDCx",
      status: r.status as "pending" | "success" | "failed",
      sellAmount: r.sellAmount ?? null,
      receivedAmount: r.receivedAmount ?? null,
      gasFeeCc: r.gasFeeCc ?? null,
      error: r.error ?? null,
      reactionTimeMs: r.reactionTimeMs ?? null,
      createdAt: r.createdAt.toISOString(),
    })),
    total: countRows[0]?.n ?? 0,
    limit,
    offset,
  });
});

router.post("/swaps/:id/reconcile", async (req, res) => {
  const { id } = req.params;

  const [swap] = await db.select().from(swapsTable).where(eq(swapsTable.id, id)).limit(1);
  if (!swap) {
    res.status(404).json({ error: "Swap not found" });
    return;
  }
  if (swap.status !== "pending") {
    res.status(409).json({ error: `Swap is already ${swap.status}` });
    return;
  }

  const ageSec = (Date.now() - swap.createdAt.getTime()) / 1000;
  if (ageSec < RECONCILE_MIN_AGE_SEC) {
    const waitSec = Math.ceil(RECONCILE_MIN_AGE_SEC - ageSec);
    res.status(409).json({
      error: `Swap is only ${Math.floor(ageSec)}s old — reconcile is available after ${RECONCILE_MIN_AGE_SEC}s. Try again in ${waitSec}s.`,
    });
    return;
  }

  const tokens = LEG_TOKENS[swap.leg];
  if (!tokens) {
    res.status(422).json({ error: `Unknown leg type: ${swap.leg}` });
    return;
  }

  const [account] = await db
    .select()
    .from(accountsTable)
    .where(eq(accountsTable.id, swap.accountId))
    .limit(1);
  if (!account) {
    res.status(404).json({ error: "Account not found" });
    return;
  }

  const buyBal  = parseFloat(account[BALANCE_COL[tokens.buy]  as keyof typeof account] as string ?? "0");
  const sellBal = parseFloat(account[BALANCE_COL[tokens.sell] as keyof typeof account] as string ?? "0");
  const sellAmt = swap.sellAmount ? parseFloat(swap.sellAmount) : 0;

  const sellSpent  = sellAmt > 0 && sellBal < sellAmt * 0.5;
  const buyArrived = buyBal > 0.000001;
  const landed     = sellSpent || buyArrived;

  if (!landed) {
    res.json({
      outcome: "not_landed",
      message: `Balance check shows the swap has not yet settled (buy=${buyBal} ${tokens.buy.toUpperCase()}, sell_remaining=${sellBal} ${tokens.sell.toUpperCase()}). Try again shortly.`,
    });
    return;
  }

  const receivedAmount = buyBal.toFixed(18);
  const today = new Date().toISOString().slice(0, 10);

  await db
    .update(swapsTable)
    .set({ status: "success", receivedAmount, gasFeeCc: "0" })
    .where(eq(swapsTable.id, id));

  await db
    .update(accountsTable)
    .set({
      swapsToday: sql`${accountsTable.swapsToday} + 1`,
      swapsTodayDate: today,
      totalSwaps: sql`${accountsTable.totalSwaps} + 1`,
    })
    .where(eq(accountsTable.id, swap.accountId));

  await db
    .update(botStateTable)
    .set({
      swapsTodayCount:    sql`${botStateTable.swapsTodayCount} + 1`,
      swapsTodayDate:     today,
      totalSwapsAllTime:  sql`${botStateTable.totalSwapsAllTime} + 1`,
      lastSwapAt:         new Date(),
      updatedAt:          new Date(),
    })
    .where(eq(botStateTable.id, "singleton"));

  const [updated] = await db.select().from(swapsTable).where(eq(swapsTable.id, id)).limit(1);

  res.json({
    outcome: "success",
    message: `Reconciled: swap marked success (received ${receivedAmount} ${tokens.buy.toUpperCase()}).`,
    swap: {
      id: updated.id,
      accountId: updated.accountId,
      accountName: updated.accountName,
      leg: updated.leg,
      status: updated.status,
      sellAmount: updated.sellAmount ?? null,
      receivedAmount: updated.receivedAmount ?? null,
      gasFeeCc: updated.gasFeeCc ?? null,
      error: updated.error ?? null,
      reactionTimeMs: updated.reactionTimeMs ?? null,
      createdAt: updated.createdAt.toISOString(),
    },
  });
});

export default router;
