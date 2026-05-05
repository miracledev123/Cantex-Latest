import { useState } from "react";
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
  useListActivity,
  getListActivityQueryKey,
  useListAccounts,
  getListAccountsQueryKey,
} from "@workspace/api-client-react";
import { Activity, ChevronLeft, ChevronRight, Info, AlertTriangle, XCircle } from "lucide-react";
import { formatTimeAgo } from "@/lib/format";

const PAGE_SIZE_OPTIONS = [25, 50, 100, 200];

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

const LEVEL_BG: Record<string, string> = {
  warn:  "hover:bg-amber-500/5",
  error: "hover:bg-red-500/5",
  info:  "hover:bg-sky-500/5",
};

type LevelFilter = "all" | "info" | "warn" | "error";

const LEVEL_TABS: { key: LevelFilter; label: string; icon: React.ReactNode }[] = [
  { key: "all",   label: "All",     icon: null },
  { key: "info",  label: "Info",    icon: <Info className="w-3 h-3" /> },
  { key: "warn",  label: "Warn",    icon: <AlertTriangle className="w-3 h-3" /> },
  { key: "error", label: "Error",   icon: <XCircle className="w-3 h-3" /> },
];

export default function ActivityHistory() {
  const [limit, setLimit] = useState<number>(50);
  const [offset, setOffset] = useState<number>(0);
  const [levelFilter, setLevelFilter] = useState<LevelFilter>("all");
  const [accountId, setAccountId] = useState<string | undefined>(undefined);

  const { data: accounts = [] } = useListAccounts({
    query: { queryKey: getListAccountsQueryKey(), staleTime: 30_000 },
  });

  const params = { limit, offset, ...(accountId ? { accountId } : {}) };
  const { data: page, isLoading } = useListActivity(params, {
    query: {
      refetchInterval: 5000,
      queryKey: getListActivityQueryKey(params),
      placeholderData: (prev) => prev,
    },
  });

  const allItems = page?.items ?? [];
  const items = levelFilter === "all"
    ? allItems
    : allItems.filter((l) => l.level === levelFilter);

  const total = page?.total ?? 0;
  const pageNum = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));
  const showingFrom = total === 0 ? 0 : offset + 1;
  const showingTo = Math.min(offset + allItems.length, total);

  const infoCount  = allItems.filter((l) => l.level === "info").length;
  const warnCount  = allItems.filter((l) => l.level === "warn").length;
  const errorCount = allItems.filter((l) => l.level === "error").length;

  const countFor = (k: LevelFilter) =>
    k === "info" ? infoCount : k === "warn" ? warnCount : k === "error" ? errorCount : allItems.length;

  return (
    <Layout>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-2 flex-wrap pb-3">
          <CardTitle className="flex items-center gap-2">
            <Activity className="w-5 h-5" />
            Activity Log
          </CardTitle>
          <div className="flex items-center gap-3 flex-wrap justify-end">
            {accounts.length > 1 && (
              <Select
                value={accountId ?? "all"}
                onValueChange={(v) => {
                  setAccountId(v === "all" ? undefined : v);
                  setOffset(0);
                }}
              >
                <SelectTrigger className="h-8 w-36" data-testid="select-activity-account">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All accounts</SelectItem>
                  {accounts.map((a) => (
                    <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <span>Page size</span>
              <Select
                value={String(limit)}
                onValueChange={(v) => {
                  setLimit(Number(v));
                  setOffset(0);
                }}
              >
                <SelectTrigger className="h-8 w-20" data-testid="select-activity-page-size">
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

        {/* Level filter tabs */}
        <div className="px-4 pb-3 flex gap-1 flex-wrap">
          {LEVEL_TABS.map((tab) => {
            const count = countFor(tab.key);
            const active = levelFilter === tab.key;
            const activeColor =
              tab.key === "info"  ? "bg-sky-500/10 border-sky-500/30 text-sky-400" :
              tab.key === "warn"  ? "bg-amber-500/10 border-amber-500/30 text-amber-400" :
              tab.key === "error" ? "bg-red-500/10 border-red-500/30 text-red-400" :
              "bg-primary/10 border-primary/30 text-primary";
            return (
              <button
                key={tab.key}
                onClick={() => setLevelFilter(tab.key)}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-medium transition-colors border ${
                  active
                    ? activeColor
                    : "border-transparent text-muted-foreground hover:text-foreground hover:bg-secondary/50"
                }`}
              >
                {tab.icon}
                {tab.label}
                {tab.key !== "all" && count > 0 && (
                  <span className={`text-[10px] font-bold ${active ? "" : "text-muted-foreground"}`}>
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
              {levelFilter === "all" ? "No activity yet." : `No ${levelFilter} entries on this page.`}
            </div>
          ) : (
            <div className="divide-y divide-border/50">
              {items.map((log) => (
                <div
                  key={log.id}
                  className={`px-4 py-2.5 text-sm flex items-start gap-3 border-l-2 transition-colors ${
                    LEVEL_BORDER[log.level] ?? "border-l-border"
                  } ${LEVEL_BG[log.level] ?? "hover:bg-secondary/20"}`}
                  data-testid={`row-activity-${log.id}`}
                >
                  <span
                    className={`text-[10px] uppercase tracking-wider font-semibold w-12 shrink-0 mt-0.5 ${
                      LEVEL_COLOR[log.level] ?? "text-muted-foreground"
                    }`}
                  >
                    {log.level}
                  </span>
                  <span
                    className="text-[10px] text-muted-foreground w-20 shrink-0 mt-0.5 font-mono"
                    title={new Date(log.createdAt).toLocaleString()}
                  >
                    {formatTimeAgo(log.createdAt)}
                  </span>
                  {log.accountName ? (
                    <span className="text-[10px] text-muted-foreground w-24 shrink-0 mt-0.5 truncate font-medium">
                      {log.accountName}
                    </span>
                  ) : (
                    <span className="w-24 shrink-0" />
                  )}
                  <span className="flex-1 break-words text-xs">{log.message}</span>
                </div>
              ))}
            </div>
          )}

          <div className="flex items-center justify-between px-4 py-3 border-t border-border/50 text-xs text-muted-foreground">
            <div data-testid="text-activity-page-info">
              Showing <span className="text-foreground">{showingFrom}</span>–
              <span className="text-foreground">{showingTo}</span> of{" "}
              <span className="text-foreground">{total.toLocaleString()}</span>
              {" · "}Page {pageNum} of {totalPages}
              {levelFilter !== "all" && (
                <span className="ml-1 text-primary">(filtered)</span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
                data-testid="button-activity-prev"
              >
                <ChevronLeft className="w-4 h-4 mr-1" />
                Prev
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={offset + limit >= total}
                onClick={() => setOffset(offset + limit)}
                data-testid="button-activity-next"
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
