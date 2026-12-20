"use client";

import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";
import { pipeline } from "@/lib/mock-data";

export function PipelineChart() {
  const total = pipeline.reduce((sum, s) => sum + s.value, 0);

  return (
    <div className="rounded-2xl border border-white/[0.07] bg-[#101827] p-5 sm:p-6">
      <h3 className="font-semibold">Candidate pipeline</h3>
      <p className="mt-1 text-xs text-slate-500">Current application distribution</p>

      <div className="relative my-6 h-44 w-full">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <PieChart>
            <Pie
              data={pipeline}
              dataKey="value"
              innerRadius={58}
              outerRadius={78}
              paddingAngle={3}
              stroke="none"
            >
              {pipeline.map((s) => (
                <Cell key={s.name} fill={s.color} />
              ))}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <p className="text-3xl font-semibold">{total.toLocaleString("en-US")}</p>
          <p className="text-[10px] text-slate-500">Candidates</p>
        </div>
      </div>

      <ul className="space-y-3">
        {pipeline.map((s) => (
          <li key={s.name} className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-2 text-slate-400">
              <span className="h-2 w-2 rounded-full" style={{ background: s.color }} />
              {s.name}
            </span>
            <span className="font-medium text-slate-200">{s.value.toLocaleString("en-US")}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
