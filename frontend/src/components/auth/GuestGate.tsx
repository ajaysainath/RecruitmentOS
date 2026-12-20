"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { Splash } from "./Splash";

/** Login and register pages: signed-in users are sent to the dashboard. */
export function GuestGate({ children }: { children: React.ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") router.replace("/");
  }, [status, router]);

  if (status !== "anonymous") return <Splash />;
  return <>{children}</>;
}