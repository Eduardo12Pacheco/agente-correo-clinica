import { Navigate, useLocation } from "react-router-dom";
import type { ReactNode } from "react";

import { Skeleton } from "@/components/Skeleton";
import { useMe } from "@/api/queries";

export function AuthGate({ children }: { children: ReactNode }) {
  const { data, isPending, isError } = useMe();
  const location = useLocation();

  if (isPending) {
    return (
      <div className="flex h-full items-center justify-center bg-bg p-8">
        <div className="w-[320px]">
          <Skeleton lines={3} />
        </div>
      </div>
    );
  }

  if (isError || !data) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  return <>{children}</>;
}
