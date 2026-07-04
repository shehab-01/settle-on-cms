import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { Pill } from "@/components/common/pill";

export default function Page() {
  return (
    <>
      <PageHeader
        title="비자 — 체류 만료 알림 발송"
        breadcrumb={["불법체류율", "알림 발송"]}
      />

      <AlertSendForm
        cardTitle="체류 만료 사전 알림"
        targets={["30일 내 만료 (7명)", "60일 내 만료 (23명)", "90일 내 만료 (14명)"]}
        defaultSubject="[긴급] 체류 기간 만료 임박 — 즉시 연장 신청 요망"
        defaultContent={`귀하의 체류 기간이 곧 만료됩니다. 기간 내 연장 신청을 하지 않으면 불법체류자로 분류될 수 있습니다.
서울출입국·외국인청 ☎ 1345 (24시간)`}
        sendVariant="emergency"
        sendLabel="긴급 발송"
      />

      <AlertSendForm
        cardTitle="불법체류 예방 긴급 알림"
        targets={["30일 내 만료 (23명)", "불법체류 확정 (5명)"]}
        defaultSubject="[긴급] 체류 기간 연장 신청 요망 — 미신청 시 불법체류 처리"
        defaultContent={`귀하의 체류 기간이 곧 만료됩니다. 즉시 출입국·외국인청을 방문하여 연장 신청을 해주시기 바랍니다.
체류 기간 초과 시 강제 출국 및 재입국 금지 처분을 받을 수 있습니다.
☎ 1345 (24시간)`}
        sendVariant="emergency"
        sendLabel="긴급 발송"
      />

      <SectionCard title="발송 이력">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr>
                {["발송일시", "대상", "인원", "채널", "상태"].map((h) => (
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
                <td>2026.06.25 09:00</td>
                <td>체류만료 60일 이내</td>
                <td>21명</td>
                <td>SMS+이메일</td>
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
