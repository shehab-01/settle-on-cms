"use client";

import { PageHeader } from "@/components/common/page-header";
import { Pill } from "@/components/common/pill";
import { useAuthStore } from "@/stores/auth-store";
import { TRACK_PILL } from "@/components/ieqas/format";
import { useOwnVerdict } from "@/components/ieqas/use-verdict";

/** Hub page header — tenant + eval year + the school's track (v2.3 verdict). */
export function HubHeader() {
  const tenantName = useAuthStore((s) => s.tenantName);
  const { verdict } = useOwnVerdict();
  const pill = verdict ? TRACK_PILL[verdict.track] : null;

  const subtitle = [
    tenantName ?? "대학",
    verdict?.eval_year ? `${verdict.eval_year}년 평가 기준` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <PageHeader
      title="교육국제화 인증관리"
      subtitle={subtitle}
      right={
        pill ? <Pill tone={pill.tone}>{pill.text}</Pill> : null
      }
    />
  );
}
