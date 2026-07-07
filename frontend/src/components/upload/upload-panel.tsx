"use client";

import * as React from "react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { SectionCard } from "@/components/common/section-card";
import { FormField } from "@/components/common/form-field";
import { UPLOAD_TYPES } from "@/data/upload";
import {
  commitUpload,
  validateUpload,
  slugForIndex,
  INDICATOR_KR,
  type ValidateResult,
  type CommitResult,
  type ColumnMapping,
  type MappingBlock,
} from "@/lib/api/upload";
import { cn } from "@/lib/utils";

const ACCEPT = ".xlsx,.xls,.csv";
const MAX_ERRORS_SHOWN = 10;

export function UploadPanel({ onCommitted }: { onCommitted?: () => void }) {
  const [type, setType] = React.useState(UPLOAD_TYPES[0]);
  const [file, setFile] = React.useState<File | null>(null);
  const [dragging, setDragging] = React.useState(false);

  const [busy, setBusy] = React.useState<"validate" | "commit" | null>(null);
  const [preview, setPreview] = React.useState<ValidateResult | null>(null);
  const [committed, setCommitted] = React.useState<CommitResult | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  // column-mapping editor state — customMapping is what gets sent to the API
  const [mappingOpen, setMappingOpen] = React.useState(false);
  const [customMapping, setCustomMapping] = React.useState<ColumnMapping | null>(null);
  const [saveMapping, setSaveMapping] = React.useState(false);

  const inputRef = React.useRef<HTMLInputElement>(null);
  const slug = slugForIndex(UPLOAD_TYPES.indexOf(type)) ?? "student-info";

  function reset() {
    setPreview(null);
    setCommitted(null);
    setError(null);
    setMappingOpen(false);
    setCustomMapping(null);
    setSaveMapping(false);
  }

  function pickFile(f: File | null) {
    setFile(f);
    reset();
  }

  async function runValidate(mapping: ColumnMapping | null) {
    if (!file) return;
    setBusy("validate");
    setError(null);
    setCommitted(null);
    try {
      const result = await validateUpload(slug, file, mapping);
      setPreview(result);
      // a required column the aliases couldn't find -> open the mapping editor
      const missingColumn = result.errors.some((e) => e.row === 0);
      if (missingColumn) setMappingOpen(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "검증 중 오류가 발생했습니다.");
    } finally {
      setBusy(null);
    }
  }

  function onValidate() {
    return runValidate(customMapping);
  }

  function applyMapping(mapping: ColumnMapping) {
    setCustomMapping(mapping);
    setMappingOpen(false);
    return runValidate(mapping);
  }

  async function onCommit() {
    if (!file) return;
    setBusy("commit");
    setError(null);
    try {
      const result = await commitUpload(slug, file, {
        mapping: customMapping,
        saveMapping: saveMapping && customMapping !== null,
      });
      setCommitted(result);
      setPreview(null);
      setMappingOpen(false);
      onCommitted?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "업로드 중 오류가 발생했습니다.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <SectionCard title="파일 업로드">
      <FormField label="업로드 유형" className="mb-3">
        <Select
          value={type}
          onValueChange={(v) => {
            setType(v);
            reset();
          }}
        >
          <SelectTrigger className="w-full text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {UPLOAD_TYPES.map((t) => (
              <SelectItem key={t} value={t} className="text-xs">
                {t}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </FormField>

      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
      />

      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pickFile(e.dataTransfer.files?.[0] ?? null);
        }}
        className={cn(
          "cursor-pointer rounded-xl border-[1.5px] border-dashed px-4 py-[30px] text-center text-xs font-semibold transition",
          dragging
            ? "border-blue bg-blue-lt text-blue"
            : "border-slate-300 bg-slate-50 text-slate-400 hover:border-blue hover:bg-blue-lt hover:text-blue",
        )}
      >
        {file ? (
          <>
            <span className="text-blue">{file.name}</span>
            <div className="mt-1.5 text-[10.5px] font-medium text-slate-400">
              {(file.size / 1024).toFixed(1)} KB · 다른 파일을 선택하려면 클릭
            </div>
          </>
        ) : (
          <>
            엑셀 파일을 드래그하거나 클릭하여 업로드
            <div className="mt-1.5 text-[10.5px] font-medium text-slate-400">
              지원 형식 .xlsx, .xls, .csv (최대 10,000행)
            </div>
          </>
        )}
      </div>

      <div className="mt-3 rounded-md border border-blue-md bg-blue-lt px-[13px] py-[10px] text-[11.5px] font-medium leading-[1.6] text-blue">
        업로드 전 반드시 템플릿 양식을 사용하세요. 학번 기준으로 자동 매칭됩니다.
      </div>

      {error && (
        <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-[13px] py-[10px] text-[11.5px] font-semibold text-red-600">
          {error}
        </div>
      )}

      {preview && <PreviewCard result={preview} />}

      {preview && !mappingOpen && (
        <div className="mt-2 flex items-center justify-between">
          {preview.mapping?.profile_applied ? (
            <span className="rounded bg-blue-lt px-2 py-1 text-[10.5px] font-bold text-blue">
              저장된 열 매핑이 자동 적용되었습니다
            </span>
          ) : customMapping ? (
            <span className="rounded bg-blue-lt px-2 py-1 text-[10.5px] font-bold text-blue">
              사용자 지정 열 매핑 적용 중
            </span>
          ) : (
            <span />
          )}
          <button
            onClick={() => setMappingOpen(true)}
            className="text-[10.5px] font-bold text-slate-500 underline underline-offset-2 transition hover:text-blue"
          >
            열 매핑 편집
          </button>
        </div>
      )}

      {preview && mappingOpen && (
        <MappingEditor
          key={preview.mapping?.fingerprint}
          block={preview.mapping}
          busy={busy !== null}
          saveMapping={saveMapping}
          onSaveMappingChange={setSaveMapping}
          onApply={applyMapping}
          onClose={() => setMappingOpen(false)}
        />
      )}

      {committed && <CommitCard result={committed} />}

      <div className="mt-[14px] flex justify-end gap-2">
        <button
          onClick={onValidate}
          disabled={!file || busy !== null}
          className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 transition hover:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "validate" ? "검증 중…" : "파일 검증"}
        </button>
        <button
          onClick={onCommit}
          disabled={!file || busy !== null}
          className="rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "commit" ? "업로드 중…" : "업로드 확정"}
        </button>
      </div>
    </SectionCard>
  );
}

