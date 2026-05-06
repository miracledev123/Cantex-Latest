import { useEffect, useState } from "react";
import { Layout } from "@/components/Layout";
import {
  useGetBotStatus,
  useListAccounts,
  useListSwaps,
  useListActivity,
  useGetSettings,
  getGetBotStatusQueryKey,
  getListAccountsQueryKey,
  getListSwapsQueryKey,
  getListActivityQueryKey,
  getGetSettingsQueryKey,
} from "@workspace/api-client-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatTimeAgo, formatCurrency } from "@/lib/format";
import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  Activity,
  ArrowRightLeft,
  Wallet,
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  CircleDot,
  CirclePause,
  Flame,
  Zap,
  Database,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { Account } from "@workspace/api-client-react";

const MAX_LOG_ROWS = 5;

const LEVEL_BORDER: Record<string, string> = {
  info:  "border-l-sky-500",
  warn:  "border-l-amber-400",
  error: "border-l-red-500",
};

const LEVEL_COLOR: Record<string, string> = {
  info:  "text-sky-400",
  warn:  "text-amber-400",
  error: "text-red-400",
};

export default function Overview() {
  const { data: status } = useGetBotStatus({
    query: { refetchInterval: 3000, queryKey: getGetBotStatusQueryKey() },
  });

  // ── Uptime counter: derived from startedAt in the DB, not the browser session.
  //    When you come back after being away, the uptime proves the bot stayed alive.
  const [nowSec, setNowSec] = useState(() => Math.floor(Date.now() / 1000));
  useEffect(() => {
    const id = setInterval(() => setNowSec(Math.floor(Date.now() / 1000)), 1000);
    return () => clearInterval(id);
  }, []);

  const startedAtMs = status?.startedAt ? new Date(status.startedAt).getTime() : null;
  const uptimeSec = startedAtMs ? Math.max(0, nowSec - Math.floor(startedAtMs / 1000)) : null;

  function fmtUptime(s: number): string {
    if (s < 60) return `${s}s`;
    if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`;
    return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
  }

  const lastHbMs = status?.lastWorkerHeartbeatAt ? new Date(status.lastWorkerHeartbeatAt).getTime() : null;
  const secsSinceHb = lastHbMs ? Math.max(0, nowSec - Math.floor(lastHbMs / 1000)) : null;

  const { data: accounts = [] } = useListAccounts({
    query: { refetchInterval: 3000, queryKey: getListAccountsQueryKey() },
  });

  const { data: settings } = useGetSettings({
    query: { queryKey: getGetSettingsQueryKey() },
  });

  const { data: swapsPage } = useListSwaps(
    { limit: MAX_LOG_ROWS },
    { query: { refetchInterval: 3000, queryKey: getListSwapsQueryKey({ limit: MAX_LOG_ROWS }) } },
  );
  const allSwaps = swapsPage?.items ?? [];

  const { data: activityPage } = useListActivity(
    { limit: MAX_LOG_ROWS },
    { query: { refetchInterval: 2000, queryKey: getListActivityQueryKey({ limit: MAX_LOG_ROWS }) } },
  );
  const allActivity = activityPage?.items ?? [];

  const isRunning = status?.running ?? false;
  const maxTradesPerDay = settings?.maxTradesPerDay ?? 0;
  const gasFee = status?.currentGasFeeCc ?? null;
  const gasFeeOk = status?.gasFeeOk ?? false;
  const gasUnknown = gasFee === null;

  const warmHits = status?.warmQuoteHits ?? 0;
  const warmMisses = status?.warmQuoteMisses ?? 0;
  const warmTotal = warmHits + warmMisses;
  const warmHitRate = warmTotal > 0 ? Math.round((warmHits / warmTotal) * 100) : null;

  const swapsToday = accounts.reduce((s, a) => s + (a.swapsToday ?? 0), 0);

  return (
    <TooltipProvider>
    <Layout>
      {/* KPI Cards — responsive grid; Total Accounts + Gas Drops share one slot at half-width each */}
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-3 sm:gap-4">

        {/* Half-width pair: Total Accounts + Gas Drops Today */}
        <div className="flex gap-2">
          <Card className="bg-card flex-1 min-w-0">
            <CardContent className="p-3">
              <div className="flex items-center justify-between pb-1.5">
                <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-wider leading-tight">
                  Accounts
                </p>
                <Wallet className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
              </div>
              <div className="text-lg font-bold leading-none">{status?.totalAccounts || 0}</div>
              <p className="text-[10px] text-muted-foreground mt-1.5">
                <span className="text-emerald-500 font-medium">{status?.activeAccounts || 0}</span> active
              </p>
            </CardContent>
          </Card>

          <Card className="bg-card flex-1 min-w-0">
            <CardContent className="p-3">
              <div className="flex items-center justify-between pb-1.5">
                <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-wider leading-tight">
                  Gas Drops
                </p>
                <Flame className="h-3.5 w-3.5 text-amber-400 shrink-0" />
              </div>
              <div className="text-lg font-bold tabular-nums leading-none">
                {(status?.gasDropsToday ?? 0).toLocaleString()}
              </div>
              <p className="text-[10px] text-muted-foreground mt-1.5">today · resets midnight</p>
            </CardContent>
          </Card>
        </div>

        {/* Total Swaps — today as hero, all-time below */}
        <Card className="bg-card">
          <CardContent className="p-4 sm:p-6">
            <div className="flex items-center justify-between space-y-0 pb-2">
              <p className="text-[11px] sm:text-sm font-medium text-muted-foreground uppercase tracking-wider">
                Swaps Today
              </p>
              <ArrowRightLeft className="h-4 w-4 text-muted-foreground" />
            </div>
            <div className="text-xl sm:text-2xl font-bold">
              {swapsToday.toLocaleString()}
            </div>
            <p
              className="text-xs text-muted-foreground mt-1"
              title="Deferred = swaps the bot held back at the last moment (gas spike, gas-reserve, or slippage). Never submitted, so they can't be banned."
            >
              <span className="text-muted-foreground">
                {(status?.totalSwaps ?? 0).toLocaleString()}
              </span>{" "}
              all-time ·{" "}
              <span className="text-amber-400 font-medium">
                {(status?.swapsDeferredToday ?? 0).toLocaleString()}
              </span>{" "}
              deferred today
            </p>
          </CardContent>
        </Card>

        <Card className="bg-card relative overflow-hidden group">
          <div className="absolute inset-0 bg-gradient-to-br from-primary/10 to-transparent pointer-events-none" />
          <CardContent className="p-4 sm:p-6 h-full flex flex-col justify-center">
            <div className="flex items-center justify-between space-y-0 pb-2">
              <p className="text-[11px] sm:text-sm font-medium text-muted-foreground uppercase tracking-wider">
                Uptime
              </p>
              {isRunning ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-500" />
              ) : (
                <AlertTriangle className="h-4 w-4 text-amber-500" />
              )}
            </div>
            <div className="text-xl sm:text-2xl font-bold">{formatTimeAgo(status?.startedAt)}</div>
            <p className="text-xs text-muted-foreground mt-1">Since bot was last started</p>
          </CardContent>
        </Card>


        <Card className="bg-card">
          <CardContent className="p-4 sm:p-6">
            <div className="flex items-center justify-between space-y-0 pb-2">
              <p className="text-[11px] sm:text-sm font-medium text-muted-foreground uppercase tracking-wider">
                Canton Gas
              </p>
              <Flame
                className={`h-4 w-4 ${
                  gasUnknown
                    ? "text-muted-foreground"
                    : gasFeeOk
                      ? "text-emerald-500"
                      : "text-red-400"
                }`}
              />
            </div>
            <div
              className={`text-xl sm:text-2xl font-mono font-bold ${
                gasUnknown
                  ? "text-muted-foreground"
                  : gasFeeOk
                    ? "text-emerald-500"
                    : "text-red-400"
              }`}
            >
              {gasUnknown ? "—" : `${gasFee.toFixed(4)}`}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {gasUnknown
                ? "Polling network..."
                : gasFeeOk
                  ? "Within ceiling"
                  : `Above ${status?.maxGasFeeCc ?? "—"} CC ceiling`}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Gas Drop Reaction banner — only appears after the first watcher-triggered event */}
      {status?.lastGasDropAt && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 rounded-lg bg-card border border-border/50 text-sm">
          <Zap className="w-4 h-4 text-amber-400 shrink-0" />
          <span className="text-muted-foreground text-xs uppercase tracking-wider font-medium">
            Last Gas Drop
          </span>
          <span className="font-medium text-xs">{formatTimeAgo(status.lastGasDropAt)}</span>
          {status.lastSwapReactionTimeMs != null && (
            <>
              <span className="text-border/80 text-xs select-none">·</span>
              <Tooltip>
                <TooltipTrigger asChild>
                  <span className="text-muted-foreground text-xs cursor-default">Last</span>
                </TooltipTrigger>
                <TooltipContent side="bottom" className="text-xs">
                  Time from gas-drop detection to swap submission (most recent)
                </TooltipContent>
              </Tooltip>
              <span
                className={`font-mono font-bold text-sm tabular-nums ${
                  status.lastSwapReactionTimeMs < 1000
                    ? "text-emerald-400"
                    : status.lastSwapReactionTimeMs < 3000
                      ? "text-amber-400"
                      : "text-red-400"
                }`}
              >
                {status.lastSwapReactionTimeMs < 1000
                  ? `${status.lastSwapReactionTimeMs}ms`
                  : `${(status.lastSwapReactionTimeMs / 1000).toFixed(2)}s`}
              </span>
            </>
          )}
          {status.bestReactionTimeMs != null && (
            <>
              <span className="text-border/80 text-xs select-none">·</span>
              <span className="text-muted-foreground text-xs">Best</span>
              <Tooltip>
                <TooltipTrigger asChild>
                  <span
                    className={`font-mono font-bold text-sm tabular-nums cursor-default ${
                      status.bestReactionTimeMs < 1000
                        ? "text-emerald-400"
                        : status.bestReactionTimeMs < 3000
                          ? "text-amber-400"
                          : "text-red-400"
                    }`}
                  >
                    {status.bestReactionTimeMs < 1000
                      ? `${status.bestReactionTimeMs}ms`
                      : `${(status.bestReactionTimeMs / 1000).toFixed(2)}s`}
                  </span>
                </TooltipTrigger>
                <TooltipContent side="bottom" className="text-xs">
                  Fastest ever gas-drop → submission
                </TooltipContent>
              </Tooltip>
            </>
          )}
          {status.avgReactionTimeMs != null && (
            <>
              <span className="text-border/80 text-xs select-none">·</span>
              <span className="text-muted-foreground text-xs">Avg</span>
              <Tooltip>
                <TooltipTrigger asChild>
                  <span className="font-mono text-sm tabular-nums text-foreground/70 cursor-default">
                    {status.avgReactionTimeMs < 1000
                      ? `${status.avgReactionTimeMs}ms`
                      : `${(status.avgReactionTimeMs / 1000).toFixed(2)}s`}
                  </span>
                </TooltipTrigger>
                <TooltipContent side="bottom" className="text-xs">
                  Average across all gas-drop swaps
                </TooltipContent>
              </Tooltip>
            </>
          )}
          {status.lastGasDropReactionMs != null && status.lastGasDropReactionMs < 1000 && (
            <Badge
              variant="outline"
              className="text-[10px] px-1.5 h-4 border-emerald-700/60 text-emerald-400 bg-emerald-500/10"
            >
              Sub-1s
            </Badge>
          )}
        </div>
      )}

      {/* Warm-quote cache hit rate — visible once any swap has fired */}
      {warmTotal > 0 && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 rounded-lg bg-card border border-border/50 text-sm">
          <Database className="w-4 h-4 text-sky-400 shrink-0" />
          <span className="text-muted-foreground text-xs uppercase tracking-wider font-medium">
            Quote Cache
          </span>
          <span
            className={`font-mono font-bold text-sm tabular-nums ${
              warmHitRate! >= 80
                ? "text-emerald-400"
                : warmHitRate! >= 50
                  ? "text-amber-400"
                  : "text-red-400"
            }`}
          >
            {warmHitRate}%
          </span>
          <span className="text-muted-foreground text-xs">hit rate</span>
          <span className="text-border/80 text-xs select-none">·</span>
          <span className="text-muted-foreground text-xs">
            {warmHits} hits · {warmMisses} misses
          </span>
          {warmHitRate! >= 80 && (
            <Badge
              variant="outline"
              className="text-[10px] px-1.5 h-4 border-emerald-700/60 text-emerald-400 bg-emerald-500/10"
            >
              Pre-cached
            </Badge>
          )}
        </div>
      )}

      {/* Main grid: account fleet (left, fits content) + recent swaps/activity (right) */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 sm:gap-6">
        {/* Account fleet — auto-fits content, no fixed scroll height */}
        <div className="xl:col-span-2 flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base sm:text-lg font-semibold tracking-tight flex items-center gap-2">
              <Wallet className="w-4 h-4 sm:w-5 sm:h-5 text-primary" />
              Account Fleet
              <span className="text-xs font-normal text-muted-foreground">
                ({accounts.length})
              </span>
            </h2>
            <Link href="/accounts">
              <Button variant="ghost" size="sm" className="text-xs sm:text-sm">
                Manage <ArrowRight className="w-3.5 h-3.5 ml-1" />
              </Button>
            </Link>
          </div>

          <Card className="overflow-hidden">
            <CardContent className="p-3">
              {accounts.length === 0 ? (
                <div className="py-9 text-center border-dashed">
                  <p className="text-muted-foreground text-sm">No accounts configured yet.</p>
                  <Link href="/accounts">
                    <Button variant="link" className="mt-2 text-primary">
                      Go to Accounts to add one
                    </Button>
                  </Link>
                </div>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {accounts.map((account) => (
                    <AccountChip
                      key={account.id}
                      account={account}
                      maxTradesPerDay={maxTradesPerDay}
                    />
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Recent swaps + activity — top 5 only, no pagination */}
        <div className="flex flex-col gap-4 sm:gap-6">
          <Card className="flex flex-col">
            <CardHeader className="p-3 sm:p-4 pb-2 flex flex-row items-center justify-between">
              <CardTitle className="text-xs sm:text-sm font-semibold flex items-center gap-2 uppercase tracking-wider text-muted-foreground">
                <ArrowRightLeft className="w-4 h-4" />
                Recent Swaps
              </CardTitle>
              <Link
                href="/swaps"
                className="text-[10px] text-muted-foreground hover:text-foreground transition-colors"
                data-testid="link-view-all-swaps"
              >
                View all{swapsPage ? ` (${swapsPage.total.toLocaleString()})` : ""} →
              </Link>
            </CardHeader>
            <CardContent className="p-0">
              <div className="divide-y divide-border/50">
                {allSwaps.map((swap) => {
                  const route = swap.leg.replace("_TO_", " → ");
                  const buyToken = swap.leg.split("_TO_")[1] ?? "";
                  const isSuccess = swap.status === "success";
                  const isPending = swap.status === "pending";
                  const tooltip = isSuccess
                    ? `${route} · received ${swap.receivedAmount ?? "?"} ${buyToken} · gas ${swap.gasFeeCc ?? "?"} CC`
                    : isPending
                      ? `${route} in flight, waiting for the buy token to land on-chain`
                      : `${route} failed: ${swap.error ?? "no error message"}`;
                  return (
                    <div
                      key={swap.id}
                      className={`p-3 text-sm flex items-start justify-between gap-2 transition-colors border-l-2 ${
                        isSuccess
                          ? "border-l-emerald-500 hover:bg-emerald-500/5"
                          : isPending
                            ? "border-l-amber-400 hover:bg-amber-400/5"
                            : "border-l-red-500 hover:bg-red-500/5"
                      }`}
                      title={tooltip}
                    >
                      <div className="flex flex-col gap-0.5 min-w-0 flex-1">
                        <span className="font-medium truncate">{swap.accountName}</span>
                        <span className="text-[10px] text-muted-foreground font-mono">
                          {route} · {formatTimeAgo(swap.createdAt)}
                        </span>
                        {!isSuccess && !isPending && swap.error && (
                          <span className="text-[10px] text-red-400/90 line-clamp-2 break-words mt-0.5">
                            {swap.error}
                          </span>
                        )}
                      </div>
                      <div className="flex flex-col items-end gap-0.5 shrink-0">
                        {isSuccess ? (
                          <>
                            <span className="font-mono text-xs text-emerald-400">
                              +{formatCurrency(swap.receivedAmount, 4)} {buyToken}
                            </span>
                            {swap.gasFeeCc != null && (
                              <span className="text-[10px] text-muted-foreground font-mono">
                                gas {formatCurrency(swap.gasFeeCc, 4)} CC
                              </span>
                            )}
                          </>
                        ) : isPending ? (
                          <Badge
                            variant="outline"
                            className="text-[10px] px-1 py-0 h-4 border-amber-500/40 text-amber-400 bg-amber-500/10"
                          >
                            PENDING
                          </Badge>
                        ) : (
                          <Badge variant="destructive" className="text-[10px] px-1 py-0 h-4">
                            FAILED
                          </Badge>
                        )}
                      </div>
                    </div>
                  );
                })}
                {allSwaps.length === 0 && (
                  <div className="p-8 text-center text-sm text-muted-foreground">
                    No swaps yet.
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          <Card className="flex flex-col">
            <CardHeader className="p-3 sm:p-4 pb-2 flex flex-row items-center justify-between">
              <CardTitle className="text-xs sm:text-sm font-semibold flex items-center gap-2 uppercase tracking-wider text-muted-foreground">
                <Activity className="w-4 h-4" />
                Activity Log
                {status?.workerOnline && uptimeSec !== null && (
                  <span className="flex items-center gap-1.5 font-mono text-[10px] normal-case tracking-normal font-normal bg-secondary/60 border border-border/50 rounded px-1.5 py-0.5 leading-none">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse shrink-0" />
                    <span className="text-emerald-400">{fmtUptime(uptimeSec)}</span>
                    <span className="text-muted-foreground/60">·</span>
                    <span className={secsSinceHb !== null && secsSinceHb <= 8 ? "text-foreground/80" : "text-amber-400"}>
                      hb {secsSinceHb ?? "–"}s ago
                    </span>
                  </span>
                )}
              </CardTitle>
              <Link
                href="/activity"
                className="text-[10px] text-muted-foreground hover:text-foreground transition-colors"
                data-testid="link-view-all-activity"
              >
                View all{activityPage ? ` (${activityPage.total.toLocaleString()})` : ""} →
              </Link>
            </CardHeader>
            <CardContent className="p-0">
              <div className="divide-y divide-border/50">
                {allActivity.map((log) => (
                  <div
                    key={log.id}
                    className={`p-3 text-sm flex flex-col gap-1 border-l-2 transition-colors hover:bg-secondary/20 ${
                      LEVEL_BORDER[log.level] ?? "border-l-border"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span
                        className={`text-[10px] uppercase font-bold tracking-wider ${
                          LEVEL_COLOR[log.level] ?? "text-muted-foreground"
                        }`}
                      >
                        {log.level}
                      </span>
                      <span className="text-[10px] text-muted-foreground font-mono">
                        {formatTimeAgo(log.createdAt)}
                      </span>
                    </div>
                    <p className="text-xs line-clamp-2 break-words">{log.message}</p>
                  </div>
                ))}
                {allActivity.length === 0 && (
                  <div className="p-8 text-center text-sm text-muted-foreground">
                    No activity yet.
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </Layout>
    </TooltipProvider>
  );
}

