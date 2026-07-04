import { PageHeader } from "@/components/common/page-header";
import { AlertSendForm } from "@/components/common/alert-send-form";

export default function Page() {
  return (
    <>
      <PageHeader title="체류만료 임박 알림" breadcrumb={["비자 관리", "알림 발송"]} />
      <AlertSendForm
        cardTitle="체류 만료 사전 알림"
        targets={["90일 이내 (14명)", "60일 이내 (23명)", "30일 이내 (5명)"]}
        secondaryLabel="긴급도"
        secondaryOptions={[
          { label: "일반 (이메일만)", value: "normal" },
          { label: "긴급 (SMS 포함)", value: "urgent" },
        ]}
        emergencyValue="urgent"
        defaultSubject="[강서대학교 국제처] 체류기간 만료 안내"
        defaultContent={`귀하의 체류기간이 곧 만료될 예정입니다. 출입국·외국인청을 방문하여 체류기간 연장 신청을 진행해주세요.
서울출입국·외국인청 ☎ 1345 (24시간)`}
        sendLabel="발송하기"
      />
    </>
  );
}
