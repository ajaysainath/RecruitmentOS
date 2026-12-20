import { STATUS_LABELS, type CandidateStatus } from "@/lib/candidates";

const STYLES: Record<CandidateStatus, string> = {
  applied: "bg-slate-400/10 text-slate-300",
  shortlisted: "bg-cyan-300/10 text-cyan-300",
  interview: "bg-violet-400/10 text-violet-300",
  selected: "bg-emerald-400/10 text-emerald-400",
  on_hold: "bg-amber-400/10 text-amber-400",
  rejected: "bg-rose-400/10 text-rose-300",
};

export function StatusBadge({ status }: { status: CandidateStatus }) {
  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-medium ${STYLES[status]}`}>
      {STATUS_LABELS[status]}
    </span>
  );
}