function AccountChip({
  account,
  maxTradesPerDay,
}: {
  account: Account;
  maxTradesPerDay: number;
}) {
  const denominator = maxTradesPerDay > 0 ? maxTradesPerDay : "∞";
  const isComplete =
    typeof denominator === "number" && account.swapsToday >= maxTradesPerDay && maxTradesPerDay > 0;
  const isLowGas = account.statusMessage?.startsWith("Low gas budget:");
  const hasWarning = isLowGas || account.status === "error";

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <div
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border transition-colors cursor-default ${
            hasWarning
              ? "border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20"
              : "border-border/40 bg-secondary/20 hover:bg-secondary/40"
          }`}
        >
          {account.paused ? (
            <CirclePause className="w-3 h-3 text-muted-foreground shrink-0" />
          ) : hasWarning ? (
            <AlertTriangle className="w-3 h-3 text-amber-400 shrink-0" />
          ) : (
            <CircleDot
              className={`w-3 h-3 shrink-0 ${
                account.status === "ok"
                  ? "text-emerald-500"
                  : account.status === "error"
                    ? "text-red-400"
                    : "text-muted-foreground"
              }`}
            />
          )}
          <span className="text-xs font-medium leading-none">{account.name}</span>
          <span
            className={`font-mono text-[10px] tabular-nums leading-none ${
              isComplete ? "text-emerald-500" : "text-muted-foreground"
            }`}
          >
            {account.swapsToday}/{denominator}
          </span>
        </div>
      </TooltipTrigger>
      {account.statusMessage && (
        <TooltipContent side="bottom" className="max-w-xs text-xs">
          {account.statusMessage}
        </TooltipContent>
      )}
    </Tooltip>
  );
}
