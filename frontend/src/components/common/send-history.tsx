import { SectionCard } from "@/components/common/section-card";

/** 발송 이력 of an 알림 발송 screen. Sending is not connected yet, so there is no history to show. */
export function SendHistory() {
  return (
    <SectionCard title="발송 이력">
      <div className="py-8 text-center text-xs text-slate-400">
        발송 이력이 없습니다. 알림 발송은 아직 연결되지 않았습니다 (미리보기만 가능).
      </div>
    </SectionCard>
  );
}
