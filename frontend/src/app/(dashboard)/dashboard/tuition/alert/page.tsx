"use client";

import { PageHeader } from "@/components/common/page-header";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { headcount, useAlertTargets } from "@/lib/api/targets";

export default function Page() {
  const tuition = useAlertTargets()?.tuition;
  return (
    <>
      <PageHeader title="장학금 수혜 한도 안내 알림" breadcrumb={["등록금부담률", "알림 발송"]} />

      <AlertSendForm
        cardTitle="장학금 과다수혜자 안내"
        targets={[
          `실부담률 30% 미만 ${headcount(tuition?.["30"])}`,
          `실부담률 50% 미만 ${headcount(tuition?.["50"])}`,
        ]}
        secondaryLabel="발송 채널"
        secondaryOptions={[
          { label: "이메일", value: "email" },
          { label: "이메일 + SMS", value: "email_sms" },
        ]}
        emergencyValue={null}
        defaultSubject="[{대학명} 국제처] 장학금 수혜 현황 안내"
        defaultContent={`안녕하세요. 귀하의 장학금 수혜 현황을 확인해주시기 바랍니다.
등록금 실부담률이 낮게 산정되는 경우 향후 장학금 지급 기준이 변경될 수 있습니다.
문의: 국제처 장학팀`}
        sendLabel="발송하기"
      />
    </>
  );
}
