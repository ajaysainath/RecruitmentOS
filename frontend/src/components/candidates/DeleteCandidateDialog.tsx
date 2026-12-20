"use client";

import { useState } from "react";
import { Modal } from "@/components/ui/Modal";
import { deleteCandidate, type Candidate } from "@/lib/candidates";
import { errorMessage } from "@/lib/errors";

type Props = {
  candidate: Candidate;
  onClose: () => void;
  onDeleted: () => void;
};

export function DeleteCandidateDialog({ candidate, onClose, onDeleted }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await deleteCandidate(candidate.id);
      onDeleted();
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <Modal title="Delete candidate" onClose={onClose}>
      <p className="text-sm leading-6 text-slate-400">
        Delete <span className="font-medium text-slate-200">{candidate.name}</span>? Their record and status history
        will be permanently removed. This cannot be undone.
      </p>

      {error && (
        <p role="alert" className="mt-4 rounded-lg border border-red-400/20 bg-red-400/10 px-3 py-2 text-xs text-red-300">
          {error}
        </p>
      )}

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          className="rounded-xl border border-white/10 px-4 py-2.5 text-sm text-slate-300 transition hover:bg-white/5"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={() => void confirm()}
          disabled={busy}
          className="rounded-xl bg-rose-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-rose-400 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {busy ? "Deleting..." : "Delete"}
        </button>
      </div>
    </Modal>
  );
}