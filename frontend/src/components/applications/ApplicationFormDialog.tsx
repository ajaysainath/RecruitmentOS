"use client";

import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";

import { X, UserPlus } from "lucide-react";

import { ApiError } from "@/lib/api";
import { errorMessage } from "@/lib/errors";

import {
  createApplication,
  listApplications,
} from "@/lib/applications";

import {
  listCandidates,
  type CandidateList,
} from "@/lib/candidates";

import type { Job } from "@/lib/jobs";

type Props = {
  job: Job;
  onClose: () => void;
  onSaved: () => void;
};

const PAGE_SIZE = 20;

type CandidateResult = {
  key: string;
  data: CandidateList | null;
  error: string | null;
};

export function ApplicationFormDialog({
  job,
  onClose,
  onSaved,
}: Props) {
  const dialogRef =
    useRef<HTMLDialogElement>(null);

  const locked = useRef(false);

  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);

  const [candidateId, setCandidateId] =
    useState("");

  const [confirmed, setConfirmed] =
    useState(false);

  const [saving, setSaving] =
    useState(false);

  const [uncertain, setUncertain] =
    useState(false);

  const [error, setError] =
    useState("");

  const [result, setResult] =
    useState<CandidateResult>({
      key: "",
      data: null,
      error: null,
    });

  const requestKey = `${page}:${query}`;

  useEffect(() => {
    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }

    return () => {
      if (dialog?.open) {
        dialog.close();
      }
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    listCandidates({
      q: query,
      page,
      pageSize: PAGE_SIZE,
    })
      .then((data) => {
        if (!cancelled) {
          setResult({
            key: requestKey,
            data,
            error: null,
          });
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setResult({
            key: requestKey,
            data: null,
            error: errorMessage(err),
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [page, query, requestKey]);

  const loading =
    result.key !== requestKey;

  const data =
    loading ? null : result.data;

  const selectedCandidate =
    data?.items.find(
      (candidate) =>
        candidate.id === candidateId,
    );

  const lastPage = Math.max(
    1,
    Math.ceil(
      (data?.total ?? 0) / PAGE_SIZE,
    ),
  );

  function resetSelection() {
    setCandidateId("");
    setConfirmed(false);
    setError("");
  }

  function close() {
    if (!locked.current) {
      onClose();
    }
  }

  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (
      locked.current ||
      uncertain ||
      !selectedCandidate ||
      !confirmed
    ) {
      return;
    }

    locked.current = true;
    setSaving(true);
    setError("");

    let writeStarted = false;

    try {
      const existing =
        await listApplications(job.id);

      if (
        existing.items.some(
          (item) =>
            item.candidate_id === candidateId,
        )
      ) {
        setError(
          "This candidate already has an application for this job.",
        );

        return;
      }

      writeStarted = true;

      const application =
        await createApplication({
          job_id: job.id,
          candidate_id: candidateId,
        });

      if (
        !application.id ||
        application.job_id !== job.id ||
        application.candidate_id !== candidateId ||
        application.status !== "applied"
      ) {
        setUncertain(true);

        setError(
          "Unexpected application response. Close this dialog and refresh before trying again.",
        );

        return;
      }

      onSaved();
    } catch (err: unknown) {
      if (
        writeStarted &&
        (
          !(err instanceof ApiError) ||
          err.status === 0 ||
          err.status === 401 ||
          err.status >= 500
        )
      ) {
        setUncertain(true);

        setError(
          "The assignment result could not be confirmed. Close this dialog and refresh before retrying.",
        );
      } else {
        setError(errorMessage(err));
      }
    } finally {
      locked.current = false;
      setSaving(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="assignment-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      className="m-auto max-h-[90vh] w-[calc(100%-2rem)] max-w-2xl overflow-y-auto rounded-2xl border border-white/10 bg-[#101827] text-slate-100 shadow-2xl backdrop:bg-black/70"
    >
      <form onSubmit={submit}>
        <div className="flex items-start justify-between border-b border-white/10 p-6">
          <div>
            <h2
              id="assignment-title"
              className="text-xl font-semibold"
            >
              Assign candidate
            </h2>

            <p className="mt-2 text-sm text-slate-400">
              Create a candidate application for
              this job opening.
            </p>
          </div>

          <button
            type="button"
            disabled={saving}
            onClick={close}
            aria-label="Close assignment dialog"
            className="rounded-lg p-2 hover:bg-white/5 disabled:opacity-40"
          >
            <X size={20} />
          </button>
        </div>

        <div className="space-y-5 p-6">
          <div className="rounded-xl border border-cyan-300/10 bg-cyan-300/5 p-4">
            <p className="text-xs text-slate-400">
              Selected job
            </p>

            <p className="mt-1 font-semibold">
              {job.title}
            </p>

            <p className="mt-1 text-xs text-slate-400">
              {job.department ?? "No department"}
              {" | "}
              {job.location ?? "No location"}
              {" | "}
              {job.status}
            </p>
          </div>

          <fieldset
            disabled={saving || uncertain}
            className="space-y-4"
          >
            <div>
              <label
                htmlFor="candidate-search"
                className="text-sm font-medium"
              >
                Search candidates
              </label>

              <div className="mt-2 flex gap-2">
                <input
                  id="candidate-search"
                  value={search}
                  onChange={(event) =>
                    setSearch(event.target.value)
                  }
                  placeholder="Name or email"
                  className="min-w-0 flex-1 rounded-xl border border-white/10 bg-[#0c1420] px-4 py-3 text-sm outline-none focus:border-cyan-300/50"
                />

                <button
                  type="button"
                  onClick={() => {
                    resetSelection();
                    setPage(1);
                    setQuery(search.trim());
                  }}
                  className="rounded-xl border border-white/10 px-4 text-sm hover:bg-white/5"
                >
                  Search
                </button>

                <button
                  type="button"
                  onClick={() => {
                    resetSelection();
                    setSearch("");
                    setQuery("");
                    setPage(1);
                  }}
                  className="rounded-xl border border-white/10 px-3 text-sm hover:bg-white/5"
                >
                  Clear
                </button>
              </div>
            </div>

            <div>
              <label
                htmlFor="assignment-candidate"
                className="text-sm font-medium"
              >
                Select candidate
              </label>

              <select
                id="assignment-candidate"
                value={candidateId}
                disabled={
                  loading ||
                  !data?.items.length
                }
                onChange={(event) => {
                  setCandidateId(
                    event.target.value,
                  );
                  setConfirmed(false);
                  setError("");
                }}
                className="mt-2 w-full rounded-xl border border-white/10 bg-[#0c1420] px-4 py-3 text-sm outline-none"
              >
                <option value="">
                  {loading
                    ? "Loading candidates..."
                    : "Choose a candidate"}
                </option>

                {data?.items.map(
                  (candidate) => (
                    <option
                      key={candidate.id}
                      value={candidate.id}
                    >
                      {candidate.name}
                      {" | "}
                      {candidate.email}
                    </option>
                  ),
                )}
              </select>

              {!loading && result.error && (
                <p
                  role="alert"
                  className="mt-2 text-sm text-red-300"
                >
                  {result.error}
                </p>
              )}

              {data?.total === 0 && (
                <p className="mt-2 text-sm text-slate-400">
                  No matching candidates found.
                </p>
              )}
            </div>

            {data && (
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>
                  {data.total} candidates | Page{" "}
                  {page} of {lastPage}
                </span>

                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => {
                      resetSelection();
                      setPage(page - 1);
                    }}
                    className="rounded-lg border border-white/10 px-3 py-2 disabled:opacity-30"
                  >
                    Previous
                  </button>

                  <button
                    type="button"
                    disabled={page >= lastPage}
                    onClick={() => {
                      resetSelection();
                      setPage(page + 1);
                    }}
                    className="rounded-lg border border-white/10 px-3 py-2 disabled:opacity-30"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}

            {selectedCandidate && (
              <div className="rounded-xl border border-white/10 p-4">
                <p className="font-medium">
                  {selectedCandidate.name}
                </p>

                <p className="mt-1 text-sm text-slate-400">
                  {selectedCandidate.email}
                </p>

                <p className="mt-3 text-xs text-slate-400">
                  Initial application status:
                  Applied
                </p>
              </div>
            )}

            <div className="rounded-xl border border-amber-400/20 bg-amber-400/5 p-4 text-xs leading-relaxed text-amber-200">
              Creating an application records an
              automation event. Configured
              workflows may process this event
              when background processing is
              enabled.
            </div>

            <label className="flex items-start gap-3 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={confirmed}
                disabled={!selectedCandidate}
                onChange={(event) =>
                  setConfirmed(
                    event.target.checked,
                  )
                }
                className="mt-1 accent-cyan-300"
              />

              I confirm that this candidate
              should be assigned to the
              selected job.
            </label>
          </fieldset>

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-red-400/20 bg-red-400/10 p-4 text-sm text-red-300"
            >
              {error}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-3 border-t border-white/10 p-5">
          <button
            type="button"
            disabled={saving}
            onClick={close}
            className="rounded-xl border border-white/10 px-5 py-3 text-sm disabled:opacity-40"
          >
            Cancel
          </button>

          <button
            type="submit"
            disabled={
              saving ||
              uncertain ||
              !selectedCandidate ||
              !confirmed
            }
            className="flex items-center gap-2 rounded-xl bg-cyan-300 px-5 py-3 text-sm font-semibold text-[#07111c] hover:bg-cyan-200 disabled:opacity-40"
          >
            <UserPlus size={17} />

            {saving
              ? "Assigning..."
              : "Assign candidate"}
          </button>
        </div>
      </form>
    </dialog>
  );
}