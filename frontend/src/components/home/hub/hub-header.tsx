"use client";

import { PageHeader } from "@/components/common/page-header";
import { Pill } from "@/components/common/pill";
import { useAuthStore } from "@/stores/auth-store";
import { useHomeSummary } from "@/lib/api/home";

/** Hub page header — tenant + eval year + live certification pill. */
export function HubHeader() {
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
      title="교육국제화 인증관리"
      subtitle={subtitle}
      right={
        <Pill tone={live?.certified ? "green" : "amber"}>
          {live?.certified ? "인증유지대학" : "인증관리 중"}
        </Pill>
      }
    />
  );
}
