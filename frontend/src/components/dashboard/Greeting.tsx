"use client";

import { useAuth } from "@/lib/auth-context";

export function Greeting() {
  const { user } = useAuth();
  const firstName = user?.name.split(" ")[0] ?? "";

  return (
    <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
      Welcome back{firstName ? `, ${firstName}` : ""}
    </h1>
  );
}