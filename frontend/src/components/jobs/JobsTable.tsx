
import {
  BriefcaseBusiness,
  MapPin,
  Eye,
} from "lucide-react";

import { JobStatusBadge } from "./JobStatusBadge";
import type { Job } from "@/lib/jobs";

type Props = {
  items: Job[];
  onView: (job: Job) => void;
};

function formatDate(value: string) {
  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "Unavailable"
    : date.toLocaleDateString("en-GB", {
        day: "numeric",
        month: "short",
        year: "numeric",
      });
}

export function JobsTable({ items, onView }: Props) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[750px] text-left text-sm">
        <thead className="border-b border-white/[0.06] bg-white/[0.02] text-xs text-slate-400">
          <tr>
            <th className="px-5 py-4 font-medium">
              Job title
            </th>
            <th className="px-5 py-4 font-medium">
              Department
            </th>
            <th className="px-5 py-4 font-medium">
              Location
            </th>
            <th className="px-5 py-4 font-medium">
              Status
            </th>
            <th className="px-5 py-4 font-medium">
              Created
            </th>
            <th className="px-5 py-4 text-right font-medium">
              Actions
            </th>
          </tr>
        </thead>

        <tbody>
          {items.map((job) => (
            <tr
              key={job.id}
              className="border-b border-white/[0.05] transition last:border-b-0 hover:bg-white/[0.02]"
            >
              <td className="px-5 py-5">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-cyan-300/10 text-cyan-300">
                    <BriefcaseBusiness size={18} />
                  </div>

                  <span className="font-medium text-slate-100">
                    {job.title}
                  </span>
                </div>
              </td>

              <td className="px-5 py-5 text-slate-400">
                {job.department || "Not specified"}
              </td>

              <td className="px-5 py-5 text-slate-400">
                <div className="flex items-center gap-1.5">
                  <MapPin size={14} />
                  {job.location || "Not specified"}
                </div>
              </td>

              <td className="px-5 py-5">
                <JobStatusBadge status={job.status} />
              </td>

              <td className="whitespace-nowrap px-5 py-5 text-slate-400">
                {formatDate(job.created_at)}
              </td>

              <td className="px-5 py-5 text-right">
                <button
                  type="button"
                  onClick={() => onView(job)}
                  aria-label={`View ${job.title}`}
                  className="rounded-lg p-2 text-slate-400 transition hover:bg-white/[0.06] hover:text-cyan-300"
                >
                  <Eye size={17} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
