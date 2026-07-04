import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { FlowSteps } from "@/components/common/flow-steps";
import { UploadPanel } from "@/components/upload/upload-panel";
import { UPLOAD_TEMPLATES, UPLOAD_HISTORY } from "@/data/upload";
import { cn } from "@/lib/utils";

export default function Page() {
  return (
    <>
      <PageHeader
        title="엑셀 일괄 업로드"
        subtitle="보완 입력 데이터를 엑셀 파일로 일괄 등록합니다 · Phase 1-A 유일한 데이터 수집 경로"
      />

      <FlowSteps
        steps={[
          { label: "파일선택" },
          { label: "형식검증" },
          { label: "헤더매핑" },
          { label: "행별검증" },
          { label: "미리보기" },
          { label: "확정업로드", tone: "blue" },
          { label: "DB반영 + 재계산", tone: "green" },
        ]}
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.5fr_1fr]">
        <SectionCard title="업로드 템플릿 다운로드">
          <div className="flex flex-col gap-[10px]">
            {UPLOAD_TEMPLATES.map((t) => (
              <div
                key={t.title}
                className={cn(
                  "flex items-center justify-between rounded-md border px-[14px] py-3",
                  t.highlight ? "border-blue-md bg-blue-lt" : "border-slate-200 bg-slate-50",
                )}
              >
                <div>
                  <div className="text-[12.5px] font-bold text-slate-800">{t.title}</div>
                  <div className="mt-0.5 text-[10.5px] font-medium text-slate-400">{t.desc}</div>
                </div>
                <button className="shrink-0 rounded-[7px] border border-slate-200 bg-white px-[13px] py-[6px] text-[11px] font-bold text-slate-600 transition hover:bg-slate-100">
                  다운로드
                </button>
              </div>
            ))}
          </div>
        </SectionCard>

        <UploadPanel />
      </div>

      <div className="mt-4">
        <SimpleTable
          title="최근 업로드 이력"
          columns={["업로드 일시", "유형", "업로드자", "총 행수", "성공", "오류", "상태"]}
          rows={UPLOAD_HISTORY.map((h) => [
            h.datetime,
            h.type,
            h.uploader,
            h.total,
            <span key="s" className="font-bold text-green">{h.success}</span>,
            h.error === "0명" ? (
              h.error
            ) : (
              <span key="e" className="font-bold text-red">{h.error}</span>
            ),
            <Pill key="st" tone="green">완료</Pill>,
          ])}
        />
      </div>
    </>
  );
}
