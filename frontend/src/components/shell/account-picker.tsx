"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { User } from "lucide-react";

interface Account {
  id: number;
  username: string;
}

export function AccountPicker({ children }: { children: React.ReactNode }) {
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function selectAccount(id: number | null, form?: FormData) {
    setBusy(true);
    try {
      const res = await fetch(id == null ? "/auth/create" : `/auth/select/${id}`, {
        method: "POST",
        body: form,
      });
      if (!res.ok || !(await res.json()).ok) throw new Error();
      setReady(true);
    } catch {
      setError(id == null ? "Could not create the account." : "Could not select the account.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const res = await fetch("/auth/accounts", { cache: "no-store" });
      if (!res.ok) throw new Error();
      const data = await res.json();
      if (cancelled) return;
      const list: Account[] = data.accounts;
      if (!Array.isArray(list)) throw new Error();
      if (list.some((item) => item.id === data.current_account_id)) {
        setReady(true);
      } else if (list.length === 1) {
        await selectAccount(list[0].id);
      } else {
        setAccounts(list);
      }
    })().catch(() => {
      if (!cancelled) setError("Could not load accounts.");
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (ready) return children;
  if (!accounts && !error) return <p role="status" className="p-7">Opening Allokatr…</p>;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-background">
      <div className="w-full max-w-sm border border-border bg-card p-6 space-y-4">
        <div className="text-center">
          <h2 className="text-title font-bold">Welcome to Allokatr</h2>
          <p className="text-sm text-muted-foreground mt-1">
            {error || (accounts?.length ? "Select an account to continue" : "Create your first account")}
          </p>
        </div>
        <div className="space-y-2">
          {error ? (
            <Button onClick={() => window.location.reload()}>Retry</Button>
          ) : accounts?.length === 0 ? (
            <form className="space-y-3" onSubmit={(event) => {
              event.preventDefault();
              void selectAccount(null, new FormData(event.currentTarget));
            }}>
              <Input aria-label="Username" name="username" placeholder="Username" required pattern=".*\S.*" />
              <Button type="submit" disabled={busy}>Create account</Button>
            </form>
          ) : accounts?.map((account) => (
            <Button
              key={account.id}
              variant="outline"
              disabled={busy}
              className="w-full justify-start gap-2"
              onClick={() => selectAccount(account.id)}
            >
              <User className="size-4 text-cyan" />
              {account.username}
            </Button>
          ))}
        </div>
      </div>
    </div>
  );
}
