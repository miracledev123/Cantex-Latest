import { Layout } from "@/components/Layout";
import { useGetSettings, useUpdateSettings, getGetSettingsQueryKey } from "@workspace/api-client-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Form, FormControl, FormDescription, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/hooks/use-toast";
import { Settings as SettingsIcon, Save, RefreshCw } from "lucide-react";
import { useEffect, useRef } from "react";

const formSchema = z.object({
  maxTradesPerDay: z.coerce.number().int().min(0),
  swapMode: z.enum(["USDCx_CBTC_BACK_AND_FORTH"]),
  pollIntervalSec: z.coerce.number().int().min(1),
  takeProfitPct: z.coerce.number().min(0),
  stopLossPct: z.coerce.number().min(0),
  dailyDrawdownLimitCc: z.coerce.number().min(0),
  maxCcPerTrade: z.coerce.number().min(0),
  gasReservedCc: z.coerce.number().min(0),
  maxCantonGasFeeCc: z.coerce.number().min(0),
  maxSlippagePct: z.coerce.number().min(0).max(1),
  feeWatchIntervalSec: z.coerce.number().int().min(1),
  randomDelayMinSec: z.coerce.number().int().min(0),
  randomDelayMaxSec: z.coerce.number().int().min(0),
});

export default function Settings() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  
  const { data: settings, isLoading } = useGetSettings({
    query: { queryKey: getGetSettingsQueryKey() }
  });

  const form = useForm<z.infer<typeof formSchema>>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      maxTradesPerDay: 30,
      swapMode: "USDCx_CBTC_BACK_AND_FORTH",
      pollIntervalSec: 3,
      takeProfitPct: 0,
      stopLossPct: 0,
      dailyDrawdownLimitCc: 0,
      maxCcPerTrade: 0,
      gasReservedCc: 1.0,
      maxCantonGasFeeCc: 0.24,
      maxSlippagePct: 0.02,
      feeWatchIntervalSec: 1,
      randomDelayMinSec: 0,
      randomDelayMaxSec: 0,
    }
  });

  const initRef = useRef(false);
  useEffect(() => {
    if (settings && !initRef.current) {
      form.reset(settings);
      initRef.current = true;
    }
  }, [settings, form]);

  const updateSettings = useUpdateSettings({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getGetSettingsQueryKey() });
        toast({ title: "Settings Saved", description: "Bot configuration has been updated." });
      },
      onError: (err) => {
        toast({ title: "Save Failed", description: err.message || "Unknown error", variant: "destructive" });
      }
    }
  });

  function onSubmit(values: z.infer<typeof formSchema>) {
    updateSettings.mutate({ data: values });
  }

  if (isLoading) {
    return (
      <Layout>
        <div className="flex justify-center py-20">
          <RefreshCw className="w-8 h-8 animate-spin text-muted-foreground" />
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="flex flex-col gap-4 max-w-4xl mx-auto w-full">
        <div className="flex items-center gap-2">
          <SettingsIcon className="w-5 h-5 text-primary" />
          <h1 className="text-2xl font-bold tracking-tight">Bot Configuration</h1>
        </div>

        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6">
            
            <Card>
              <CardHeader>
                <CardTitle>Strategy</CardTitle>
                <CardDescription>Core trading parameters</CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <FormField control={form.control} name="swapMode" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Swap Mode</FormLabel>
                    <Select onValueChange={field.onChange} defaultValue={field.value}>
                      <FormControl>
                        <SelectTrigger>
                          <SelectValue placeholder="Select mode" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        <SelectItem value="USDCx_CBTC_BACK_AND_FORTH">USDCx &lt;-&gt; cBTC (back-and-forth)</SelectItem>
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="maxTradesPerDay" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Max Trades per day</FormLabel>
                    <FormControl>
                      <Input type="number" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="pollIntervalSec" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Poll Interval (sec)</FormLabel>
                    <FormControl>
                      <Input type="number" {...field} />
                    </FormControl>
                    <FormDescription>How often the bot checks prices and balances</FormDescription>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="dailyDrawdownLimitCc" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Daily Draw-Down Limit (CC)</FormLabel>
                    <FormControl>
                      <Input type="number" step="0.01" {...field} />
                    </FormControl>
                    <FormDescription>Pause trading for the rest of the UTC day if CC drops by this from the day open. 0 = disable</FormDescription>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="takeProfitPct" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Take-Profit % (cBTC-&gt;USDCx leg)</FormLabel>
                    <FormControl>
                      <Input type="number" step="0.01" {...field} />
                    </FormControl>
                    <FormDescription>Wait until selling cBTC back returns this % above USDCx spent. 0 = flip immediately</FormDescription>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="stopLossPct" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Stop-Loss % (cBTC-&gt;USDCx leg)</FormLabel>
                    <FormControl>
                      <Input type="number" step="0.01" {...field} />
                    </FormControl>
                    <FormDescription>Sell immediately if loss exceeds this %. Overrides take-profit. 0 = disable</FormDescription>
                    <FormMessage />
                  </FormItem>
                )} />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Gas & Fees</CardTitle>
                <CardDescription>Canton network fee thresholds and balance limits</CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <FormField control={form.control} name="maxCantonGasFeeCc" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Max Canton Gas Fee (CC)</FormLabel>
                    <FormControl>
                      <Input type="number" step="0.01" {...field} />
                    </FormControl>
                    <FormDescription>Pauses if Canton network gas exceeds this. LP fees are paid on top</FormDescription>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="gasReservedCc" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Gas Reserved (CC)</FormLabel>
                    <FormControl>
                      <Input type="number" step="0.01" {...field} />
                    </FormControl>
                    <FormDescription>CC kept for Canton gas fees, never sold</FormDescription>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="maxCcPerTrade" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Max CC Per Trade</FormLabel>
                    <FormControl>
                      <Input type="number" step="0.01" {...field} />
                    </FormControl>
                    <FormDescription>Hard cap on CC sold per swap leg. 0 = full available balance</FormDescription>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="maxSlippagePct" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Max Slippage (fraction, e.g. 0.02 = 2%)</FormLabel>
                    <FormControl>
                      <Input type="number" step="0.001" min="0" max="1" {...field} />
                    </FormControl>
                    <FormDescription>
                      Defer the swap if the live re-quote returns more than this fraction below the
                      pre-flight quote. 0 = disable. Trade is never submitted on a breach, so it cannot fail.
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )} />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Timing & Anti-Spam</CardTitle>
                <CardDescription>Pacing parameters to avoid rate limits</CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-6">
                <FormField control={form.control} name="feeWatchIntervalSec" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Fee-watch interval (sec)</FormLabel>
                    <FormControl>
                      <Input type="number" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="randomDelayMinSec" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Random delay min (sec)</FormLabel>
                    <FormControl>
                      <Input type="number" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )} />

                <FormField control={form.control} name="randomDelayMaxSec" render={({ field }) => (
                  <FormItem>
                    <FormLabel>Random delay max (sec)</FormLabel>
                    <FormControl>
                      <Input type="number" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )} />
              </CardContent>
            </Card>

            <div className="flex justify-end pt-4 pb-12">
              <Button type="submit" size="lg" disabled={updateSettings.isPending} className="w-full md:w-auto px-8">
                {updateSettings.isPending ? <RefreshCw className="mr-2 h-5 w-5 animate-spin" /> : <Save className="mr-2 h-5 w-5" />}
                Save Configuration
              </Button>
            </div>

          </form>
        </Form>
      </div>
    </Layout>
  );
}
