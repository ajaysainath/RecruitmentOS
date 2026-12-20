"use client";

import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Plus, Search, Users } from "lucide-react";
import { CandidateDialog } from "@/components/candidates/CandidateDialog";
import { CandidatesTable } from "@/components/candidates/CandidatesTable";
import { DeleteCandidateDialog } from "@/components/candidates/DeleteCandidateDialog";
import { useAuth } from "@/lib/auth-context";
import {
  STATUSES,
  STATUS_LABELS,
  getCandidateStats,
  listCandidates,
  type Candidate,
  type CandidateList,
  type CandidateStats,
  type CandidateStatus,
} from "@/lib/candidates";
import { errorMessage } from "@/lib/errors";
import { hasRole } from "@/lib/roles";

const PAGE_SIZE = 20;

type DialogState =
  | { mode: "create" }
  | { mode: "edit"; candidate: Candidate }
  | { mode: "delete"; candidate: Candidate }
  | null;

type ListResult = { key: string; data: CandidateList | null; error: string | null };

export default function CandidatesPage() {
  const { user } = useAuth();
  const role = user?.memberships[0]?.role;
  const canEdit = hasRole(role, "recruiter");
  const canDelete = hasRole(role, "admin");

  const [searchInput, setSearchInput] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<CandidateStatus | "">("");
  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [dialog, setDialog] = useState<DialogState>(null);

  const [result, setResult] = useState<ListResult>({ key: "", data: null, error: null });
  const [stats, setStats] = useState<CandidateStats | null>(null);

  // Wait for the user to stop typing before searching.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const requestKey = `${query}|${status}|${page}|${reload}`;

  useEffect(() => {
    let cancelled = false;
    listCandidates({ q: query, status, page, pageSize: PAGE_SIZE })
      .then((data) => {
        if (!cancelled) setResult({ key: requestKey, data, error: null });
      })
      .catch((err: unknown) => {
        if (!cancelled) setResult({ key: requestKey, data: null, error: errorMessage(err) });
      });
    return () => {
      cancelled = true;
    };
  }, [requestKey, query, status, page]);

  useEffect(() => {
    let cancelled = false;
    getCandidateStats()
      .then((data) => {
        if (!cancelled) setStats(data);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [reload]);

  const loading = result.key !== requestKey;
  const error = !loading ? result.error : null;
  const data = result.data;
  const total = data?.total ?? 0;
  const lastPage = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const filtersActive = query !== "" || status !== "";

  function changeStatus(next: CandidateStatus | "") {
    setStatus(next);
    setPage(1);
  }

  function refresh() {
    setReload((n) => n + 1);
  }

  function afterSave() {
    setDialog(null);
    refresh();
  }

  function afterDelete() {
    setDialog(null);
    // If that was the last row on the last page, step back one page.
    setPage((p) => Math.max(1, Math.min(p, Math.ceil((total - 1) / PAGE_SIZE))));
    refresh();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">Candidates</h1>
          <p className="mt-2 text-sm text-slate-400">
            Everyone who has applied, and where they are in your process.
          </p>
        </div>
        {canEdit && (
          <button
            onClick={() => setDialog({ mode: "create" })}
            className="flex items-center justify-center gap-2 rounded-xl bg-cyan-300 px-4 py-3 text-sm font-semibold text-[#07111c] transition hover:bg-cyan-200"
          >
            <Plus size={17} />
            Add candidate
          </button>
        )}
      </div>

      <div className="flex gap-2 overflow-x-auto pb-1">
        {[{ value: "" as const, label: "All", count: stats?.total }, ...STATUSES.map((s) => ({
          value: s,
          label: STATUS_LABELS[s],
          count: stats?.by_status[s],
        }))].map((chip) => (
          <button
            key={chip.value || "all"}
            onClick={() => changeStatus(chip.value)}
            aria-pressed={status === chip.value}
            className={`flex shrink-0 items-center gap-2 rounded-full border px-3.5 py-2 text-xs transition ${
              status === chip.value
                ? "border-cyan-300/40 bg-cyan-300/10 text-cyan-300"
                : "border-white/[0.08] text-slate-400 hover:bg-white/[0.04] hover:text-white"
            }`}
          >
            {chip.label}
            {chip.count !== undefined && <span className="text-[11px] text-slate-500">{chip.count}</span>}
          </button>
        ))}
      </div>

      <div className="overflow-hidden rounded-2xl border border-white/[0.07] bg-[#101827]">
        <div className="border-b border-white/[0.07] p-4">
          <div className="flex items-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2.5 sm:max-w-sm">
            <Search size={15} className="text-slate-500" />
            <input
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              aria-label="Search candidates"
              placeholder="Search by name or email"
              className="w-full bg-transparent text-sm text-slate-100 outline-none placeholder:text-slate-600"
            />
          </div>
        </div>

        {error ? (
          <div role="alert" className="flex flex-col items-center gap-3 px-6 py-16 text-center">
            <p className="text-sm text-red-300">{error}</p>
            <button
              onClick={refresh}
              className="rounded-xl border border-white/10 px-4 py-2 text-sm text-slate-300 transition hover:bg-white/5"
            >
              Try again
            </button>
          </div>
        ) : !data ? (
          <div className="space-y-px" aria-busy="true" aria-label="Loading candidates">
            {Array.from({ length: 5 }, (_, i) => (
              <div key={i} className="flex items-center gap-4 border-t border-white/[0.05] px-5 py-5 first:border-t-0">
                <div className="h-3 w-40 animate-pulse rounded bg-white/[0.06]" />
                <div className="h-5 w-20 animate-pulse rounded-full bg-white/[0.06]" />
              </div>
            ))}
          </div>
        ) : data.items.length === 0 ? (
          <div className="flex flex-col items-center px-6 py-16 text-center">
            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-cyan-300/20 bg-cyan-300/10 text-cyan-300">
              <Users size={24} />
            </div>
            <h2 className="font-semibold">{filtersActive ? "No candidates match" : "No candidates yet"}</h2>
            <p className="mt-2 max-w-sm text-sm leading-6 text-slate-400">
              {filtersActive
                ? "Try a different search or status filter."
                : "Add your first candidate to start tracking applications and sending updates."}
            </p>
            {!filtersActive && canEdit && (
              <button
                onClick={() => setDialog({ mode: "create" })}
                className="mt-5 rounded-xl bg-cyan-300 px-4 py-2.5 text-sm font-semibold text-[#07111c] transition hover:bg-cyan-200"
              >
                Add candidate
              </button>
            )}
          </div>
        ) : (
          <>
            <CandidatesTable
              items={data.items}
              dimmed={loading}
              canEdit={canEdit}
              canDelete={canDelete}
              onEdit={(candidate) => setDialog({ mode: "edit", candidate })}
              onDelete={(candidate) => setDialog({ mode: "delete", candidate })}
            />
            <div className="flex items-center justify-between border-t border-white/[0.07] px-5 py-3 text-xs text-slate-500">
              <span>
                Showing {(page - 1) * PAGE_SIZE + 1}-{Math.min(page * PAGE_SIZE, total)} of {total}
              </span>
              <div className="flex gap-1">
                <button
                  onClick={() => setPage((p) => p - 1)}
                  disabled={page <= 1}
                  aria-label="Previous page"
                  className="rounded-lg p-2 transition hover:bg-white/[0.06] hover:text-white disabled:opacity-30 disabled:hover:bg-transparent"
                >
                  <ChevronLeft size={16} />
                </button>
                <button
                  onClick={() => setPage((p) => p + 1)}
                  disabled={page >= lastPage}
                  aria-label="Next page"
                  className="rounded-lg p-2 transition hover:bg-white/[0.06] hover:text-white disabled:opacity-30 disabled:hover:bg-transparent"
                >
                  <ChevronRight size={16} />
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {dialog?.mode === "create" && <CandidateDialog onClose={() => setDialog(null)} onSaved={afterSave} />}
      {dialog?.mode === "edit" && (
        <CandidateDialog candidate={dialog.candidate} onClose={() => setDialog(null)} onSaved={afterSave} />
      )}
      {dialog?.mode === "delete" && (
        <DeleteCandidateDialog candidate={dialog.candidate} onClose={() => setDialog(null)} onDeleted={afterDelete} />
      )}
    </div>
  );
}