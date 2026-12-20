"use client";

import { useEffect, useRef, useState } from "react";
import {
  Mic,
  Square,
  Volume2,
  CheckCircle2,
  ShieldCheck,
} from "lucide-react";

import {
  candidateSession,
  candidateConsent,
  candidateAnswer,
  candidateTranscribe,
  type VoiceState,
} from "@/lib/voice-interviews";

import {
  startVoiceRecording,
  type VoiceRecorder,
} from "@/lib/voice-recorder";

const button =
  "rounded-lg border border-white/10 px-4 py-3 text-sm hover:bg-white/5 disabled:opacity-40";

const primary =
  "rounded-lg bg-cyan-300 px-5 py-3 text-sm font-semibold text-slate-950 disabled:opacity-40";

const field =
  "w-full rounded-lg border border-white/10 bg-[#090e18] p-3 text-sm outline-none focus:border-cyan-400/50";

function describeError(err: unknown) {
  return err instanceof Error
    ? err.message
    : "Something went wrong. Please try again.";
}

export default function VoiceInterviewPage() {
  const [token, setToken] = useState("");
  const [accessCode, setAccessCode] = useState("");
  const [session, setSession] = useState<VoiceState | null>(null);
  const [answer, setAnswer] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [audio, setAudio] = useState<Blob | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const recorder = useRef<VoiceRecorder | null>(null);
  const mounted = useRef(false);
  const lock = useRef(false);

  const retry = useRef<{
    payload: string;
    id: string;
  } | null>(null);

  const invitationRequest = useRef<{
    code: string;
    promise: Promise<VoiceState>;
  } | null>(null);

  useEffect(() => {
    mounted.current = true;

    let active = true;

    async function loadInvitation() {
      let pending = invitationRequest.current;

      if (!pending) {
        const fragment = window.location.hash.slice(1);

        if (!fragment) return;

        let code = "";

        try {
          code = decodeURIComponent(fragment);
        } catch {
          window.history.replaceState(
            window.history.state,
            "",
            window.location.pathname + window.location.search,
          );

          setError("Invalid candidate invitation.");
          return;
        }

        window.history.replaceState(
          window.history.state,
          "",
          window.location.pathname + window.location.search,
        );

        if (!/^[A-Za-z0-9_-]{32,128}$/.test(code)) {
          setError("Invalid candidate invitation.");
          return;
        }

        pending = {
          code,
          promise: candidateSession(code),
        };

        invitationRequest.current = pending;
      }

      lock.current = true;
      setBusy(true);
      setError("");

      try {
        const data = await pending.promise;

        if (!active) return;

        setToken(pending.code);
        setAccessCode("");
        setSession(data);
      } catch (err) {
        if (active) {
          setError(describeError(err));
        }
      } finally {
        if (active) {
          invitationRequest.current = null;
          lock.current = false;
          setBusy(false);
        }
      }
    }

    void loadInvitation();

    return () => {
      active = false;
      mounted.current = false;
      recorder.current?.cancel();
      recorder.current = null;
      window.speechSynthesis?.cancel();
    };
  }, []);

  async function run(task: () => Promise<void>) {
    if (lock.current) return;

    lock.current = true;
    setBusy(true);
    setError("");
    setMessage("");

    try {
      await task();
    } catch (err) {
      if (mounted.current) setError(describeError(err));
    } finally {
      lock.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  function connect() {
    void run(async () => {
      const code = accessCode.trim();

      if (!/^[A-Za-z0-9_-]{32,128}$/.test(code)) {
        throw new Error("Enter a valid private candidate access code.");
      }

      const data = await candidateSession(code);

      setToken(code);
      setAccessCode("");
      setSession(data);
    });
  }

  function acceptConsent() {
    if (!consent) return;

    void run(async () => {
      setSession(await candidateConsent(token));
    });
  }

  function speakQuestion() {
    if (!session?.question || recording || busy) return;

    const synthesis = window.speechSynthesis;

    if (!synthesis) {
      setMessage("Question playback is not available in this browser.");
      return;
    }

    const voice = synthesis.getVoices().find(
      item => item.localService && item.lang.toLowerCase().startsWith("en"),
    );

    if (!voice) {
      setMessage("No local English voice is available. Please read the question.");
      return;
    }

    synthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(session.question);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = 0.95;

    synthesis.speak(utterance);
  }

  function startRecording() {
    void run(async () => {
      window.speechSynthesis?.cancel();
      setAudio(null);

      const instance = await startVoiceRecording({
        onAutoStop(blob) {
          if (!mounted.current) return;

          recorder.current = null;
          setRecording(false);
          setAudio(blob);
          setMessage("Recording finished. Transcribe when ready.");
        },

        onError(err) {
          if (!mounted.current) return;

          recorder.current = null;
          setRecording(false);
          setError(err.message);
        },
      });

      if (!mounted.current) {
        instance.cancel();
        return;
      }

      recorder.current = instance;
      setRecording(true);
    });
  }

  function stopRecording() {
    void run(async () => {
      const instance = recorder.current;

      if (!instance) return;

      recorder.current = null;

      try {
        setAudio(await instance.stop());
        setMessage("Recording finished. Transcribe when ready.");
      } finally {
        setRecording(false);
      }
    });
  }

  function cancelRecording() {
    recorder.current?.cancel();
    recorder.current = null;
    setRecording(false);
    setAudio(null);
    setMessage("Recording discarded.");
  }

  function transcribe() {
    if (!audio || !session) return;

    void run(async () => {
      const result = await candidateTranscribe(token, audio);

      if (
        result.question_index !== session.question_index ||
        !result.confirmation_required
      ) {
        throw new Error("The interview state changed. Refresh your session.");
      }

      setAnswer(result.text);
      setAudio(null);
      setMessage("Review and edit your transcript before confirming.");
    });
  }

  function submitAnswer() {
    if (!session || recording) return;

    void run(async () => {
      const text = answer.trim();

      if (!text || text.length > 12000) {
        throw new Error("Enter an answer between 1 and 12000 characters.");
      }

      const index = session.question_index;

      const payload = JSON.stringify({
        index,
        text,
      });

      if (retry.current?.payload !== payload) {
        retry.current = {
          payload,
          id: crypto.randomUUID(),
        };
      }

      const updated = await candidateAnswer(
        token,
        retry.current.id,
        index,
        text,
      );

      setSession(updated);
      setAnswer("");
      setAudio(null);
      retry.current = null;

      setMessage(
        updated.status === "completed"
          ? "All answers submitted successfully."
          : "Answer confirmed.",
      );
    });
  }

  function refreshSession() {
    if (recording) return;

    void run(async () => {
      const updated = await candidateSession(token);

      if (
        updated.question_index !== session?.question_index ||
        updated.status !== session?.status
      ) {
        setAnswer("");
        setAudio(null);
        retry.current = null;
      }

      setSession(updated);
    });
  }

  function leaveSession() {
    recorder.current?.cancel();
    recorder.current = null;
    window.speechSynthesis?.cancel();

    setToken("");
    setAccessCode("");
    setSession(null);
    setAnswer("");
    setAudio(null);
    setRecording(false);
    setConsent(false);
    setMessage("");
    setError("");

    retry.current = null;
  }

  const completed = session?.status === "completed";

  const active = session?.status === "active";

  const progress = session?.total_questions
    ? Math.min(
        100,
        session.question_index / session.total_questions * 100,
      )
    : 0;

  return (
    <main className="min-h-screen bg-[#090e18] px-4 py-10 text-slate-100 sm:px-6">
      <div className="mx-auto max-w-2xl space-y-6">
        <header className="flex items-center gap-3">
          <div className="rounded-xl border border-cyan-400/20 bg-cyan-400/10 p-3">
            <Mic size={24} className="text-cyan-300" />
          </div>

          <div>
            <p className="font-semibold">RecruitmentOS</p>
            <p className="text-sm text-slate-400">Candidate interview portal</p>
          </div>
        </header>

        <section className="space-y-6 rounded-2xl border border-white/10 bg-[#101827] p-5 sm:p-8">
          {!session && (
            <>
              <h1 className="text-2xl font-semibold">
                Join your interview
              </h1>

              <p className="text-sm leading-relaxed text-slate-400">
                Open the private invitation provided by your recruiter
                or enter your candidate access code.
              </p>

              <label className="block text-sm">
                Candidate access code
                <input
                  type="password"
                  autoComplete="off"
                  spellCheck={false}
                  value={accessCode}
                  disabled={busy}
                  onChange={event => setAccessCode(event.target.value)}
                  className={`${field} mt-2`}
                />
              </label>

              <button
                type="button"
                className={primary}
                disabled={busy || !accessCode.trim()}
                onClick={connect}
              >
                {busy ? "Connecting..." : "Join interview"}
              </button>
            </>
          )}

          {session?.consent_required && (
            <>
              <div className="flex items-center gap-3">
                <ShieldCheck size={26} className="text-cyan-300" />
                <h1 className="text-xl font-semibold">
                  Before you begin
                </h1>
              </div>

              <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-300">
                {session.privacy_notice}
              </p>

              <div className="rounded-xl bg-[#090e18] p-4 text-sm leading-relaxed text-slate-400">
                You can type your answers instead of using a microphone.
                Review every transcript before submitting it.
                Your recruiter will review the confirmed answers.
              </div>

              <label className="flex items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={consent}
                  disabled={busy}
                  onChange={event => setConsent(event.target.checked)}
                  className="mt-1 accent-cyan-300"
                />

                <span>
                  I have read the notice and agree to participate.
                </span>
              </label>

              <button
                type="button"
                className={primary}
                disabled={!consent || busy}
                onClick={acceptConsent}
              >
                Agree and begin
              </button>

              <button
                type="button"
                className={`${button} ml-2`}
                disabled={busy}
                onClick={leaveSession}
              >
                Decline and leave
              </button>
            </>
          )}

          {active && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm text-cyan-300">
                  Question {session.question_index + 1} of {session.total_questions}
                </p>

                <p className="text-xs text-slate-400">
                  {Math.round(progress)}% completed
                </p>
              </div>

              <div className="h-2 overflow-hidden rounded-full bg-white/10">
                <div
                  className="h-full rounded-full bg-cyan-300"
                  style={{ width: `${progress}%` }}
                />
              </div>

              <h1 className="whitespace-pre-wrap break-words text-xl font-semibold leading-relaxed sm:text-2xl">
                {session.question}
              </h1>

              <button
                type="button"
                className={button}
                disabled={busy || recording}
                onClick={speakQuestion}
              >
                <Volume2 size={16} className="mr-2 inline" />
                Read question aloud
              </button>

              <div className="space-y-4 rounded-xl border border-white/10 bg-[#090e18] p-5">
                <div className="flex flex-col items-center gap-3">
                  <button
                    type="button"
                    aria-label={recording ? "Stop recording" : "Start recording"}
                    disabled={busy}
                    onClick={recording ? stopRecording : startRecording}
                    className={`flex h-16 w-16 items-center justify-center rounded-full disabled:opacity-40 ${
                      recording
                        ? "animate-pulse bg-red-500 text-white"
                        : "bg-cyan-300 text-slate-950"
                    }`}
                  >
                    {recording ? <Square size={23} /> : <Mic size={26} />}
                  </button>

                  <p role="status" className="text-sm text-slate-300">
                    {recording ? "Recording your answer..." : "Record your answer"}
                  </p>

                  <p className="text-xs text-slate-500">
                    Maximum 59 seconds per recording
                  </p>

                  {recording && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={cancelRecording}
                      className={button}
                    >
                      Cancel recording
                    </button>
                  )}
                </div>

                {audio && !recording && (
                  <div className="flex flex-wrap justify-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={transcribe}
                      className={primary}
                    >
                      Transcribe recording
                    </button>

                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setAudio(null)}
                      className={button}
                    >
                      Discard recording
                    </button>
                  </div>
                )}
              </div>

              <label className="block text-sm text-slate-300">
                Your answer / transcript
                <textarea
                  rows={7}
                  maxLength={12000}
                  value={answer}
                  disabled={busy || recording}
                  onChange={event => setAnswer(event.target.value)}
                  placeholder="Type your answer or review your voice transcript here..."
                  className={`${field} mt-2`}
                />
              </label>

              <p className="text-right text-xs text-slate-500">
                {answer.length} / 12000
              </p>

              <button
                type="button"
                disabled={busy || recording || !answer.trim()}
                onClick={submitAnswer}
                className={`${primary} w-full`}
              >
                {session.question_index + 1 === session.total_questions
                  ? "Confirm final answer"
                  : "Confirm answer and continue"}
              </button>
            </>
          )}

          {completed && (
            <div className="space-y-4 py-8 text-center">
              <CheckCircle2
                size={58}
                className="mx-auto text-emerald-400"
              />

              <h1 className="text-2xl font-semibold">
                Interview completed
              </h1>

              <p className="text-sm leading-relaxed text-slate-400">
                Your confirmed answers have been submitted.
                Your recruiter will review them.
                This does not represent a hiring decision.
              </p>

              <button
                type="button"
                className={button}
                onClick={leaveSession}
              >
                Close session
              </button>
            </div>
          )}

          {session && !completed && (
            <div className="flex flex-wrap gap-2 border-t border-white/10 pt-4">
              <button
                type="button"
                disabled={busy || recording}
                onClick={refreshSession}
                className={button}
              >
                Refresh session
              </button>

              <button
                type="button"
                disabled={busy}
                onClick={leaveSession}
                className={button}
              >
                Leave interview
              </button>
            </div>
          )}

          {busy && (
            <p role="status" className="text-sm text-cyan-300">
              Processing your request. Please wait...
            </p>
          )}

          {message && (
            <p role="status" className="text-sm text-cyan-300">
              {message}
            </p>
          )}

          {error && (
            <p role="alert" className="rounded-lg bg-red-400/10 p-3 text-sm text-red-300">
              {error}
            </p>
          )}
        </section>

        <footer className="text-center text-xs text-slate-500">
          RecruitmentOS | Private candidate interview
        </footer>
      </div>
    </main>
  );
}

