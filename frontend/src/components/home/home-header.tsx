"use client";

import { PageHeader } from "@/components/common/page-header";
import { Pill } from "@/components/common/pill";
import { useAuthStore } from "@/stores/auth-store";
import { TRACK_PILL } from "@/components/ieqas/format";
import { useOwnVerdict } from "@/components/ieqas/use-verdict";

/**
 * Tenant-aware home header: the signed-in tenant (from /auth/me via the auth store), the evaluation year and
 * the school's track (v2.3 verdict).
 */
export function HomeHeader({ title = "홈" }: { title?: string }) {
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
      title={title}
      subtitle={subtitle}
      right={
        pill ? <Pill tone={pill.tone}>{pill.text}</Pill> : null
      }
    />
  );
}
