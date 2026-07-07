"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { UploadPanel } from "@/components/upload/upload-panel";
import { UploadHistoryTable } from "@/components/upload/upload-history-table";
import { UPLOAD_TEMPLATES } from "@/data/upload";
import { cn } from "@/lib/utils";

// UPLOAD_TEMPLATES index -> static file in /public/templates + a friendly
// download filename. Order matches UPLOAD_TYPES / the backend slugs.
const TEMPLATE_SLUGS = [
  "student-info",
  "topik",
  "visa",
  "attendance",
  "illegal-stay",
  "tuition",
  "law-education",
  "dropout",
  "law-session",
];

const TEMPLATE_DOWNLOAD_NAMES = [
  "학생기본정보_양식.xlsx",
  "공인언어능력_양식.xlsx",
  "체류만료일비자_양식.xlsx",
  "출석률_양식.xlsx",
  "불법체류확인_양식.xlsx",
  "등록금장학금_양식.xlsx",
  "한국법령교육이수_양식.xlsx",
  "중도탈락현황_양식.xlsx",
  "한국법령교육운영현황_양식.xlsx",
];

/**
 * Coordinates the upload panel and the live history table: a successful commit
 * bumps `refreshKey`, which re-fetches the history. Template-download buttons
 * are still inert (wired in a later step with the styled .xlsx templates).
 */
export function UploadArea() {
  const [refreshKey, setRefreshKey] = React.useState(0);

  return (
    <>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.5fr_1fr]">
        <SectionCard title="업로드 템플릿 다운로드">
          <div className="flex flex-col gap-[10px]">
            {UPLOAD_TEMPLATES.map((t, i) => (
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
                <a
                  href={`/templates/${TEMPLATE_SLUGS[i]}.xlsx`}
                  download={TEMPLATE_DOWNLOAD_NAMES[i]}
                  className="shrink-0 rounded-[7px] border border-slate-200 bg-white px-[13px] py-[6px] text-[11px] font-bold text-slate-600 transition hover:bg-slate-100"
                >
                  다운로드
                </a>
              </div>
            ))}
          </div>
        </SectionCard>

        <UploadPanel onCommitted={() => setRefreshKey((k) => k + 1)} />
      </div>

      <div className="mt-4">
        <UploadHistoryTable refreshKey={refreshKey} />
      </div>
    </>
  );
}
