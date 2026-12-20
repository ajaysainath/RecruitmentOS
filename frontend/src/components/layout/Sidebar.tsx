"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogOut, Sparkles } from "lucide-react";
import { BRAND } from "@/lib/config";
import { useAuth } from "@/lib/auth-context";
import { isActive, NAV_ITEMS, SETTINGS_ITEM, type NavItem } from "@/lib/navigation";

function NavLink({ item, onClick }: { item: NavItem; onClick: () => void }) {
  const pathname = usePathname();
  const active = isActive(pathname, item.href);
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm transition ${
        active
          ? "bg-cyan-400/10 font-medium text-cyan-300 ring-1 ring-cyan-300/10"
          : "text-slate-400 hover:bg-white/[0.04] hover:text-white"
      }`}
    >
      <Icon size={18} />
      {item.label}
    </Link>
  );
}

function UserCard() {
  const { user, logout } = useAuth();
  const name = user?.name ?? "";
  const role = user?.memberships[0]?.role ?? "member";

  return (
    <div className="flex items-center gap-3 border-t border-white/[0.07] pt-5">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-300 to-blue-500 text-sm font-bold uppercase text-slate-950">
        {name.charAt(0) || "?"}
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{name}</p>
        <p className="text-xs capitalize text-slate-500">Workspace {role}</p>
      </div>
      <button
        onClick={() => void logout()}
        aria-label="Sign out"
        title="Sign out"
        className="rounded-lg p-2 text-slate-500 transition hover:bg-white/[0.06] hover:text-white"
      >
        <LogOut size={17} />
      </button>
    </div>
  );
}

export function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <aside
      className={`fixed inset-y-0 left-0 z-30 flex w-64 flex-col border-r border-white/[0.07] bg-[#0d1422] px-5 py-6 overflow-y-auto transition-transform lg:sticky lg:top-0 lg:h-screen lg:shrink-0 lg:translate-x-0 ${
        open ? "translate-x-0" : "-translate-x-full"
      }`}
    >
      <div className="mb-10 flex items-center gap-3 px-1">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-cyan-400/10 text-cyan-300 ring-1 ring-cyan-300/20">
          <Sparkles size={21} />
        </div>
        <div>
          <p className="text-lg font-semibold tracking-tight">
            {BRAND.name}
            <span className="text-cyan-300">{BRAND.accent}</span>
          </p>
          <p className="text-[11px] tracking-wide text-slate-500">{BRAND.tagline}</p>
        </div>
      </div>

      <p className="mb-3 px-3 text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-500">
        Workspace
      </p>
      <nav className="space-y-1">
        {NAV_ITEMS.map((item) => (
          <NavLink key={item.href} item={item} onClick={onClose} />
        ))}
      </nav>

      <div className="mt-auto space-y-5">
        <NavLink item={SETTINGS_ITEM} onClick={onClose} />
        <UserCard />
      </div>
    </aside>
  );
}