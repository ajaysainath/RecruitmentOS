import { Pencil, Trash2 } from "lucide-react";
import type { Candidate } from "@/lib/candidates";
import { StatusBadge } from "./StatusBadge";

type Props = {
  items: Candidate[];
  dimmed: boolean;
  canEdit: boolean;
  canDelete: boolean;
  onEdit: (candidate: Candidate) => void;
  onDelete: (candidate: Candidate) => void;
};

const dateFormat = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });

export function CandidatesTable({ items, dimmed, canEdit, canDelete, onEdit, onDelete }: Props) {
  const showActions = canEdit || canDelete;

  return (
    <div className={`overflow-x-auto transition-opacity ${dimmed ? "opacity-50" : ""}`}>
      <table className="w-full min-w-[640px] text-left text-xs">
        <thead className="bg-white/[0.02] text-slate-500">
          <tr>
            <th className="px-5 py-3 font-medium">Candidate</th>
            <th className="px-4 py-3 font-medium">Status</th>
            <th className="px-4 py-3 font-medium">Source</th>
            <th className="px-4 py-3 font-medium">Added</th>
            {showActions && <th className="px-5 py-3 text-right font-medium">Actions</th>}
          </tr>
        </thead>
        <tbody>
          {items.map((c) => (
            <tr key={c.id} className="border-t border-white/[0.05] hover:bg-white/[0.02]">
              <td className="px-5 py-4">
                <p className="text-sm font-medium text-slate-200">{c.name}</p>
                <p className="mt-1 text-[11px] text-slate-500">{c.email}</p>
              </td>
              <td className="px-4 py-4">
                <StatusBadge status={c.status} />
              </td>
              <td className="px-4 py-4 text-slate-400">{c.source ?? "-"}</td>
              <td className="px-4 py-4 text-slate-400">{dateFormat.format(new Date(c.created_at))}</td>
              {showActions && (
                <td className="px-5 py-4">
                  <div className="flex justify-end gap-1">
                    {canEdit && (
                      <button
                        onClick={() => onEdit(c)}
                        aria-label={`Edit ${c.name}`}
                        title="Edit"
                        className="rounded-lg p-2 text-slate-500 transition hover:bg-white/[0.06] hover:text-cyan-300"
                      >
                        <Pencil size={15} />
                      </button>
                    )}
                    {canDelete && (
                      <button
                        onClick={() => onDelete(c)}
                        aria-label={`Delete ${c.name}`}
                        title="Delete"
                        className="rounded-lg p-2 text-slate-500 transition hover:bg-white/[0.06] hover:text-rose-300"
                      >
                        <Trash2 size={15} />
                      </button>
                    )}
                  </div>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}