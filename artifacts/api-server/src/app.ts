import express, { type Express, type Request, type Response, type NextFunction } from "express";
import cors from "cors";
import pinoHttp from "pino-http";
import router from "./routes";
import { logger } from "./lib/logger";
import { globalLimiter } from "./lib/middleware";

const app: Express = express();
app.set("trust proxy", 1);

app.use(
  pinoHttp({
    logger,
    serializers: {
      req(req) {
        return {
          id: req.id,
          method: req.method,
          url: req.url?.split("?")[0],
        };
      },
      res(res) {
        return {
          statusCode: res.statusCode,
        };
      },
    },
  }),
);
app.use(cors());
app.use(express.json());
app.use(express.urlencoded({ extended: true }));
app.use(globalLimiter);

app.get("/api/ping", (_req, res) => {
  res.set("Cache-Control", "no-store");
  res.json({ ok: true, t: Date.now() });
});

app.use("/api", router);

// eslint-disable-next-line @typescript-eslint/no-unused-vars
app.use((err: Error, _req: Request, res: Response, _next: NextFunction) => {
  const isCors = err.message.startsWith("CORS:");
  const status = isCors ? 403 : 500;
  logger.error({ err }, err.message);
  const safe = isCors || process.env["NODE_ENV"] !== "production";
  res.status(status).json({ error: safe ? err.message : "Internal server error" });
});

export default app;
