import { useEffect, useState } from "react";
import { Layout } from "@/components/Layout";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  useListSwaps,
  getListSwapsQueryKey,
  useListAccounts,
  getListAccountsQueryKey,
  useReconcileSwap,
} from "@workspace/api-client-react";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, ChevronLeft, ChevronRight, CheckCircle2, XCircle, Clock, Zap, RefreshCw } from "lucide-react";
import { formatTimeAgo } from "@/lib/format";
import { Badge } from "@/components/ui/badge";

const PAGE_SIZE_OPTIONS = [25, 50, 100, 200];

const RECONCILE_MIN_AGE_SEC = 240;

const TOKEN_STYLE: Record<string, string> = {
  USDCx: "bg-blue-500/15 text-blue-300 border-blue-500/30",
  CBTC:  "bg-orange-500/15 text-orange-300 border-orange-500/30",
  CC:    "bg-purple-500/15 text-purple-300 border-purple-500/30",
};

function TokenBadge({ token }: { token: string }) {
  return (
    <span
      className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold border font-mono ${
        TOKEN_STYLE[token] ?? "bg-secondary/50 text-muted-foreground border-border"
      }`}
    >
      {token}
    </span>
  );
}

function RouteDisplay({ leg }: { leg: string }) {
  const [from, to] = leg.split("_TO_");
  if (!from || !to) return <span className="font-mono text-xs">{leg}</span>;
  return (
    <span className="inline-flex items-center gap-1 flex-wrap">
      <TokenBadge token={from} />
      <ArrowRightLeft className="w-2.5 h-2.5 text-muted-foreground shrink-0" />
      <TokenBadge token={to} />
    </span>
  );
}

type StatusFilter = "all" | "success" | "failed" | "pending";

const STATUS_TABS: { key: StatusFilter; label: string; icon: React.ReactNode }[] = [
  { key: "all",     label: "All",     icon: null },
  { key: "success", label: "Success", icon: <CheckCircle2 className="w-3 h-3" /> },
  { key: "failed",  label: "Failed",  icon: <XCircle className="w-3 h-3" /> },
  { key: "pending", label: "Pending", icon: <Clock className="w-3 h-3" /> },
];

function ReconcileButton({ swapId, swapCreatedAt, onSettled }: {
  swapId: string;
  swapCreatedAt: string;
  onSettled: (outcome: "success" | "not_landed", message: string) => void;
}) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const ageSec = (now - new Date(swapCreatedAt).getTime()) / 1000;
  const eligible = ageSec >= RECONCILE_MIN_AGE_SEC;

  const { mutate, isPending } = useReconcileSwap({
    mutation: {
      onSuccess: (data) => {
        onSettled(data.outcome as "success" | "not_landed", data.message);
      },
      onError: (err: unknown) => {
        const msg = (err as { message?: string })?.message ?? "Reconcile failed";
        onSettled("not_landed", msg);
      },
    },
  });

  if (!eligible) {
    const waitSec = Math.ceil(RECONCILE_MIN_AGE_SEC - ageSec);
    return (
      <span className="text-[9px] text-muted-foreground/50 font-mono">
        reconcile in {waitSec}s
      </span>
    );
  }

  return (
    <Button
      size="sm"
      variant="outline"
      disabled={isPending}
      onClick={() => mutate({ id: swapId })}
      className="h-6 px-2 text-[10px] text-amber-400 border-amber-600/40 hover:bg-amber-500/10 hover:text-amber-300"
      title="Check account balances and mark this swap as success if the trade settled on-chain"
    >
      {isPending ? (
        <RefreshCw className="w-3 h-3 animate-spin" />
      ) : (
        <>
          <RefreshCw className="w-3 h-3 mr-1" />
          Reconcile
        </>
      )}
    </Button>
  );
}

export default function SwapsHistory() {
  const [limit, setLimit] = useState<number>(50);
  const [offset, setOffset] = useState<number>(0);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [accountId, setAccountId] = useState<string | undefined>(undefined);
  const [reconcileMessages, setReconcileMessages] = useState<Record<string, { outcome: string; msg: string }>>({});

  const queryClient = useQueryClient();

  const { data: accounts = [] } = useListAccounts({
    query: { queryKey: getListAccountsQueryKey(), refetchInterval: 10_000 },
  });

  const params = { limit, offset, ...(accountId ? { accountId } : {}) };
  const { data: page, isLoading } = useListSwaps(params, {
    query: {
      refetchInterval: 5000,
      queryKey: getListSwapsQueryKey(params),
      placeholderData: (prev) => prev,
    },
  });

  const handleReconcileSettled = (swapId: string, outcome: "success" | "not_landed", message: string) => {
    setReconcileMessages((prev) => ({ ...prev, [swapId]: { outcome, msg: message } }));
    if (outcome === "success") {
      queryClient.invalidateQueries({ queryKey: getListSwapsQueryKey(params) });
    }
  };

  const allItems = page?.items ?? [];
  const items = statusFilter === "all"
    ? allItems
    : allItems.filter((s) => s.status === statusFilter);

  const total = page?.total ?? 0;
  const pageNum = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));
  const showingFrom = total === 0 ? 0 : offset + 1;
  const showingTo = Math.min(offset + allItems.length, total);

  const successCount = allItems.filter((s) => s.status === "success").length;
  const failedCount  = allItems.filter((s) => s.status === "failed").length;
  const pendingCount = allItems.filter((s) => s.status === "pending").length;
  const totalGas = allItems
    .reduce((sum, s) => sum + (s.gasFeeCc != null ? Number(s.gasFeeCc) : 0), 0);

  return (
    <Layout>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-2 flex-wrap pb-3">
          <CardTitle className="flex items-center gap-2">
            <ArrowRightLeft className="w-5 h-5" />
            Swap History
          </CardTitle>
          <div className="flex items-center gap-3 flex-wrap justify-end">
            <Select
              value={accountId ?? "all"}
              onValueChange={(v) => {
                setAccountId(v === "all" ? undefined : v);
                setOffset(0);
                setStatusFilter("all");
              }}
            >
              <SelectTrigger className="h-8 w-36" data-testid="select-swaps-account">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All accounts</SelectItem>
                {accounts.map((a) => (
                  <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <span>Page size</span>
              <Select
                value={String(limit)}
                onValueChange={(v) => {
                  setLimit(Number(v));
                  setOffset(0);
                }}
              >
                <SelectTrigger className="h-8 w-20" data-testid="select-swaps-page-size">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {PAGE_SIZE_OPTIONS.map((n) => (
                    <SelectItem key={n} value={String(n)}>{n}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardHeader>

        {/* Summary stats */}
        {allItems.length > 0 && (
          <div className="px-4 pb-3 flex flex-wrap gap-3">
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-500/10 border border-emerald-500/20 text-xs">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-emerald-400 font-semibold">{successCount}</span>
              <span className="text-muted-foreground">success</span>
            </div>
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-red-500/10 border border-red-500/20 text-xs">
              <XCircle className="w-3.5 h-3.5 text-red-400" />
              <span className="text-red-400 font-semibold">{failedCount}</span>
              <span className="text-muted-foreground">failed</span>
            </div>
            {pendingCount > 0 && (
              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-amber-500/10 border border-amber-500/20 text-xs">
                <Clock className="w-3.5 h-3.5 text-amber-400" />
                <span className="text-amber-400 font-semibold">{pendingCount}</span>
                <span className="text-muted-foreground">pending</span>
              </div>
            )}
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-secondary/40 border border-border/40 text-xs ml-auto">
              <span className="text-muted-foreground">Gas this page:</span>
              <span className="font-mono font-semibold">{totalGas.toFixed(4)} CC</span>
            </div>
          </div>
        )}

        {/* Status filter tabs */}
        <div className="px-4 pb-2 flex gap-1">
          {STATUS_TABS.map((tab) => {
            const count = tab.key === "all" ? allItems.length
              : tab.key === "success" ? successCount
              : tab.key === "failed" ? failedCount
              : pendingCount;
            const active = statusFilter === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => setStatusFilter(tab.key)}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-medium transition-colors border ${
                  active
                    ? "bg-primary/10 border-primary/30 text-primary"
                    : "border-transparent text-muted-foreground hover:text-foreground hover:bg-secondary/50"
                }`}
              >
                {tab.icon}
                {tab.label}
                {tab.key !== "all" && count > 0 && (
                  <span className={`text-[10px] font-bold ${active ? "text-primary" : "text-muted-foreground"}`}>
                    {count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <CardContent className="p-0">
          {isLoading && !page ? (
            <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
          ) : items.length === 0 ? (
            <div className="p-8 text-center text-sm text-muted-foreground">
              {statusFilter === "all" ? "No swaps recorded yet." : `No ${statusFilter} swaps on this page.`}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/30 text-xs uppercase tracking-wider text-muted-foreground">
                  <tr>
                    <th className="text-left px-4 py-2 font-medium">When</th>
                    <th className="text-left px-4 py-2 font-medium">Account</th>
                    <th className="text-left px-4 py-2 font-medium">Route</th>
                    <th className="text-left px-4 py-2 font-medium">Status</th>
                    <th className="text-right px-4 py-2 font-medium">Sold</th>
                    <th className="text-right px-4 py-2 font-medium">Received</th>
                    <th className="text-right px-4 py-2 font-medium">Gas (CC)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/50">
                  {items.map((swap) => {
                    const isSuccess = swap.status === "success";
                    const isPending = swap.status === "pending";
                    const reconcileInfo = reconcileMessages[swap.id];
                    return (
                      <tr
                        key={swap.id}
                        data-testid={`row-swap-${swap.id}`}
                        className={`border-l-2 transition-colors ${
                          isSuccess
                            ? "border-l-emerald-500 hover:bg-emerald-500/5"
                            : isPending
                              ? "border-l-amber-400 hover:bg-amber-500/5"
                              : "border-l-red-500 hover:bg-red-500/5"
                        }`}
                      >
                        <td
                          className="px-4 py-2.5 text-muted-foreground whitespace-nowrap text-xs"
                          title={new Date(swap.createdAt).toLocaleString()}
                        >
                          {formatTimeAgo(swap.createdAt)}
                        </td>
                        <td className="px-4 py-2.5 font-medium text-xs">{swap.accountName}</td>
                        <td className="px-4 py-2.5">
                          <RouteDisplay leg={swap.leg} />
                        </td>
                        <td className="px-4 py-2.5">
                          <div className="flex flex-col gap-1 items-start">
                            {isSuccess ? (
                              <Badge variant="outline" className="text-[10px] text-emerald-400 border-emerald-700 bg-emerald-500/10">
                                success
                              </Badge>
                            ) : isPending ? (
                              <Badge variant="outline" className="text-[10px] text-amber-400 border-amber-600/40 bg-amber-500/10">
                                pending
                              </Badge>
                            ) : (
                              <Badge variant="destructive" className="text-[10px]" title={swap.error ?? ""}>
                                failed
                              </Badge>
                            )}
                            {swap.reactionTimeMs != null && (
                              <span
                                className="inline-flex items-center gap-0.5 text-[9px] font-mono text-yellow-400/80"
                                title="Time from gas-drop detection to swap submission"
                              >
                                <Zap className="w-2 h-2" />
                                {swap.reactionTimeMs < 1000
                                  ? `${swap.reactionTimeMs}ms`
                                  : `${(swap.reactionTimeMs / 1000).toFixed(2)}s`}
                              </span>
                            )}
                            {isPending && (
                              <ReconcileButton
                                swapId={swap.id}
                                swapCreatedAt={swap.createdAt}
                                onSettled={(outcome, msg) =>
                                  handleReconcileSettled(swap.id, outcome, msg)
                                }
                              />
                            )}
                            {reconcileInfo && (
                              <span
                                className={`text-[9px] font-mono max-w-[180px] leading-tight ${
                                  reconcileInfo.outcome === "success"
                                    ? "text-emerald-400"
                                    : "text-amber-400/70"
                                }`}
                                title={reconcileInfo.msg}
                              >
                                {reconcileInfo.outcome === "success"
                                  ? "✓ Marked success"
                                  : "Not settled yet"}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-xs text-muted-foreground">
                          {swap.sellAmount ?? "—"}
                        </td>
                        <td className={`px-4 py-2.5 text-right font-mono text-xs ${isSuccess ? "text-emerald-400 font-semibold" : "text-muted-foreground"}`}>
                          {swap.receivedAmount ?? "—"}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-xs text-muted-foreground">
                          {swap.gasFeeCc ?? "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex items-center justify-between px-4 py-3 border-t border-border/50 text-xs text-muted-foreground">
            <div data-testid="text-swaps-page-info">
              Showing <span className="text-foreground">{showingFrom}</span>–
              <span className="text-foreground">{showingTo}</span> of{" "}
              <span className="text-foreground">{total.toLocaleString()}</span>
              {" · "}Page {pageNum} of {totalPages}
              {statusFilter !== "all" && (
                <span className="ml-1 text-primary">(filtered)</span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
                data-testid="button-swaps-prev"
              >
                <ChevronLeft className="w-4 h-4 mr-1" />
                Prev
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={offset + limit >= total}
                onClick={() => setOffset(offset + limit)}
                data-testid="button-swaps-next"
              >
                Next
                <ChevronRight className="w-4 h-4 ml-1" />
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </Layout>
  );
}
