"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { emailActivity } from "@/lib/mock-data";

export function EmailActivityChart() {
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-[#101827] p-5 sm:p-6">
      <h3 className="font-semibold">Email activity</h3>
      <p className="mb-6 mt-1 text-xs text-slate-500">Campaign delivery over the last 7 days</p>

      <div className="h-60 w-full">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart data={emailActivity} barGap={6}>
            <CartesianGrid vertical={false} stroke="rgba(255,255,255,0.06)" />
            <XAxis
              dataKey="day"
              tickLine={false}
              axisLine={false}
              tick={{ fill: "#64748b", fontSize: 11 }}
            />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.04)" }}
              contentStyle={{
                background: "#0d1422",
                border: "1px solid rgba(255,255,255,0.1)",
                borderRadius: 12,
                fontSize: 12,
              }}
            />
            <Bar dataKey="delivered" name="Delivered" fill="#67e8f9" radius={[6, 6, 0, 0]} />
            <Bar dataKey="opened" name="Opened" fill="#3b82f6" fillOpacity={0.5} radius={[6, 6, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
