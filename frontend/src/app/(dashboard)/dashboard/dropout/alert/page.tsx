import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { Pill } from "@/components/common/pill";

export default function Page() {
  return (
    <>
      <PageHeader title="중도탈락 예방 알림 발송" breadcrumb={["중도탈락률", "알림 발송"]} />

      <AlertSendForm
        cardTitle="중도탈락 예방 상담 안내"
        targets={["고위험군 (7명)", "중위험군 (12명)", "관찰필요 (18명)"]}
        secondaryLabel="연락 유형"
        secondaryOptions={[
          { label: "학적 상담 예약 안내", value: "counsel" },
          { label: "출석 관리 안내", value: "attendance" },
          { label: "휴학·복학 안내", value: "leave" },
        ]}
        emergencyValue={null}
        defaultSubject="[강서대학교 국제처] 학적 지원 상담 안내 — 이야기를 들려주시겠어요?"
        defaultContent={`안녕하세요! 학업이나 생활에서 어려움을 겪고 계시지는 않으신가요?
강서대학교 국제처에서는 외국인 유학생을 위한 1:1 상담을 운영하고 있습니다.
상담 예약: https://intl.ksu.ac.kr/counsel`}
        sendLabel="발송하기"
      />

      <SectionCard title="발송 이력">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr>
                {["발송일시", "대상", "인원", "유형", "상태"].map((h) => (
                  <th
                    key={h}
                    className="whitespace-nowrap border-b border-slate-200 pb-[9px] pr-[10px] text-left text-[10.5px] font-bold uppercase tracking-[.04em] text-slate-400"
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr className="[&>td]:py-[10px] [&>td]:pr-[10px] [&>td]:font-medium [&>td]:text-slate-600">
                <td>2026.06.18 11:00</td>
                <td>고위험군</td>
                <td>7명</td>
                <td>학적 상담 예약 안내</td>
                <td>
                  <Pill tone="green">완료</Pill>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </SectionCard>
    </>
  );
}
