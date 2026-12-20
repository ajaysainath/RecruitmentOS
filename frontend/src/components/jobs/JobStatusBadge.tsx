
import {
  JOB_STATUS_LABELS,
  type JobStatus,
} from "@/lib/jobs";

const STYLES: Record<JobStatus, string> = {
  draft: "bg-slate-400/10 text-slate-300",
  active: "bg-emerald-400/10 text-emerald-300",
  paused: "bg-amber-400/10 text-amber-300",
  closed: "bg-rose-400/10 text-rose-300",
};

export function JobStatusBadge({
  status,
}: {
  status: JobStatus;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${STYLES[status] ?? "bg-slate-400/10 text-slate-300"}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {JOB_STATUS_LABELS[status] ?? "Unknown"}
    </span>
  );
}