/**
 * Column-mapping editor: shown when a required column can't be matched by the
 * header aliases (universities with non-standard layouts) or on demand via
 * "열 매핑 편집". Each template field gets a dropdown of the file's columns
 * (with sample values); applying re-runs validation with the explicit mapping.
 */
function MappingEditor({
  block,
  busy,
  saveMapping,
  onSaveMappingChange,
  onApply,
  onClose,
}: {
  block: MappingBlock;
  busy: boolean;
  saveMapping: boolean;
  onSaveMappingChange: (v: boolean) => void;
  onApply: (mapping: ColumnMapping) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = React.useState<ColumnMapping>(() =>
    Object.fromEntries(block.fields.map((f) => [f.field, f.matched])),
  );

  const missingRequired = block.fields.filter(
    (f) => f.required && draft[f.field] === null,
  );

  function optionLabel(index: number): string {
    const c = block.columns[index];
    if (!c) return `열 ${index + 1}`;
    return c.samples.length ? `${c.header} — 예: ${c.samples.join(", ")}` : c.header;
  }

  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="mb-1 text-[11px] font-bold text-slate-500">열 매핑 편집</div>
      <div className="mb-2 text-[10.5px] font-medium leading-[1.6] text-slate-400">
        파일의 열을 각 항목에 연결하세요. {block.header_row}행이 머리글로 인식되었습니다.
      </div>
      <div className="flex flex-col gap-[6px]">
        {block.fields.map((f) => {
          const value = draft[f.field];
          const unmappedRequired = f.required && value === null;
          return (
            <div key={f.field} className="grid grid-cols-[1fr_1.7fr] items-center gap-2">
              <div className="text-[11px] font-semibold text-slate-600">
                {f.label}
                {f.required && <span className="ml-0.5 text-red">*</span>}
              </div>
              <select
                value={value === null || value === undefined ? "" : String(value)}
                onChange={(e) =>
                  setDraft((d) => ({
                    ...d,
                    [f.field]: e.target.value === "" ? null : Number(e.target.value),
                  }))
                }
                className={cn(
                  "w-full truncate rounded-md border bg-white px-2 py-[5px] text-[11px] font-medium text-slate-700 outline-none transition focus:border-blue",
                  unmappedRequired ? "border-red-300 bg-red-50" : "border-slate-200",
                )}
              >
                <option value="">— 매핑 안 함 —</option>
                {block.columns.map((c) => (
                  <option key={c.index} value={String(c.index)}>
                    {optionLabel(c.index)}
                  </option>
                ))}
              </select>
            </div>
          );
        })}
      </div>

      {missingRequired.length > 0 && (
        <div className="mt-2 rounded border border-red-200 bg-red-50 px-2 py-1 text-[10.5px] font-semibold text-red-600">
          필수 항목이 매핑되지 않았습니다: {missingRequired.map((f) => f.label).join(", ")}
        </div>
      )}

      <div className="mt-3 flex items-center justify-between">
        <label className="flex cursor-pointer items-center gap-1.5 text-[10.5px] font-semibold text-slate-500">
          <input
            type="checkbox"
            checked={saveMapping}
            onChange={(e) => onSaveMappingChange(e.target.checked)}
            className="h-3 w-3"
          />
          이 매핑 저장 (같은 형식 재업로드 시 자동 적용)
        </label>
        <div className="flex gap-2">
          <button
            onClick={onClose}
            disabled={busy}
            className="rounded-lg bg-slate-100 px-3 py-[5px] text-[11px] font-bold text-slate-600 transition hover:bg-slate-200 disabled:opacity-50"
          >
            취소
          </button>
          <button
            onClick={() => onApply(draft)}
            disabled={busy || missingRequired.length > 0}
            className="rounded-lg bg-blue px-3 py-[5px] text-[11px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            매핑 적용 후 재검증
          </button>
        </div>
      </div>
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: number; tone?: "green" | "red" }) {
  return (
    <div className="flex flex-col items-center rounded-md bg-slate-50 px-2 py-[7px]">
      <span
        className={cn(
          "text-[15px] font-extrabold tabular-nums",
          tone === "green" && "text-green",
          tone === "red" && "text-red",
          !tone && "text-slate-700",
        )}
      >
        {value}
      </span>
      <span className="mt-0.5 text-[10px] font-bold text-slate-400">{label}</span>
    </div>
  );
}

