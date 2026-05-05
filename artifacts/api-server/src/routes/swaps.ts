import { Router, type IRouter } from "express";
import { db, swapsTable } from "@workspace/db";
import { eq, desc, sql } from "drizzle-orm";
import { requireUuidQuery } from "../lib/middleware";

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

export default router;
