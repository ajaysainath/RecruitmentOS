import {
  APPLICATION_STATUS_LABELS,
  type ApplicationStatus,
} from "@/lib/applications";

const STATUS_STYLES: Record<
  ApplicationStatus,
  string
> = {
  applied:
    "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",

  shortlisted:
    "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300",

  interview:
    "bg-violet-100 text-violet-700 dark:bg-violet-950 dark:text-violet-300",

  selected:
    "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",

  on_hold:
    "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300",

  rejected:
    "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
};

type Props = {
  status: ApplicationStatus;
};

export function ApplicationStatusBadge({
  status,
}: Props) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${STATUS_STYLES[status]}`}
    >
      <span
        aria-hidden="true"
        className="h-1.5 w-1.5 rounded-full bg-current"
      />

      {APPLICATION_STATUS_LABELS[status]}
    </span>
  );
}