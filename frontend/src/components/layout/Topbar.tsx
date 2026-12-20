"use client";

import { usePathname } from "next/navigation";
import { Bell, Menu, Search } from "lucide-react";
import { ALL_NAV, isActive } from "@/lib/navigation";

export function Topbar({ onMenuClick }: { onMenuClick: () => void }) {
  const pathname = usePathname();
  const title = ALL_NAV.find((i) => isActive(pathname, i.href))?.label ?? "Workspace";

  return (
    <header className="sticky top-0 z-10 flex h-[76px] items-center justify-between border-b border-white/[0.07] bg-[#090e18]/90 px-5 backdrop-blur-xl sm:px-8">
      <div className="flex items-center gap-3">
        <button
          onClick={onMenuClick}
          aria-label="Open menu"
          className="rounded-lg p-2 text-slate-400 hover:bg-white/5 lg:hidden"
        >
          <Menu size={20} />
        </button>
        <div>
          <p className="text-sm text-slate-400">Workspace /</p>
          <h2 className="text-sm font-semibold">{title}</h2>
        </div>
      </div>

      <div className="flex items-center gap-3 sm:gap-5">
        <div className="hidden items-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2 md:flex">
          <Search size={15} className="text-slate-500" />
          <span className="text-xs text-slate-500">Search anything...</span>
        </div>
        <button
          aria-label="Notifications"
          className="relative rounded-xl border border-white/[0.08] p-2.5 text-slate-400 hover:bg-white/[0.05]"
        >
          <Bell size={17} />
          <span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-cyan-300" />
        </button>
      </div>
    </header>
  );
}
