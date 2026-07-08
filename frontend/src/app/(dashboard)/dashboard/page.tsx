import { PageHeader } from "@/components/common/page-header";
import { Pill } from "@/components/common/pill";
import { CollapsibleSection } from "@/components/common/collapsible-section";
import { StatusRow } from "@/components/home/status-row";
import { ReadinessCard } from "@/components/home/readiness-card";
import { TodoGrid } from "@/components/home/todo-grid";
import { RiskCards } from "@/components/home/risk-cards";
import { HomeCharts } from "@/components/home/home-charts";
import { DemoCard } from "@/components/home/demo-card";
import { TimelineCard } from "@/components/home/timeline-card";

export default function HomePage() {
  return (
    <>
      <PageHeader
        title="홈"
        subtitle="강서대학교 · 2026년 평가 기준 · Phase 1-A"
        right={<Pill tone="green">인증유지대학</Pill>}
      />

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
