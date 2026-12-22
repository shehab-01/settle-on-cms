"use client";

import { PageHeader } from "@/components/common/page-header";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { SendHistory } from "@/components/common/send-history";
import { headcount, useAlertTargets } from "@/lib/api/targets";

export default function Page() {
  const unfinished = useAlertTargets()?.law_unfinished;
  return (
    <>
      <PageHeader title="한국법령교육 미이수 알림" breadcrumb={["한국법령이수율", "알림 발송"]} />

      <AlertSendForm
        cardTitle="법령교육 이수 촉구 안내"
        targets={[`미이수 전체 ${headcount(unfinished)}`]}
        secondaryLabel="발송 채널"
        secondaryOptions={[
          { label: "이메일", value: "email" },
          { label: "이메일 + SMS", value: "email_sms" },
        ]}
        emergencyValue={null}
        defaultSubject="[{대학명} 국제처] 한국법령 이해교육 이수 안내"
        defaultContent={`안녕하세요. 귀하는 아직 한국법령 이해교육을 이수하지 않았습니다.
연 1회 이상 이수가 인증 유지 필수 요건이오니 기한 내 참여 바랍니다.
참여 방법: 국제처 홈페이지 공지사항 참조`}
        sendLabel="발송하기"
      />

      <SendHistory />
    </>
  );
}
