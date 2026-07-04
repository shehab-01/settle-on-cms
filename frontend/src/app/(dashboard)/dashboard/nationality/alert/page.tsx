import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { AlertSendForm } from "@/components/common/alert-send-form";

export default function Page() {
  return (
    <>
      <PageHeader title="국적별 맞춤 알림 발송" breadcrumb={["국적별 현황", "국적별 알림"]} />

      <AlertSendForm
        cardTitle="국적별 다국어 알림"
        targets={["중국 (356명)", "베트남 (237명)", "우즈베키스탄 (76명)", "몽골 (59명)"]}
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

      <SimpleTable
        title="발송 이력"
        columns={["발송일시", "대상 국적", "인원", "언어", "상태"]}
        rows={[
          ["2026.06.05 10:00", "중국", "356명", "한국어+중국어", <Pill key="s" tone="green">완료</Pill>],
        ]}
      />
    </>
  );
}
