"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Shield } from "lucide-react";
import { useAuth } from "./auth-provider";
import { AppShell } from "./app-shell";
import { Skeleton } from "./ui/primitives";

export function AuthGate({
  children,
  fullBleed = false,
  activeConnectionName,
}: {
  children: React.ReactNode;
  fullBleed?: boolean;
  activeConnectionName?: string;
}) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <div className="flex min-h-dvh flex-col bg-[var(--bg)]">
        <div className="flex h-14 items-center justify-between border-b border-[var(--border)] bg-[var(--surface)] px-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-[var(--accent)] text-[var(--accent-fg)]">
              <Shield className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="text-sm font-semibold text-[var(--ink)]">
              SentinelSQL
            </span>
          </div>
          <Skeleton className="h-6 w-40" />
        </div>
        <div className="mx-auto w-full max-w-[1200px] space-y-4 p-6">
          <Skeleton className="h-8 w-56" />
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-[360px]" />
            <Skeleton className="h-[360px]" />
          </div>
        </div>
      </div>
    );
  }

  return (
    <AppShell
      fullBleed={fullBleed}
      activeConnectionName={activeConnectionName}
    >
      {children}
    </AppShell>
  );
}
