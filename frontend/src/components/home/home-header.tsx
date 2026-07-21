"use client";

import { PageHeader } from "@/components/common/page-header";
import { Pill } from "@/components/common/pill";
import { useAuthStore } from "@/stores/auth-store";
import { useHomeSummary } from "@/lib/api/home";

/**
 * Tenant-aware home header — replaces the previously hardcoded "강서대학교 …"
 * subtitle with the signed-in tenant (from /auth/me via the auth store) and the
 * real eval year from /home/summary.
 */
export function HomeHeader({ title = "홈" }: { title?: string }) {
  const tenantName = useAuthStore((s) => s.tenantName);
  const live = useHomeSummary();

  const subtitle = [
    tenantName ?? "대학",
    live?.eval_year ? `${live.eval_year}년 평가 기준` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <PageHeader
      title={title}
      subtitle={subtitle}
      right={
        <Pill tone={live?.certified ? "green" : "amber"}>
          {live?.certified ? "인증유지대학" : "인증관리 중"}
        </Pill>
      }
    />
  );
}
