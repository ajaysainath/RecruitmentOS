import {
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  Clock3,
  Send,
  Users,
  type LucideIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  users: Users,
  send: Send,
  check: CheckCircle2,
  clock: Clock3,
};

type Props = {
  label: string;
  value: string;
  change: string;
  positive: boolean;
  icon: string;
};

export function StatCard({ label, value, change, positive, icon }: Props) {
  const Icon = ICONS[icon] ?? Users;
  const Trend = positive ? ArrowUpRight : ArrowDownRight;

  return (
    <div className="rounded-2xl border border-white/[0.07] bg-[#101827] p-5 transition hover:border-cyan-300/20">
      <div className="mb-5 flex items-center justify-between">
        <p className="text-sm text-slate-400">{label}</p>
        <div className="rounded-xl bg-cyan-300/10 p-2.5 text-cyan-300">
          <Icon size={18} />
        </div>
      </div>
      <div className="flex items-end justify-between gap-2">
        <p className="text-3xl font-semibold tracking-tight">{value}</p>
        <span
          className={`mb-1 flex items-center gap-1 text-xs ${
            positive ? "text-emerald-400" : "text-amber-400"
          }`}
        >
          <Trend size={14} />
          {change}
        </span>
      </div>
      <p className="mt-2 text-xs text-slate-500">vs. last month</p>
    </div>
  );
}
