"use client";

import { PageHeader } from "@/components/common/page-header";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { SendHistory } from "@/components/common/send-history";
import { headcount, useAlertTargets } from "@/lib/api/targets";

export default function Page() {
  const t = useAlertTargets();
  const visa = t?.visa;
  return (
    <>
      <PageHeader
        title="비자 — 체류 만료 알림 발송"
        breadcrumb={["불법체류율", "알림 발송"]}
      />

      <AlertSendForm
        cardTitle="체류 만료 사전 알림"
        targets={[
          `30일 이내 만료 ${headcount(visa?.d30)}`,
          `31~60일 만료 ${headcount(visa?.d60)}`,
          `61~90일 만료 ${headcount(visa?.d90)}`,
        ]}
        defaultSubject="[긴급] 체류 기간 만료 임박 — 즉시 연장 신청 요망"
        defaultContent={`귀하의 체류 기간이 곧 만료됩니다. 기간 내 연장 신청을 하지 않으면 불법체류자로 분류될 수 있습니다.
서울출입국·외국인청 ☎ 1345 (24시간)`}
        sendVariant="emergency"
        sendLabel="긴급 발송"
      />

      <AlertSendForm
        cardTitle="불법체류 예방 긴급 알림"
        targets={[
          `체류기간 경과 ${headcount(visa?.expired)}`,
          `30일 이내 만료 ${headcount(visa?.d30)}`,
          `불법체류 확인 ${headcount(t?.illegal)}`,
        ]}
        defaultSubject="[긴급] 체류 기간 연장 신청 요망 — 미신청 시 불법체류 처리"
        defaultContent={`귀하의 체류 기간이 곧 만료됩니다. 즉시 출입국·외국인청을 방문하여 연장 신청을 해주시기 바랍니다.
체류 기간 초과 시 강제 출국 및 재입국 금지 처분을 받을 수 있습니다.
☎ 1345 (24시간)`}
        sendVariant="emergency"
        sendLabel="긴급 발송"
      />

      <SendHistory />
    </>
  );
}
