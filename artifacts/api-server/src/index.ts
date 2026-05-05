import app from "./app";
import { logger } from "./lib/logger";
import { registerKeepalive } from "./lib/cronjob-keepalive";

const rawPort = process.env["PORT"];

if (!rawPort) {
  throw new Error(
    "PORT environment variable is required but was not provided.",
  );
}

const port = Number(rawPort);

if (Number.isNaN(port) || port <= 0) {
  throw new Error(`Invalid PORT value: "${rawPort}"`);
}

app.listen(port, (err) => {
  if (err) {
    logger.error({ err }, "Error listening on port");
    process.exit(1);
  }

  logger.info({ port }, "Server listening");

  // Register/update the cron-job.org keepalive job so the server is pinged
  // every 1 minute and Autoscale never sleeps. Non-fatal if it fails.
  registerKeepalive().catch((e) => logger.error({ err: e }, "registerKeepalive uncaught"));
});
