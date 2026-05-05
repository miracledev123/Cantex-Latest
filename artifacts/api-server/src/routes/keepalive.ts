import { Router, type IRouter } from "express";

const router: IRouter = Router();

/**
 * Lightweight ping endpoint used by external uptime monitors
 * (UptimeRobot, BetterStack, cron-job.org, etc.) to keep an Autoscale
 * deployment instance warm so the bundled bot worker never gets shut down
 * due to inactivity.
 *
 * Make NO database calls here -- the goal is sub-millisecond response so
 * the Autoscale instance accepts the request, holds the warm worker
 * process, and returns. Pinging this every 60s from a free uptime service
 * is enough to keep the worker trading 24/7 on a free Replit account.
 */
router.get("/keepalive", (_req, res) => {
  res.set("Cache-Control", "no-store");
  res.json({ ok: true, ts: Date.now() });
});

router.head("/keepalive", (_req, res) => {
  res.set("Cache-Control", "no-store");
  res.status(200).end();
});

export default router;
