"use client";

import { PageHeader } from "@/components/common/page-header";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { SendHistory } from "@/components/common/send-history";
import { useAlertTargets } from "@/lib/api/targets";

const NATION_TARGETS = 6;

export default function Page() {
  const nations = useAlertTargets()?.nations;
  const targets = nations
    ? nations.slice(0, NATION_TARGETS).map((n) => `${n.nation} (${n.count}명)`)
    : ["(…)"];
  return (
    <>
      <PageHeader
        title="국적별 맞춤 알림 발송"
        subtitle="재적 학생 수가 많은 국적 순"
        breadcrumb={["국적별 현황", "국적별 알림"]}
      />

      <AlertSendForm
        cardTitle="국적별 다국어 알림"
        targets={targets.length ? targets : ["재적 학생 없음"]}
        secondaryLabel="발송 언어"
        secondaryOptions={[
          { label: "한국어 + 중국어 (자동 번역)", value: "ko_zh" },
          { label: "한국어만", value: "ko" },
          { label: "한국어 + 영어 (자동 번역)", value: "ko_en" },
        ]}
        emergencyValue={null}
        defaultSubject=""
        defaultContent=""
        sendLabel="발송하기"
      />

      <SendHistory />
    </>
  );
}
