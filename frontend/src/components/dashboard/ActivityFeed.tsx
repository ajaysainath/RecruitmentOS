import { CheckCircle2, CircleAlert, Users, type LucideIcon } from "lucide-react";
import { activities } from "@/lib/mock-data";

const ICONS: Record<string, LucideIcon> = {
  check: CheckCircle2,
  users: Users,
  alert: CircleAlert,
};

export function ActivityFeed() {
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-[#101827] p-5">
      <h3 className="font-semibold">Recent activity</h3>
      <p className="mb-5 mt-1 text-xs text-slate-500">Latest workspace updates</p>

      <ul className="space-y-5">
        {activities.map((a) => {
          const Icon = ICONS[a.icon] ?? CheckCircle2;
          return (
            <li key={a.id} className="flex gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/[0.05] text-cyan-300">
                <Icon size={16} />
              </div>
              <div className="min-w-0">
                <p className="text-xs font-medium text-slate-200">{a.title}</p>
                <p className="mt-1 truncate text-[11px] text-slate-500">{a.detail}</p>
                <p className="mt-1.5 text-[10px] text-slate-600">{a.time}</p>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
