"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { Notice } from "@/components/common/notice";
import {
  deleteQualFile,
  downloadQualFile,
  patchQualFile,
  QUAL_ACCEPT,
  QUAL_FILE_MB,
  uploadQualFile,
  type QualFile,
} from "@/lib/api/qualitative";
import { cn } from "@/lib/utils";

/** Words in a file name that hint at 학생 개인정보 (WO-33, 4): a warning only. */
const PERSONAL = /\d{8,}|명단|여권|학생부|학생명|주민|외국인등록|상담기록|passport/i;

const size = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const textOf = (e: unknown, fallback: string) => (e instanceof Error ? e.message : fallback);

/** 첨부 파일 of one 지표. Each change is saved at once. */
export function FilesCard({
  code,
  files,
  readOnly,
  onChange,
}: {
  code: string;
  files: QualFile[];
  readOnly: boolean;
  onChange: (change: (files: QualFile[]) => QualFile[]) => void;
}) {
  const picker = React.useRef<HTMLInputElement>(null);
  const [over, setOver] = React.useState(false);
  const [sending, setSending] = React.useState<string | null>(null);
  const [errors, setErrors] = React.useState<string[]>([]);

  async function add(list: File[]) {
    if (sending || readOnly || !list.length) return;
    const failed: string[] = [];
    for (const [i, file] of list.entries()) {
      setSending(`${i + 1} / ${list.length} ${file.name}`);
      try {
        if (file.size > QUAL_FILE_MB * 1024 * 1024) throw new Error(`파일은 ${QUAL_FILE_MB}MB까지 올릴 수 있습니다`);
        const made = await uploadQualFile(code, file);
        onChange((cur) => [...cur, made]);
      } catch (e) {
        failed.push(`${file.name}: ${textOf(e, "올리지 못했습니다")}`);
      }
    }
    setErrors(failed);
    setSending(null);
  }

  return (
    <SectionCard
      title={
        <>
          첨부 파일 <span className="text-[12px] font-medium text-slate-500">({files.length}개)</span>
        </>
      }
    >
      <button
        type="button"
        disabled={readOnly || sending !== null}
        onClick={() => picker.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          void add([...e.dataTransfer.files]);
        }}
        className={cn(
          "w-full rounded-xl border-2 border-dashed px-4 py-5 text-center text-[12.5px] font-semibold text-slate-600 disabled:cursor-not-allowed disabled:opacity-60",
          over ? "border-blue bg-blue-lt" : "border-slate-200 hover:border-blue",
        )}
      >
        {sending ? `올리는 중… ${sending}` : "여기에 파일을 끌어 놓거나 눌러서 선택하세요"}
        <span className="mt-1 block text-[11.5px] font-medium text-slate-500">
          규정, 프로그램 안내, 예산표, 증빙 자료 등 · 파일당 {QUAL_FILE_MB}MB까지
        </span>
      </button>
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        accept={QUAL_ACCEPT}
        onChange={(e) => {
          const list = [...(e.target.files ?? [])];
          e.target.value = "";
          void add(list);
        }}
      />
      {errors.length > 0 && (
        <Notice tone="danger">
          {errors.map((e) => (
            <div key={e}>{e}</div>
          ))}
        </Notice>
      )}
      {files.map((f) => (
        <FileRow
          key={f.id}
          file={f}
          readOnly={readOnly}
          onChange={(next) => onChange((cur) => cur.flatMap((x) => (x.id !== f.id ? [x] : next ? [next] : [])))}
        />
      ))}
    </SectionCard>
  );
}

const tick = "flex items-center gap-1.5 text-[12.5px] font-medium text-slate-700";

