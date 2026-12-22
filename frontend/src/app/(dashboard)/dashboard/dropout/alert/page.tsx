"use client";

import { PageHeader } from "@/components/common/page-header";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { SendHistory } from "@/components/common/send-history";
import { headcount, useAlertTargets } from "@/lib/api/targets";

export default function Page() {
  const risk = useAlertTargets()?.dropout_risk;
  return (
    <>
      <PageHeader title="중도탈락 예방 알림 발송" breadcrumb={["중도탈락률", "알림 발송"]} />

      <AlertSendForm
        cardTitle="중도탈락 예방 상담 안내"
        targets={[
          `고위험군 ${headcount(risk?.high)}`,
          `중위험군 ${headcount(risk?.mid)}`,
          `관찰필요 ${headcount(risk?.watch)}`,
        ]}
        secondaryLabel="연락 유형"
        secondaryOptions={[
          { label: "학적 상담 예약 안내", value: "counsel" },
          { label: "출석 관리 안내", value: "attendance" },
          { label: "휴학·복학 안내", value: "leave" },
        ]}
        emergencyValue={null}
        defaultSubject="[{대학명} 국제처] 학적 지원 상담 안내 — 이야기를 들려주시겠어요?"
        defaultContent={`안녕하세요! 학업이나 생활에서 어려움을 겪고 계시지는 않으신가요?
{대학명} 국제처에서는 외국인 유학생을 위한 1:1 상담을 운영하고 있습니다.
상담 예약: 국제처 홈페이지 참조`}
        sendLabel="발송하기"
      />

      <SendHistory />
    </>
  );
}
