import { logger } from "./logger";

const CRONJOB_API = "https://api.cron-job.org";
const JOB_TITLE = "CANTEX-SWAP keepalive";

interface CronJobSchedule {
  timezone: string;
  minutes: number[];
  hours: number[];
  mdays: number[];
  months: number[];
  wdays: number[];
}

interface CronJob {
  jobId: number;
  url: string;
  title: string;
  enabled: boolean;
  schedule: CronJobSchedule;
}

interface ListJobsResponse {
  jobs: CronJob[];
}

interface CreateJobResponse {
  jobId: number;
}

const EVERY_MINUTE: CronJobSchedule = {
  timezone: "UTC",
  minutes: [-1],
  hours: [-1],
  mdays: [-1],
  months: [-1],
  wdays: [-1],
};

function getConfig(): { apiKey: string; pingUrl: string } | null {
  const apiKey = process.env["CRONJOB_API_KEY"];
  if (!apiKey) return null;

  // Prefer an explicit override (set this to the published production URL so
  // the dev server never accidentally overwrites the cron-job with a dev URL).
  const explicitUrl = process.env["KEEPALIVE_URL"];
  if (explicitUrl) return { apiKey, pingUrl: explicitUrl };

  // Fallback: derive from REPLIT_DOMAINS (comma-separated list of domains).
  const domains = (process.env["REPLIT_DOMAINS"] ?? "").split(",").map((d) => d.trim()).filter(Boolean);
  if (domains.length === 0) return null;

  const pingUrl = `https://${domains[0]}/api/ping`;
  return { apiKey, pingUrl };
}

async function apiFetch<T>(
  apiKey: string,
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  const res = await fetch(`${CRONJOB_API}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${apiKey}`,
      "Content-Type": "application/json",
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`cron-job.org ${method} ${path} → ${res.status}: ${text}`);
  }

  return res.json() as Promise<T>;
}

export async function registerKeepalive(): Promise<void> {
  const config = getConfig();
  if (!config) {
    logger.warn("CRONJOB_API_KEY or REPLIT_DOMAINS not set — skipping keepalive registration");
    return;
  }

  const { apiKey, pingUrl } = config;

  try {
    // List existing jobs and look for one we already created.
    const { jobs } = await apiFetch<ListJobsResponse>(apiKey, "GET", "/jobs");
    const existing = jobs.find((j) => j.title === JOB_TITLE || j.url === pingUrl);

    if (existing) {
      // Update to make sure URL, schedule and enabled flag are current.
      await apiFetch(apiKey, "PATCH", `/jobs/${existing.jobId}`, {
        job: { url: pingUrl, title: JOB_TITLE, enabled: true, schedule: EVERY_MINUTE },
      });
      logger.info(
        { jobId: existing.jobId, pingUrl },
        "cron-job.org keepalive job updated (1-min interval)",
      );
    } else {
      // Create a brand-new job.
      const { jobId } = await apiFetch<CreateJobResponse>(apiKey, "PUT", "/jobs", {
        job: { url: pingUrl, title: JOB_TITLE, enabled: true, schedule: EVERY_MINUTE },
      });
      logger.info(
        { jobId, pingUrl },
        "cron-job.org keepalive job created (1-min interval)",
      );
    }
  } catch (err) {
    // Non-fatal: log and continue. A failed registration doesn't break the app.
    logger.error({ err }, "cron-job.org keepalive registration failed");
  }
}
