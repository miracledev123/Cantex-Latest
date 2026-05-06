import { useState, useMemo } from "react";
import { Layout } from "@/components/Layout";
import {
  useListAccounts,
  getListAccountsQueryKey,
  useGetSettings,
  getGetSettingsQueryKey,
  useSyncBalances,
} from "@workspace/api-client-react";
import { AccountCard } from "@/components/AccountCard";
import { AddAccountDialog } from "@/components/AddAccountDialog";
import { Button } from "@/components/ui/button";
import { Plus, Wallet, Search, X, RefreshCw } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useQueryClient } from "@tanstack/react-query";

export default function Accounts() {
  const queryClient = useQueryClient();
  const { data: accounts = [], isLoading } = useListAccounts({
    query: {
      refetchInterval: 3000,
      queryKey: getListAccountsQueryKey(),
    },
  });

  const { data: settings } = useGetSettings({
    query: { queryKey: getGetSettingsQueryKey() },
  });
  const maxTradesPerDay = settings?.maxTradesPerDay ?? 0;

  const [search, setSearch] = useState("");
  const [syncDone, setSyncDone] = useState(false);

  const { mutate: doSync, isPending: isSyncing } = useSyncBalances({
    mutation: {
      onSuccess: () => {
        setSyncDone(true);
        setTimeout(() => {
          queryClient.invalidateQueries({ queryKey: getListAccountsQueryKey() });
          setSyncDone(false);
        }, 4000);
      },
    },
  });

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return accounts;
    return accounts.filter((a) => a.name.toLowerCase().includes(q));
  }, [accounts, search]);

  return (
    <Layout>
      <div className="flex flex-col gap-4 sm:gap-6">
        {/* Header — wraps on small screens */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 min-w-0">
            <Wallet className="w-5 h-5 text-primary shrink-0" />
            <h1 className="text-xl sm:text-2xl font-bold tracking-tight truncate">
              Connected Accounts
            </h1>
            <span className="text-sm text-muted-foreground font-mono">({accounts.length})</span>
          </div>

          <div className="flex items-center gap-2">
            {accounts.length > 0 && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => doSync()}
                disabled={isSyncing || syncDone}
              >
                <RefreshCw className={`w-4 h-4 mr-2 ${isSyncing ? "animate-spin" : ""}`} />
                {isSyncing ? "Syncing…" : syncDone ? "Synced ✓" : "Force Sync Balances"}
              </Button>
            )}
            <AddAccountDialog>
              <Button size="sm" className="sm:size-default">
                <Plus className="w-4 h-4 mr-2" />
                Add Account
              </Button>
            </AddAccountDialog>
          </div>
        </div>

        {/* Search */}
        {accounts.length > 0 && (
          <div className="relative max-w-md w-full">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground pointer-events-none" />
            <Input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search accounts by name..."
              className="pl-9 pr-9 h-9"
            />
            {search && (
              <button
                type="button"
                onClick={() => setSearch("")}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-secondary"
                aria-label="Clear search"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        )}

        {isLoading ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 2xl:grid-cols-7 gap-2.5">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <Card key={i} className="h-[160px] animate-pulse bg-muted/20" />
            ))}
          </div>
        ) : accounts.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 sm:py-24 text-center border-2 border-dashed border-border rounded-lg bg-card/50 px-4">
            <div className="w-16 h-16 rounded-full bg-secondary flex items-center justify-center mb-4">
              <Wallet className="w-8 h-8 text-muted-foreground" />
            </div>
            <h2 className="text-xl font-semibold mb-2">No accounts linked</h2>
            <p className="text-muted-foreground max-w-md mb-6 text-sm sm:text-base">
              Connect your first Cantex account to start automating 2-leg swaps. You'll need an
              operator key and trading key.
            </p>
            <AddAccountDialog>
              <Button size="lg">
                <Plus className="w-4 h-4 mr-2" />
                Add Your First Account
              </Button>
            </AddAccountDialog>
          </div>
        ) : filtered.length === 0 ? (
          <div className="py-12 text-center text-sm text-muted-foreground border border-dashed border-border rounded-lg">
            No accounts match "{search}".
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 2xl:grid-cols-7 gap-2.5">
            <AddAccountDialog>
              <Button
                variant="outline"
                className="h-full min-h-[160px] flex flex-col items-center justify-center gap-1.5 border-dashed bg-transparent hover:bg-secondary/50 px-2"
              >
                <div className="p-2 rounded-full bg-secondary text-foreground">
                  <Plus className="w-4 h-4" />
                </div>
                <span className="font-semibold text-xs mt-1 text-center leading-tight">
                  Add Account
                </span>
              </Button>
            </AddAccountDialog>

            {filtered.map((account) => (
              <AccountCard key={account.id} account={account} maxTradesPerDay={maxTradesPerDay} />
            ))}
          </div>
        )}
      </div>
    </Layout>
  );
}
