"use client";

import { ArrowRight } from "lucide-react";

import { TenantLink as Link } from "@/components/common/tenant-link";
import { HomeCharts } from "@/components/home/home-charts";
import { TimelineCard } from "@/components/home/timeline-card";
import { DemoCard } from "@/components/home/demo-card";
import { HubHeader } from "./hub-header";
import { ReadinessGauge } from "./readiness-gauge";
import { TodayTasks } from "./today-tasks";
import { PriorityAlerts } from "./priority-alerts";
import { CertWorkflow } from "./cert-workflow";
import { QuickActions } from "./quick-actions";
import { KpiCards } from "./kpi-cards";
import { RecentAlerts } from "./recent-alerts";

function SectionHead({ title, href, cta }: { title: string; href?: string; cta?: string }) {
  return (
    <div className="mb-3 flex items-center justify-between">
      <span className="text-[12px] font-bold uppercase tracking-[.06em] text-slate-500">{title}</span>
      {href && (
        <Link href={href} className="text-[11.5px] font-semibold text-blue hover:underline">
          {cta ?? "전체 보기"} →
        </Link>
      )}
    </div>
  );
}

/**
 * IEQAS Home hub — the new /dashboard landing for the 교육국제화 인증관리 module.
 * Wired to live endpoints (see each section). Deep links use TenantLink so the
 * tenant slug persists in the URL.
 */
export function IeqasHub() {
  return (
    <>
      <HubHeader />

      <ReadinessGauge />

      <div className="mt-5 grid grid-cols-1 items-start gap-6 xl:grid-cols-[1fr_300px]">
        {/* main column */}
        <div className="min-w-0 space-y-7">
          <section>
            <SectionHead title="오늘 해야 할 업무" href="/dashboard/home" cta="전체 보기" />
            <TodayTasks />
          </section>

          <section>
            <SectionHead title="Priority Alert" href="/dashboard/operations/alertlog" cta="전체 알림" />
            <PriorityAlerts />
          </section>

          <section>
            <SectionHead title="인증 Workflow" />
            <CertWorkflow />
          </section>

          <section>
            <SectionHead title="Quick Action" />
            <QuickActions />
          </section>

          <section>
            <SectionHead title="인증지표 KPI" href="/dashboard/indicators" cta="5개 지표 전체" />
            <KpiCards />
          </section>

          <section>
            <SectionHead title="추이 분석" href="/dashboard/home" cta="대시보드 전체" />
            <HomeCharts />
          </section>
        </div>

        {/* right rail */}
        <aside className="flex flex-col gap-4">
          <RecentAlerts />
          <TimelineCard />
          <Link
            href="/dashboard/home"
            className="flex items-center justify-center gap-2 rounded-xl bg-blue py-3 text-[13px] font-bold text-white transition hover:brightness-110"
          >
            인증관리 대시보드 <ArrowRight className="size-4" />
          </Link>
          <DemoCard />
        </aside>
      </div>
    </>
  );
}
