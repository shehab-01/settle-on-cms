"use client";

import { PageHeader } from "@/components/common/page-header";
import { AlertStats } from "@/components/common/alert-stats";
import { SendHistory } from "@/components/common/send-history";
import { LangAlertForm } from "@/components/language/lang-alert-form";
import { headcount, useAlertTargets } from "@/lib/api/targets";

export default function Page() {
  const lang = useAlertTargets()?.lang;
  const n = (v: number | undefined) => (v === undefined ? "–" : v);
  return (
    <>
      <PageHeader
        title="한국어 능력 — 알림 발송"
        subtitle="언어능력 기준 미충족 학생 (소명 후) 대상 TOPIK 취득 촉구 알림"
        breadcrumb={["공인언어능력", "알림 발송"]}
      />

      <AlertStats
        items={[
          { num: n(lang?.no_score), label: "인정 성적 없음" },
          { num: n(lang?.below), label: "기준 미달 성적" },
          { num: n(lang?.new), label: "신입 미충족" },
          { num: n(lang?.total), label: "발송 대상", accent: true },
        ]}
      />

      <LangAlertForm
        targets={[
          `미충족 전체 ${headcount(lang?.total)}`,
          `인정 성적 없음 ${headcount(lang?.no_score)}`,
          `기준 미달 성적 ${headcount(lang?.below)}`,
          `신입 미충족 ${headcount(lang?.new)}`,
          `재학 미충족 ${headcount(lang?.enrolled)}`,
        ]}
      />

      <SendHistory />
    </>
  );
}
