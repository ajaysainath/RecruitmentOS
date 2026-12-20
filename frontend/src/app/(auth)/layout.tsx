import { GuestGate } from "@/components/auth/GuestGate";

// These pages depend on the signed-in state (read in the browser), so Next.js
// cannot pre-validate instant navigation for them.
export const instant = false;

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return <GuestGate>{children}</GuestGate>;
}