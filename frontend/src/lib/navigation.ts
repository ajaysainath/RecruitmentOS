
import {
  Activity,
  BarChart3,
  BriefcaseBusiness,
  CalendarDays,
  ClipboardList,
  FileText,
  GitBranch,
  LayoutDashboard,
  Mail,
  Settings,
  ShieldCheck,
  Users,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
};

export const NAV_ITEMS: NavItem[] = [
  {
    label: "Overview",
    href: "/",
    icon: LayoutDashboard,
  },
  {
    label: "Jobs",
    href: "/jobs",
    icon: BriefcaseBusiness,
  },
  {
    label: "Candidates",
    href: "/candidates",
    icon: Users,
  },
  {
    label: "Applications",
    href: "/applications",
    icon: ClipboardList,
  },
  {
    label: "Screening",
    href: "/screening",
    icon: ShieldCheck,
  },
  {
    label: "Interviews",
    href: "/interviews",
    icon: CalendarDays,
  },
  {
    label: "Workflows",
    href: "/workflows",
    icon: GitBranch,
  },
  {
    label: "Email campaigns",
    href: "/campaigns",
    icon: Mail,
  },
  {
    label: "Templates",
    href: "/templates",
    icon: FileText,
  },
  {
    label: "Delivery monitoring",
    href: "/delivery",
    icon: Activity,
  },
  {
    label: "Analytics",
    href: "/analytics",
    icon: BarChart3,
  },
];

export const SETTINGS_ITEM: NavItem = {
  label: "Settings",
  href: "/settings",
  icon: Settings,
};

export const ALL_NAV: NavItem[] = [
  ...NAV_ITEMS,
  SETTINGS_ITEM,
];

export const isActive = (
  pathname: string,
  href: string,
): boolean => {
  if (href === "/") {
    return pathname === "/";
  }

  return (
    pathname === href ||
    pathname.startsWith(`${href}/`)
  );
};