function PreviewCard({ result }: { result: ValidateResult }) {
  const shown = result.errors.slice(0, MAX_ERRORS_SHOWN);
  const more = result.error - shown.length;
  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="mb-2 text-[11px] font-bold text-slate-500">검증 결과</div>
      <div className="grid grid-cols-3 gap-2">
        <Stat label="총 행수" value={result.total} />
        <Stat label="성공" value={result.valid} tone="green" />
        <Stat label="오류" value={result.error} tone={result.error ? "red" : undefined} />
      </div>
      <div className="mt-2 text-[10.5px] font-semibold text-slate-400">
        신규 {result.preview.insert}건 · 수정 {result.preview.update}건
      </div>
      {shown.length > 0 && (
        <div className="mt-2 flex flex-col gap-1">
          {shown.map((e, i) => (
            <div
              key={i}
              className="rounded border border-red-200 bg-red-50 px-2 py-1 text-[10.5px] font-medium text-red-600"
            >
              행 {e.row} · {e.field} · {e.message}
            </div>
          ))}
          {more > 0 && (
            <div className="text-[10.5px] font-semibold text-slate-400">
              외 {more}건의 오류가 더 있습니다.
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function CommitCard({ result }: { result: CommitResult }) {
  const r = result.recalc;
  return (
    <div className="mt-3 rounded-lg border border-green-200 bg-green-50 p-3">
      <div className="mb-2 text-[11px] font-bold text-green-700">업로드 완료 · {result.type}</div>
      <div className="text-[11px] font-semibold text-slate-600">
        총 {result.total} · 성공 <span className="font-bold text-green">{result.success}</span>
        {result.error !== "0명" && (
          <>
            {" "}· 오류 <span className="font-bold text-red">{result.error}</span>
          </>
        )}
      </div>
      {r && <RecalcLine recalc={r} />}
    </div>
  );
}

function RecalcLine({ recalc }: { recalc: NonNullable<CommitResult["recalc"]> }) {
  const name = INDICATOR_KR[recalc.indicator] ?? recalc.indicator;
  if (recalc.sub_results) {
    return (
      <div className="mt-2 rounded-md border border-slate-200 bg-white px-[10px] py-2 text-[10.5px] font-semibold text-slate-600">
        <span className="font-bold text-slate-700">{name} 재계산</span>
        {recalc.sub_results.map((s) => (
          <span key={s.applicant_type} className="ml-2">
            {s.applicant_type} {s.calculated_value}%{" "}
            <span className={s.passed ? "text-green" : "text-red"}>
              {s.passed ? "충족" : "미달"}
            </span>
          </span>
        ))}
      </div>
    );
  }
  return (
    <div className="mt-2 rounded-md border border-slate-200 bg-white px-[10px] py-2 text-[10.5px] font-semibold text-slate-600">
      <span className="font-bold text-slate-700">{name} 재계산</span>{" "}
      {recalc.calculated_value}%{" "}
      <span className={recalc.passed ? "text-green" : "text-red"}>
        {recalc.passed ? "충족" : "미달"}
      </span>
      {recalc.risk_status && recalc.risk_status !== "NORMAL" && (
        <span className="ml-1 text-red">· {recalc.risk_status}</span>
      )}
    </div>
  );
}
