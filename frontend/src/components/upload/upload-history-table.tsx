"use client";

import * as React from "react";

import { SimpleTable } from "@/components/common/simple-table";
import { SectionCard } from "@/components/common/section-card";
import { Pill, type PillTone } from "@/components/common/pill";
import { UploadUndo } from "@/components/upload/upload-undo";
import { getUploadHistory, type UploadHistoryRow } from "@/lib/api/upload";

const COLUMNS = ["업로드 일시 (한국 시간)", "유형", "파일", "업로드자", "총 행수", "성공", "오류", "상태", ""];

/** WO-U4: an official form's latest upload is the data in use; earlier ones were replaced by it. */
const STATUS_TONE: Record<string, PillTone> = {
  "현재 적용 중": "green",
  대체됨: "slate",
  취소됨: "orange",
  "병합 반영": "blue",
};

export function UploadHistoryTable({ refreshKey, onUndone }: { refreshKey: number; onUndone: () => void }) {
  const [rows, setRows] = React.useState<UploadHistoryRow[] | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    let alive = true;
    setError(null);
    getUploadHistory()
      .then((data) => alive && setRows(data))
      .catch((e) => alive && setError(e instanceof Error ? e.message : "불러오지 못했습니다."));
    return () => {
      alive = false;
    };
  }, [refreshKey]);

  if (error) {
    return (
      <SectionCard title="최근 업로드 이력" className="mb-4">
        <div className="rounded-md border border-red-200 bg-red-50 px-[13px] py-[10px] text-[11.5px] font-semibold text-red-600">
          {error}
        </div>
      </SectionCard>
    );
  }

  if (rows === null) {
    return (
      <SectionCard title="최근 업로드 이력" className="mb-4">
        <div className="py-6 text-center text-xs font-semibold text-slate-400">
          불러오는 중…
        </div>
      </SectionCard>
    );
  }

  if (rows.length === 0) {
    return (
      <SectionCard title="최근 업로드 이력" className="mb-4">
        <div className="py-6 text-center text-xs font-semibold text-slate-400">
          아직 업로드 이력이 없습니다.
        </div>
      </SectionCard>
    );
  }

  return (
    <SimpleTable
      title="최근 업로드 이력"
      columns={COLUMNS}
      rows={rows.map((h) => [
        h.datetime,
        h.type,
        <span key="f" className="block max-w-[220px] truncate" title={h.file || undefined}>
          {h.file || "—"}
        </span>,
        h.uploader,
        h.total,
        <span key="s" className="font-bold text-green">
          {h.success}
        </span>,
        /^0\D/.test(h.error) ? (
          h.error
        ) : (
          <span key="e" className="font-bold text-red">
            {h.error}
          </span>
        ),
        <Pill key="st" tone={STATUS_TONE[h.status] ?? "slate"}>
          {h.status || "완료"}
        </Pill>,
        h.can_undo ? <UploadUndo key="u" onUndone={onUndone} /> : "",
      ])}
    />
  );
}
