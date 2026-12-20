import { notFound } from "next/navigation";
import { ComingSoon } from "@/components/ComingSoon";
import { ALL_NAV } from "@/lib/navigation";

const IMPLEMENTED_ROUTES = new Set([
  "/",
  "/candidates",
  "/jobs",
  "/applications",
  "/interviews",
  "/workflows",
  "/templates",
  "/campaigns",
  "/delivery",
  "/analytics",
  "/settings",
]);

const SECTIONS = ALL_NAV.filter(
  (item) => !IMPLEMENTED_ROUTES.has(item.href),
);

export function generateStaticParams() {
  return SECTIONS.map((item) => ({
    section: item.href.slice(1),
  }));
}

export default async function SectionPage({
  params,
}: {
  params: Promise<{ section: string }>;
}) {
  const { section } = await params;

  const item = SECTIONS.find(
    (entry) => entry.href === `/${section}`,
  );

  if (!item) notFound();

  return <ComingSoon title={item.label} />;
}