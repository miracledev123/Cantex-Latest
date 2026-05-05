import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Lock, ShieldAlert, RefreshCw } from "lucide-react";
import { useCreateAccount, getListAccountsQueryKey } from "@workspace/api-client-react";
import { useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/hooks/use-toast";

const formSchema = z.object({
  name: z.string().min(1, "Name is required").max(80),
  operatorKey: z.string().min(32, "Operator key must be at least 32 chars"),
  tradingKey: z.string().min(32, "Trading key must be at least 32 chars"),
});

export function AddAccountDialog({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const form = useForm<z.infer<typeof formSchema>>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      name: "",
      operatorKey: "",
      tradingKey: "",
    },
  });

  const createAccount = useCreateAccount({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getListAccountsQueryKey() });
        toast({ title: "Account Added", description: "Successfully linked new Cantex account" });
        setOpen(false);
        form.reset();
      },
      onError: (error) => {
        toast({ title: "Failed to add account", description: error.message || "Unknown error", variant: "destructive" });
      }
    }
  });

  function onSubmit(values: z.infer<typeof formSchema>) {
    createAccount.mutate({ data: values });
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {children}
      </DialogTrigger>
      <DialogContent className="sm:max-w-[425px]">
        <DialogHeader>
          <DialogTitle>Add Cantex Account</DialogTitle>
          <DialogDescription>
            Link a new Cantex account to the automated swap bot.
          </DialogDescription>
        </DialogHeader>
        
        <div className="bg-secondary/50 rounded-md p-3 flex items-start gap-3 border border-border/50 text-sm mb-4">
          <ShieldAlert className="w-5 h-5 text-amber-500 mt-0.5 shrink-0" />
          <div className="text-muted-foreground">
            <span className="font-semibold text-foreground block mb-1">Security Notice</span>
            Operator and trading keys are sensitive private keys. They are securely encrypted at rest on the server and only used for signing authorized transactions.
          </div>
        </div>

        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
            <FormField
              control={form.control}
              name="name"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Account Name</FormLabel>
                  <FormControl>
                    <Input placeholder="e.g. Main Fund, Alpha Bot..." {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="operatorKey"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Cantex Operator Key (Ed25519)</FormLabel>
                  <FormControl>
                    <div className="relative">
                      <Input type="password" placeholder="Hex encoded private key" className="pl-9" {...field} />
                      <Lock className="w-4 h-4 absolute left-3 top-3 text-muted-foreground" />
                    </div>
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="tradingKey"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Cantex Intent Trading Key (secp256k1)</FormLabel>
                  <FormControl>
                    <div className="relative">
                      <Input type="password" placeholder="Hex encoded private key" className="pl-9" {...field} />
                      <Lock className="w-4 h-4 absolute left-3 top-3 text-muted-foreground" />
                    </div>
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <div className="pt-4 flex justify-end">
              <Button type="submit" disabled={createAccount.isPending}>
                {createAccount.isPending && <RefreshCw className="mr-2 h-4 w-4 animate-spin" />}
                Add Account
              </Button>
            </div>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