function FileRow({
  file,
  readOnly,
  onChange,
}: {
  file: QualFile;
  readOnly: boolean;
  /** null: deleted */
  onChange: (f: QualFile | null) => void;
}) {
  const [page, setPage] = React.useState(file.report_page === null ? "" : String(file.report_page));
  const [asking, setAsking] = React.useState(false); // AI 참고 허용 waits for the confirmation
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const off = readOnly || busy;

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(textOf(e, "저장하지 못했습니다"));
    } finally {
      setBusy(false);
    }
  }
  const patch = (changes: Parameters<typeof patchQualFile>[1]) => run(async () => onChange(await patchQualFile(file.id, changes)));

  function savePage() {
    const next = page.trim() === "" ? null : Number(page);
    if (next !== file.report_page) void patch({ report_page: next });
  }

  return (
    <div className="mt-2.5 rounded-lg border border-slate-200 px-3.5 py-2.5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <button
          type="button"
          title="파일 열기"
          onClick={() => run(() => downloadQualFile(file))}
          className="min-w-0 break-all text-left text-[13px] font-bold text-slate-800 hover:text-blue hover:underline"
        >
          {file.file_name}
        </button>
        <span className="flex-1 text-[11.5px] font-medium text-slate-500">{size(file.size_bytes)}</span>
        <button
          type="button"
          disabled={off}
          onClick={() => {
            if (window.confirm(`${file.file_name} 파일을 삭제할까요?`))
              void run(async () => {
                await deleteQualFile(file.id);
                onChange(null);
              });
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11.5px] font-bold text-slate-600 hover:text-red disabled:opacity-50"
        >
          삭제
        </button>
      </div>
      {PERSONAL.test(file.file_name) && (
        <div className="mt-2 rounded-md bg-amber-lt px-3 py-1.5 text-[11.5px] font-medium text-amber-ink">
          파일 이름에 개인정보가 들어 있을 수 있는 말(번호, 명단, 여권 등)이 보입니다. 학생 개인정보가 있는 파일은 AI 참고로
          쓰지 마세요.
        </div>
      )}
      <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-2">
        <label className={tick}>
          <input type="checkbox" checked={file.is_proof} disabled={off} onChange={(e) => patch({ is_proof: e.target.checked })} />
          증빙으로 포함(별첨2)
        </label>
        <label className={tick}>
          보고서에 적을 쪽수
          <input
            type="number"
            min={1}
            value={page}
            disabled={readOnly || !file.is_proof}
            onChange={(e) => setPage(e.target.value)}
            onBlur={savePage}
            onKeyDown={(e) => e.key === "Enter" && savePage()}
            className="w-20 rounded-md border border-slate-200 bg-white px-2 py-1 text-[12.5px] disabled:bg-slate-50 disabled:text-slate-400"
          />
        </label>
        <label className={tick}>
          <input
            type="checkbox"
            checked={file.ai_allowed || asking}
            disabled={off}
            onChange={(e) => {
              if (e.target.checked) return setAsking(true);
              setAsking(false);
              if (file.ai_allowed) void patch({ ai_allowed: false });
            }}
          />
          AI 참고 허용
        </label>
      </div>
      {asking && !file.ai_allowed && (
        <div className="mt-2 rounded-md bg-blue-lt px-3 py-2">
          <label className={tick}>
            <input
              type="checkbox"
              checked={false}
              disabled={off}
              onChange={() => void patch({ ai_allowed: true, no_personal_data: true }).then(() => setAsking(false))}
            />
            이 파일에 학생 개인정보(이름, 학번, 여권번호 등)가 없음을 확인했습니다
          </label>
          <div className="mt-1 text-[11.5px] font-medium text-slate-500">
            AI 전송은 보안 검토가 끝나기 전까지 꺼져 있습니다. 지금은 표시만 저장됩니다.
          </div>
        </div>
      )}
      {file.ai_allowed && (
        <div className="mt-1.5 text-[11.5px] font-medium text-slate-500">AI 참고로 표시됨 · 실제 전송은 아직 하지 않습니다</div>
      )}
      {error && <div role="alert" className="mt-1.5 text-[11.5px] font-semibold text-red">{error}</div>}
    </div>
  );
}
