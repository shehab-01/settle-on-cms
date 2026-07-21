import { CollapsibleSection } from "@/components/common/collapsible-section";
import { HomeHeader } from "@/components/home/home-header";
import { StatusRow } from "@/components/home/status-row";
import { ReadinessCard } from "@/components/home/readiness-card";
import { TodoGrid } from "@/components/home/todo-grid";
import { RiskCards } from "@/components/home/risk-cards";
import { HomeCharts } from "@/components/home/home-charts";
import { DemoCard } from "@/components/home/demo-card";
import { TimelineCard } from "@/components/home/timeline-card";

/**
 * 인증관리 대시보드 (the original home). Moved here from /dashboard when the new
 * IEQAS hub took over /dashboard. Content is unchanged — the readiness card,
 * todo grid, risk cards, charts and rail all keep sharing the /home/summary
 * in-flight promise with the hub.
 */
export default function DashboardHomePage() {
  return (
    <>
      <HomeHeader />

      <StatusRow />

      <div className="grid grid-cols-1 items-start gap-[18px] lg:grid-cols-[1fr_280px]">
        {/* main column */}
        <div className="min-w-0">
          <CollapsibleSection label="인증 준비도">
            <ReadinessCard />
          </CollapsibleSection>

          <CollapsibleSection label="오늘 해야 할 일">
            <TodoGrid />
          </CollapsibleSection>

          <CollapsibleSection label="오늘의 위험학생 TOP 5" className="mt-4">
            <RiskCards />
          </CollapsibleSection>

          <div className="mt-4">
            <HomeCharts />
          </div>
        </div>

        {/* right rail */}
        <div className="flex flex-col gap-[14px]">
          <DemoCard />
          <TimelineCard />
        </div>
      </div>
    </>
  );
}
