
"use client";

import { useRef, useState } from "react";
import { LoaderCircle, ShieldCheck, X } from "lucide-react";

import {
  updateJob,
  type Job,
  type ScreeningRules,
} from "@/lib/jobs";

import { ApiError } from "@/lib/api";
import { errorMessage } from "@/lib/errors";

type Props = {
  job: Job;
  onClose: () => void;
  onSaved: () => void;
};

const INPUT_STYLE =
  "w-full rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-3 text-sm text-slate-100 outline-none transition focus:border-cyan-300/50 disabled:opacity-50";

function parseList(value: string): string[] {
  const items = value
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);

  const unique = new Map<string, string>();

  for (const item of items) {
    const key = item.toLowerCase();

    if (!unique.has(key)) {
      unique.set(key, item);
    }
  }

  return Array.from(unique.values());
}

function validateList(
  items: string[],
  label: string,
) {
  if (items.length > 30) {
    throw new Error(
      `${label} cannot contain more than 30 entries.`,
    );
  }

  if (items.some((item) => item.length > 150)) {
    throw new Error(
      `${label} entries cannot exceed 150 characters.`,
    );
  }
}

function ListField({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  const count = parseList(value).length;

  return (
    <label className="block">
      <span className="mb-2 block text-sm font-medium">
        {label}
      </span>

      <textarea
        rows={3}
        value={value}
        onChange={(event) =>
          onChange(event.target.value)
        }
        placeholder={placeholder}
        className={`${INPUT_STYLE} resize-y`}
      />

      <span className="mt-1 flex justify-between text-xs text-slate-500">
        <span>One entry per line</span>

        <span
          className={
            count > 30 ? "text-red-400" : ""
          }
        >
          {count}/30
        </span>
      </span>
    </label>
  );
}

export function ScreeningRulesDialog({
  job,
  onClose,
  onSaved,
}: Props) {
  const rules = job.screening_rules;

  const [skills, setSkills] = useState(
    rules?.required_skills?.join("\n") ?? "",
  );

  const [qualifications, setQualifications] =
    useState(
      rules?.accepted_qualifications?.join("\n") ??
        "",
    );

  const [locations, setLocations] = useState(
    rules?.eligible_locations?.join("\n") ?? "",
  );

  const [minimum, setMinimum] = useState(
    String(rules?.minimum_experience ?? 0),
  );

  const [maximum, setMaximum] = useState(
    rules?.maximum_experience == null
      ? ""
      : String(rules.maximum_experience),
  );

  const [saving, setSaving] = useState(false);
  const [uncertain, setUncertain] = useState(false);

  const [error, setError] =
    useState<string | null>(null);

  const locked = useRef(false);

  async function handleSubmit(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (locked.current || uncertain) return;

    setError(null);

    let payload: ScreeningRules;

    try {
      const requiredSkills = parseList(skills);

      const acceptedQualifications =
        parseList(qualifications);

      const eligibleLocations =
        parseList(locations);

      validateList(requiredSkills, "Required skills");

      validateList(
        acceptedQualifications,
        "Accepted qualifications",
      );

      validateList(
        eligibleLocations,
        "Eligible locations",
      );

      const min = Number(minimum);

      const max =
        maximum.trim() === ""
          ? null
          : Number(maximum);

      if (
        minimum.trim() === "" ||
        !Number.isFinite(min) ||
        min < 0 ||
        min > 60
      ) {
        throw new Error(
          "Minimum experience must be between 0 and 60 years.",
        );
      }

      if (
        max !== null &&
        (!Number.isFinite(max) ||
          max < 0 ||
          max > 60)
      ) {
        throw new Error(
          "Maximum experience must be between 0 and 60 years.",
        );
      }

      if (max !== null && max < min) {
        throw new Error(
          "Maximum experience cannot be lower than minimum experience.",
        );
      }

      payload = {
        required_skills: requiredSkills,
        minimum_experience: min,
        maximum_experience: max,
        accepted_qualifications:
          acceptedQualifications,
        eligible_locations: eligibleLocations,
      };
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Invalid screening criteria.",
      );

      return;
    }

    locked.current = true;
    setSaving(true);

    try {
      await updateJob(job.id, {
        screening_rules: payload,
      });
    } catch (err: unknown) {
      if (
        !(err instanceof ApiError) ||
        err.status === 0 ||
        err.status === 401 ||
        err.status >= 500
      ) {
        setUncertain(true);

        setError(
          "The save could not be confirmed. Close this form and refresh the jobs list before trying again.",
        );
      } else {
        setError(errorMessage(err));
      }

      return;
    } finally {
      locked.current = false;
      setSaving(false);
    }

    onSaved();
  }

  return (
    <dialog
      ref={(element) => {
        if (element && !element.open) {
          element.showModal();
        }
      }}
      onCancel={(event) => {
        event.preventDefault();

        if (!locked.current) {
          onClose();
        }
      }}
      aria-labelledby="screening-rules-title"
      className="m-auto max-h-[90vh] w-[calc(100%-2rem)] max-w-2xl overflow-y-auto rounded-2xl border border-white/10 bg-[#101827] p-6 text-slate-100 shadow-2xl backdrop:bg-black/60"
    >
      <div className="mb-6 flex items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="rounded-xl bg-cyan-300/10 p-3 text-cyan-300">
            <ShieldCheck size={22} />
          </div>

          <div>
            <h2
              id="screening-rules-title"
              className="text-xl font-semibold"
            >
              Screening criteria
            </h2>

            <p className="mt-1 text-sm text-slate-400">
              {job.title}
            </p>
          </div>
        </div>

        <button
          type="button"
          disabled={saving}
          onClick={onClose}
          aria-label="Close"
          className="rounded-lg p-2 text-slate-400 hover:bg-white/5 disabled:opacity-40"
        >
          <X size={19} />
        </button>
      </div>

      <form
        onSubmit={handleSubmit}
        className="space-y-5"
      >
        <fieldset
          disabled={saving || uncertain}
          className="space-y-5"
        >
          <ListField
            label="Required skills"
            value={skills}
            onChange={setSkills}
            placeholder={"Python\nMachine Learning\nSQL"}
          />

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block">
              <span className="mb-2 block text-sm font-medium">
                Minimum experience (years)
              </span>

              <input
                type="number"
                required
                min={0}
                max={60}
                step="any"
                value={minimum}
                onChange={(event) =>
                  setMinimum(event.target.value)
                }
                className={INPUT_STYLE}
              />
            </label>

            <label className="block">
              <span className="mb-2 block text-sm font-medium">
                Maximum experience (years)
              </span>

              <input
                type="number"
                min={0}
                max={60}
                step="any"
                value={maximum}
                onChange={(event) =>
                  setMaximum(event.target.value)
                }
                placeholder="No maximum"
                className={INPUT_STYLE}
              />
            </label>
          </div>

          <ListField
            label="Accepted qualifications"
            value={qualifications}
            onChange={setQualifications}
            placeholder={"B.Tech\nB.E.\nM.Tech"}
          />

          <ListField
            label="Eligible locations"
            value={locations}
            onChange={setLocations}
            placeholder={"Hyderabad\nBengaluru"}
          />
        </fieldset>

        <div className="rounded-xl border border-cyan-300/10 bg-cyan-300/5 p-4 text-xs leading-6 text-cyan-200">
          These criteria define screening requirements.
          Saving them does not run screening, shortlist
          candidates or send recruitment emails.
          Missing candidate information requires review.
          Empty lists mean no restriction for that field.
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-400/20 bg-red-400/10 p-3 text-sm text-red-300"
          >
            {error}
          </div>
        )}

        <div className="flex justify-end gap-3 border-t border-white/[0.07] pt-5">
          <button
            type="button"
            disabled={saving}
            onClick={onClose}
            className="rounded-xl border border-white/10 px-4 py-2.5 text-sm hover:bg-white/5 disabled:opacity-40"
          >
            {uncertain ? "Close" : "Cancel"}
          </button>

          <button
            type="submit"
            disabled={saving || uncertain}
            className="flex items-center gap-2 rounded-xl bg-cyan-300 px-5 py-2.5 text-sm font-semibold text-[#07111c] hover:bg-cyan-200 disabled:opacity-40"
          >
            {saving && (
              <LoaderCircle
                size={16}
                className="animate-spin"
              />
            )}

            {saving
              ? "Saving..."
              : "Save screening criteria"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
