"use client";

import { SectionError } from "@/components/common/section";

/** A page that failed: the menu and the header stay, and only the page's own part says so (WO-H1). */
export default function DashboardError({ reset }: { error: Error; reset: () => void }) {
  return <SectionError onRetry={reset} />;
}
