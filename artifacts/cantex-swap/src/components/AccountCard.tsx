import { useState } from "react";
import { Copy, Pause, Play, Trash2, RefreshCw, AlertCircle, CheckCircle2, HelpCircle } from "lucide-react";
import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger } from "@/components/ui/alert-dialog";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useToggleAccountPause, useResetAccountCount, useDeleteAccount, getListAccountsQueryKey } from "@workspace/api-client-react";
import { useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/hooks/use-toast";
import { formatCurrency, truncateAddress } from "@/lib/format";
import type { Account } from "@workspace/api-client-react";

export function AccountCard({
  account,
  maxTradesPerDay,
}: {
  account: Account;
  maxTradesPerDay: number;
}) {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [isDeleting, setIsDeleting] = useState(false);

  const togglePause = useToggleAccountPause({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getListAccountsQueryKey() });
        toast({ title: account.paused ? "Account Resumed" : "Account Paused", description: `${account.name} is now ${account.paused ? 'active' : 'paused'}` });
      },
      onError: (err) => {
        toast({ title: "Failed to toggle pause", description: err.message || "Unknown error", variant: "destructive" });
      }
    }
  });

  const resetCount = useResetAccountCount({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getListAccountsQueryKey() });
        toast({ title: "Count Reset", description: `Today's swaps for ${account.name} reset to 0` });
      },
      onError: (err) => {
        toast({ title: "Failed to reset count", description: err.message || "Unknown error", variant: "destructive" });
      }
    }
  });

  const deleteAccount = useDeleteAccount({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getListAccountsQueryKey() });
        toast({ title: "Account Unlinked", description: `${account.name} has been removed` });
        setIsDeleting(false);
      },
      onError: (err) => {
        toast({ title: "Failed to unlink account", description: err.message || "Unknown error", variant: "destructive" });
        setIsDeleting(false);
      }
    }
  });

  const copyAddress = () => {
    if (account.partyAddress) {
      navigator.clipboard.writeText(account.partyAddress);
      toast({ title: "Address Copied", description: "Copied to clipboard" });
    }
  };

  const getStatusIcon = () => {
    switch (account.status) {
      case 'ok': return <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />;
      case 'error': return <AlertCircle className="w-3.5 h-3.5 text-destructive" />;
      default: return <HelpCircle className="w-3.5 h-3.5 text-muted-foreground" />;
    }
  };

  return (
    <Card className="flex flex-col bg-card border-border/50 shadow-sm hover:shadow-md transition-shadow">
      <CardHeader className="p-3 pb-1.5 flex flex-row items-start justify-between space-y-0 gap-2">
        <div className="space-y-0.5 min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <h3 className="font-semibold text-sm leading-none tracking-tight truncate" title={account.name}>
              {account.name}
            </h3>
            {account.paused && (
              <Badge variant="secondary" className="text-[9px] uppercase tracking-wider px-1 py-0 h-4 leading-none">Paused</Badge>
            )}
          </div>
          <div className="flex items-center gap-1 text-xs text-muted-foreground">
            <span className="font-mono text-[10px] truncate">{truncateAddress(account.partyAddress)}</span>
            {account.partyAddress && (
              <Button variant="ghost" size="icon" className="h-4 w-4 text-muted-foreground hover:text-foreground" onClick={copyAddress}>
                <Copy className="h-2.5 w-2.5" />
              </Button>
            )}
          </div>
        </div>
        <Tooltip>
          <TooltipTrigger asChild>
            <div className="flex items-center gap-1 px-1.5 py-0.5 rounded-full bg-secondary/30 border border-border/50 shrink-0">
              {getStatusIcon()}
              <span className="text-[10px] font-medium capitalize">{account.status}</span>
            </div>
          </TooltipTrigger>
          {account.statusMessage && (
            <TooltipContent>
              <p className="max-w-xs whitespace-pre-wrap">{account.statusMessage}</p>
            </TooltipContent>
          )}
        </Tooltip>
      </CardHeader>

      {account.statusMessage && (
        <div
          className={`mx-3 mb-1 px-2 py-1 rounded text-[10px] leading-snug border ${
            account.statusMessage.startsWith("Low gas budget:")
              ? "bg-amber-500/10 border-amber-500/20 text-amber-300"
              : account.status === "error"
                ? "bg-red-500/10 border-red-500/20 text-red-300"
                : "bg-secondary/40 border-border/40 text-muted-foreground"
          }`}
        >
          {account.statusMessage}
        </div>
      )}

      <CardContent className="p-3 pt-1.5 flex-1 space-y-2">
        <div className="grid grid-cols-3 gap-x-2 gap-y-1">
          <div className="flex flex-col">
            <span className="text-[9px] uppercase tracking-wider font-semibold text-muted-foreground">USDCx</span>
            <span className="font-mono text-xs font-medium truncate">{formatCurrency(account.balanceUsdcx, 2)}</span>
          </div>
          <div className="flex flex-col">
            <span className="text-[9px] uppercase tracking-wider font-semibold text-muted-foreground">CC</span>
            <span className="font-mono text-xs font-medium truncate">{formatCurrency(account.balanceCc, 2)}</span>
          </div>
          <div className="flex flex-col">
            <span className="text-[9px] uppercase tracking-wider font-semibold text-muted-foreground">cBTC</span>
            <span className="font-mono text-xs font-medium text-emerald-400 truncate">{formatCurrency(account.balanceCbtc, 6)}</span>
          </div>
        </div>

        <div className="flex items-center justify-between pt-1.5 border-t border-border/40">
          <div className="flex flex-col">
            <span className="text-[9px] uppercase tracking-wider font-semibold text-muted-foreground">Swaps Today</span>
            <span className="font-mono text-xs">
              {account.swapsToday} / {maxTradesPerDay > 0 ? maxTradesPerDay : "∞"}
            </span>
          </div>
          <div className="flex flex-col items-end">
            <span className="text-[9px] uppercase tracking-wider font-semibold text-muted-foreground">Lifetime</span>
            <span className="font-mono text-xs text-muted-foreground">{account.totalSwaps}</span>
          </div>
        </div>
      </CardContent>

      <CardFooter className="p-2 pt-0 flex items-center gap-1.5">
        <Button
          variant={account.paused ? "default" : "secondary"}
          size="sm"
          className="flex-1 h-7 text-[11px] px-2"
          onClick={() => togglePause.mutate({ id: account.id, data: { paused: !account.paused } })}
          disabled={togglePause.isPending}
        >
          {account.paused ? <Play className="w-3 h-3 mr-1" /> : <Pause className="w-3 h-3 mr-1" />}
          {account.paused ? "Resume" : "Pause"}
        </Button>
        <Button
          variant="outline"
          size="icon"
          className="h-7 w-7"
          title="Reset today's count"
          onClick={() => resetCount.mutate({ id: account.id })}
          disabled={resetCount.isPending}
        >
          <RefreshCw className={`w-3 h-3 ${resetCount.isPending ? "animate-spin" : ""}`} />
        </Button>

        <AlertDialog open={isDeleting} onOpenChange={setIsDeleting}>
          <AlertDialogTrigger asChild>
            <Button variant="outline" size="icon" className="h-7 w-7 text-destructive hover:text-destructive hover:bg-destructive/10 border-destructive/20">
              <Trash2 className="w-3 h-3" />
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Unlink Account</AlertDialogTitle>
              <AlertDialogDescription>
                Are you sure you want to unlink {account.name}? This will stop all bot activity for this account.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancel</AlertDialogCancel>
              <AlertDialogAction
                onClick={(e) => {
                  e.preventDefault();
                  deleteAccount.mutate({ id: account.id });
                }}
                className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              >
                {deleteAccount.isPending ? "Unlinking..." : "Unlink"}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </CardFooter>
    </Card>
  );
}
