import { rateLimit } from "express-rate-limit";
import type { Request, Response, NextFunction } from "express";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isUuid(v: unknown): v is string {
  return typeof v === "string" && UUID_RE.test(v);
}

export function requireUuidParam(param: string) {
  return (req: Request, res: Response, next: NextFunction): void => {
    const v = req.params[param];
    if (!isUuid(v)) {
      res.status(400).json({ error: `Invalid ${param}: must be a UUID` });
      return;
    }
    next();
  };
}

export function requireUuidQuery(param: string) {
  return (req: Request, res: Response, next: NextFunction): void => {
    const v = req.query[param];
    if (v !== undefined && !isUuid(v)) {
      res.status(400).json({ error: `Invalid query param ${param}: must be a UUID` });
      return;
    }
    next();
  };
}

const WINDOW_MS = 5 * 60 * 1000;

export const globalLimiter = rateLimit({
  windowMs: WINDOW_MS,
  max: 600,
  standardHeaders: true,
  legacyHeaders: false,
  message: { error: "Too many requests, please slow down." },
  skip: (req) => req.path === "/api/ping" || req.path === "/api/keepalive",
});

export const writeLimiter = rateLimit({
  windowMs: WINDOW_MS,
  max: 60,
  standardHeaders: true,
  legacyHeaders: false,
  message: { error: "Too many write requests, please slow down." },
});
