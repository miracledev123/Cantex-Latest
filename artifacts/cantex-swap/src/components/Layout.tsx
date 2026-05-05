import { useState } from "react";
import { useGetBotStatus, useToggleBot, getGetBotStatusQueryKey } from "@workspace/api-client-react";
import { Play, Pause, RefreshCw, Menu, LayoutDashboard, Wallet, Settings as SettingsIcon, ArrowRightLeft, Activity } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useLocation } from "wouter";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";

const links = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/accounts", label: "Accounts", icon: Wallet },
  { href: "/swaps", label: "Swaps", icon: ArrowRightLeft },
  { href: "/activity", label: "Activity", icon: Activity },
  { href: "/settings", label: "Settings", icon: SettingsIcon },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const [location] = useLocation();
  const queryClient = useQueryClient();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const { data: status } = useGetBotStatus({
    query: {
      refetchInterval: 3000,
      queryKey: getGetBotStatusQueryKey(),
    },
  });

  const toggleBot = useToggleBot({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getGetBotStatusQueryKey() });
      },
    },
  });

  const isRunning = status?.running ?? false;

  return (
    <div className="min-h-[100dvh] flex flex-col bg-background text-foreground dark">
      <header className="sticky top-0 z-50 w-full border-b border-border/40 bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
        <div className="container grid h-16 max-w-screen-2xl grid-cols-[auto_1fr_auto] items-center gap-2 px-3 sm:px-4">
          {/* Left: Brand */}
          <Link href="/" className="flex items-center gap-2 shrink-0">
            <RefreshCw className="h-6 w-6 text-primary" />
            <span className="font-bold text-base sm:text-lg tracking-tight">CANTEX-SWAP</span>
          </Link>

          {/* Center: Nav links (desktop) */}
          <nav className="hidden lg:flex items-center justify-center gap-8 text-sm font-medium">
            {links.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className={`transition-colors hover:text-foreground/80 ${
                  location === link.href ? "text-foreground" : "text-foreground/60"
                }`}
              >
                {link.label}
              </Link>
            ))}
          </nav>

          {/* Right: Worker indicator + Run/Pause + hamburger */}
          <div className="flex items-center gap-2 sm:gap-3 lg:gap-4 min-w-0 justify-self-end">
            {/* Worker indicator — md+ */}
            {status && (
              <div className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-md bg-secondary/50 border border-border">
                <div
                  className={`w-2 h-2 rounded-full ${
                    status.workerOnline
                      ? "bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.6)]"
                      : "bg-red-400"
                  }`}
                />
                <span className="text-[10px] lg:text-xs font-medium text-muted-foreground uppercase tracking-wider">
                  {status.workerOnline ? "Online" : "Offline"}
                </span>
              </div>
            )}

            {/* Run/Pause control — always visible */}
            {status && (
              <div className="flex items-center gap-2 sm:gap-3 sm:pl-3 sm:border-l sm:border-border">
                <Badge
                  variant={isRunning ? "default" : "secondary"}
                  className={`hidden sm:inline-flex text-xs px-2 py-1 ${
                    isRunning ? "bg-emerald-500/10 text-emerald-500 border-emerald-500/20" : ""
                  }`}
                >
                  {isRunning ? (
                    <Play className="w-3 h-3 mr-1 fill-current" />
                  ) : (
                    <Pause className="w-3 h-3 mr-1 fill-current" />
                  )}
                  {isRunning ? "RUNNING" : "PAUSED"}
                </Badge>
                <Switch
                  checked={isRunning}
                  onCheckedChange={(checked) => toggleBot.mutate({ data: { running: checked } })}
                  disabled={toggleBot.isPending}
                  className="data-[state=checked]:bg-emerald-500"
                />
              </div>
            )}

            {/* Hamburger — mobile + tablet only */}
            <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
              <SheetTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="lg:hidden h-9 w-9 shrink-0"
                  aria-label="Open menu"
                >
                  <Menu className="h-5 w-5" />
                </Button>
              </SheetTrigger>
              <SheetContent side="right" className="w-72 sm:w-80 p-0 flex flex-col">
                <SheetHeader className="px-5 py-4 border-b border-border/40">
                  <SheetTitle className="flex items-center gap-2 text-base">
                    <RefreshCw className="h-5 w-5 text-primary" />
                    CANTEX-SWAP
                  </SheetTitle>
                </SheetHeader>

                <nav className="flex flex-col px-2 py-4 gap-1 flex-1">
                  {links.map((link) => {
                    const Icon = link.icon;
                    const active = location === link.href;
                    return (
                      <SheetClose asChild key={link.href}>
                        <Link
                          href={link.href}
                          className={`flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium transition-colors ${
                            active
                              ? "bg-secondary text-foreground"
                              : "text-foreground/70 hover:bg-secondary/50 hover:text-foreground"
                          }`}
                        >
                          <Icon className="h-4 w-4" />
                          {link.label}
                        </Link>
                      </SheetClose>
                    );
                  })}
                </nav>

                {/* Status block inside the drawer (mobile-friendly) */}
                {status && (
                  <div className="border-t border-border/40 p-4 space-y-3 text-sm">
                    <div className="flex items-center justify-between">
                      <span className="text-xs text-muted-foreground uppercase tracking-wider">
                        Worker
                      </span>
                      <span className="flex items-center gap-2">
                        <span
                          className={`w-2 h-2 rounded-full ${
                            status.workerOnline ? "bg-emerald-500" : "bg-red-400"
                          }`}
                        />
                        <span className="text-xs">
                          {status.workerOnline ? "Online" : "Offline"}
                        </span>
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-xs text-muted-foreground uppercase tracking-wider">
                        Bot
                      </span>
                      <Badge
                        variant={isRunning ? "default" : "secondary"}
                        className={`text-xs ${
                          isRunning
                            ? "bg-emerald-500/10 text-emerald-500 border-emerald-500/20"
                            : ""
                        }`}
                      >
                        {isRunning ? "RUNNING" : "PAUSED"}
                      </Badge>
                    </div>
                  </div>
                )}
              </SheetContent>
            </Sheet>
          </div>
        </div>
      </header>

      <main className="flex-1 flex flex-col w-full max-w-screen-2xl mx-auto p-3 sm:p-4 md:p-6 space-y-6">
        {children}
      </main>
    </div>
  );
}
