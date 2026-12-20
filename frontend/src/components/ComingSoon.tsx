import Link from "next/link";
import { Sparkles } from "lucide-react";

export function ComingSoon({ title }: { title: string }) {
  return (
    <div className="flex min-h-[65vh] flex-col items-center justify-center text-center">
      <div className="mb-5 flex h-16 w-16 items-center justify-center rounded-2xl border border-cyan-300/20 bg-cyan-300/10 text-cyan-300">
        <Sparkles size={28} />
      </div>
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="mt-3 max-w-md text-sm leading-6 text-slate-400">
        This module is on the roadmap and will be connected to the backend in an upcoming phase.
      </p>
      <Link
        href="/"
        className="mt-6 rounded-xl border border-white/10 px-4 py-2.5 text-sm text-slate-300 transition hover:bg-white/5"
      >
        Back to overview
      </Link>
    </div>
  );
}
