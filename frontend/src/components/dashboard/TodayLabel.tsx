"use client";

import { useSyncExternalStore } from "react";

const subscribe = () => () => {};

const getClientLabel = () =>
  new Date().toLocaleDateString("en-US", {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  });

// Empty on the server, real date in the browser (avoids hydration mismatch).
export function TodayLabel() {
  const label = useSyncExternalStore(subscribe, getClientLabel, () => "");
  return <p className="mb-2 h-5 text-sm text-cyan-300">{label}</p>;
}
