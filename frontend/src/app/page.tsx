"use client";

import { Suspense, useCallback, useState } from "react";
import { AuthGate } from "@/components/auth-gate";
import { QueryWorkspace } from "@/components/workspace/query-workspace";
import { Skeleton } from "@/components/ui/primitives";

export default function HomePage() {
  const [connectionName, setConnectionName] = useState("demo-analytics");
  const handleConnectionLoaded = useCallback((name: string) => {
    setConnectionName(name);
  }, []);

  return (
    <AuthGate fullBleed activeConnectionName={connectionName}>
      <Suspense
        fallback={
          <div className="grid flex-1 gap-4 p-6 lg:grid-cols-[400px_1fr]">
            <Skeleton className="h-[520px]" />
            <Skeleton className="h-[520px]" />
          </div>
        }
      >
        <QueryWorkspace onConnectionLoaded={handleConnectionLoaded} />
      </Suspense>
    </AuthGate>
  );
}
