"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { getVisaExpireList } from "@/data/visa";

export default function Page() {
  const [buckets, setBuckets] = React.useState<[number, number, number, number] | null>(null);

  React.useEffect(() => {
    getVisaExpireList()
      .then((rows) => {
        let expired = 0, d90 = 0, d60 = 0, d30 = 0;
        for (const r of rows) {
          if (r.dday < 0) expired += 1;
          else if (r.dday <= 30) d30 += 1;
          else if (r.dday <= 60) d60 += 1;
          else d90 += 1;
        }
        setBuckets([expired, d90, d60, d30]);
      })
      .catch(() => setBuckets([0, 0, 0, 0]));
  }, []);

  if (!buckets) {
    return <PageHeader title="체류만료 임박 알림" breadcrumb={["비자 관리", "알림 발송"]} />;
  }
  const [expired, d90, d60, d30] = buckets;

  return (
    <>
      <PageHeader title="체류만료 임박 알림" breadcrumb={["비자 관리", "알림 발송"]} />
      <AlertSendForm
        cardTitle="체류 만료 사전 알림"
        targets={[
          `체류기간 경과 (${expired}명)`,
          `30일 이내 (${d30}명)`,
          `31~60일 (${d60}명)`,
          `61~90일 (${d90}명)`,
        ]}
        secondaryLabel="긴급도"
        secondaryOptions={[
          { label: "일반 (이메일만)", value: "normal" },
          { label: "긴급 (SMS 포함)", value: "urgent" },
        ]}
        emergencyValue="urgent"
        defaultSubject="[{대학명} 국제처] 체류기간 만료 안내"
        defaultContent={`귀하의 체류기간이 곧 만료될 예정입니다. 출입국·외국인청을 방문하여 체류기간 연장 신청을 진행해주세요.
서울출입국·외국인청 ☎ 1345 (24시간)`}
        sendLabel="발송하기"
      />
    </>
  );
}
