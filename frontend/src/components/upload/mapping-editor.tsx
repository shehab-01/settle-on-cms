"use client";

import * as React from "react";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { ColumnMapping, MappingBlock, MappingColumn, MappingField } from "@/lib/api/upload";
import { cn } from "@/lib/utils";

/** Excel's column letters: 0 → A, 26 → AA. */
function columnLetter(index: number): string {
  let out = "";
  for (let n = index + 1; n > 0; n = Math.floor((n - 1) / 26)) out = String.fromCharCode(65 + ((n - 1) % 26)) + out;
  return out;
}

/** "E · 학번 · 202200001" (WO-M1: the column's name and one value). */
function optionLabel(c: MappingColumn): string {
  return `${columnLetter(c.index)} · ${c.header} · ${c.samples[0] ?? "(비어 있음)"}`;
}

/**
 * Column-mapping editor (WO-M1): shown when a required column can't be matched by the header aliases, or on demand
 * via "열 매핑 편집". The form's fields are on the left, the file's first rows stay beside them with Excel's column
 * letters, and the column of the chosen field is highlighted. Applying re-runs validation with this mapping.
 * Tuition files with two semesters per row (From/To) map the To-학기 fields too.
 */
export function MappingEditor({
  block,
  busy,
  autoSave,
  saveMapping,
  onSaveMappingChange,
  onApply,
  onClose,
}: {
  block: MappingBlock;
  busy: boolean;
  /** official forms save a mapping fixed by hand on confirm (X-01, TC-21) */
  autoSave: boolean;
  saveMapping: boolean;
  onSaveMappingChange: (v: boolean) => void;
  onApply: (mapping: ColumnMapping) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = React.useState<ColumnMapping>(() =>
    Object.fromEntries(block.fields.map((f) => [f.field, f.matched])),
  );
  const [active, setActive] = React.useState<string | null>(null);

  const mainFields = block.fields.filter((f) => f.kind !== "wide");
  const wideFields = block.fields.filter((f) => f.kind === "wide");
  const isMapped = (field: string) => draft[field] !== null && draft[field] !== undefined;
  // a From·To file may have no semester column: the semesters are then chosen on the upload card (WO-M2)
  const termsChosen = wideFields.some((f) => isMapped(f.field)) && !isMapped("semester__to");
  const isMissing = (f: MappingField) =>
    f.required && !isMapped(f.field) && !(f.field === "semester" && termsChosen);
  const missingRequired = block.fields.filter(isMissing);

  function fieldRow(f: MappingField) {
    const value = draft[f.field];
    return (
      <label
        key={f.field}
        className={cn(
          "grid grid-cols-[1fr_1.7fr] items-center gap-2 rounded-md px-1.5 py-[3px]",
          active === f.field && "bg-blue-lt",
        )}
      >
        <span className="text-[11px] font-semibold text-slate-600">
          {f.label}
          {f.required && <span className="ml-0.5 text-red">*</span>}
        </span>
        <select
          value={value === null || value === undefined ? "" : String(value)}
          onFocus={() => setActive(f.field)}
          onChange={(e) => {
            setActive(f.field);
            setDraft((d) => ({ ...d, [f.field]: e.target.value === "" ? null : Number(e.target.value) }));
          }}
          className={cn(
            "w-full min-w-0 truncate rounded-md border bg-white px-2 py-[5px] text-[11px] font-medium text-slate-700 outline-none transition focus:border-blue",
            isMissing(f) ? "border-red-300 bg-red-50" : "border-slate-200",
          )}
        >
          <option value="">— 매핑 안 함 —</option>
          {block.columns.map((c) => (
            <option key={c.index} value={String(c.index)}>
              {optionLabel(c)}
            </option>
          ))}
        </select>
      </label>
    );
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="z-[95] flex max-h-[88vh] flex-col gap-3 sm:max-w-[1120px]">
        <DialogHeader>
          <DialogTitle className="text-[14px] font-bold">열 매핑 편집</DialogTitle>
          <DialogDescription className="text-[11px] leading-[1.6]">
            파일의 열을 각 항목에 연결하세요. {block.header_row}행까지 머리글로 인식되었습니다. 항목을 고르면 파일
            미리보기에서 그 열이 강조됩니다.
          </DialogDescription>
        </DialogHeader>

        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 overflow-y-auto md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] md:overflow-hidden">
          <div className="min-h-0 md:overflow-y-auto md:pr-1">
            <div className="flex flex-col gap-[2px]">{mainFields.map(fieldRow)}</div>
            {wideFields.length > 0 && (
              <div className="mt-3 border-t border-slate-100 pt-2">
                <div className="px-1.5 text-[11px] font-bold text-slate-500">두 학기가 한 행인 파일 (To 학기)</div>
                <div className="mb-2 px-1.5 text-[10.5px] font-medium leading-[1.6] text-slate-500">
                  위 항목은 From 학기 열에 연결하고, To 학기 열을 여기에 연결하면 학기마다 한 행으로 나눠 읽습니다.
                  학번·환불여부 등 나머지 열은 두 학기에 함께 쓰입니다. 파일에 학기 열이 없으면 학기는 비워 두고 검증
                  결과에서 고르세요.
                </div>
                <div className="flex flex-col gap-[2px]">{wideFields.map(fieldRow)}</div>
              </div>
            )}
          </div>
          <FilePreview block={block} draft={draft} active={active} />
        </div>

        {missingRequired.length > 0 && (
          <div className="rounded border border-red-200 bg-red-50 px-2 py-1 text-[10.5px] font-semibold text-red-600">
            필수 항목이 매핑되지 않았습니다: {missingRequired.map((f) => f.label).join(", ")}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2">
          {autoSave ? (
            <span className="text-[10.5px] font-semibold text-slate-500">
              확정하면 이 매핑이 저장되어 같은 형식의 파일에 자동 적용됩니다
            </span>
          ) : (
            <label className="flex cursor-pointer items-center gap-1.5 text-[10.5px] font-semibold text-slate-500">
              <input
                type="checkbox"
                checked={saveMapping}
                onChange={(e) => onSaveMappingChange(e.target.checked)}
                className="h-3 w-3"
              />
              이 매핑 저장 (같은 형식 재업로드 시 자동 적용)
            </label>
          )}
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
      </DialogContent>
    </Dialog>
  );
}

/** The file's first rows under Excel's column letters; the active field's column is scrolled into view. */
function FilePreview({ block, draft, active }: { block: MappingBlock; draft: ColumnMapping; active: string | null }) {
  const box = React.useRef<HTMLDivElement>(null);
  const activeIndex = active === null ? null : (draft[active] ?? null);
  const activeField = block.fields.find((f) => f.field === active);
  const used = new Set(Object.values(draft));

  React.useEffect(() => {
    const el = box.current;
    const th = activeIndex === null ? null : el?.querySelector<HTMLElement>(`[data-col="${activeIndex}"]`);
    if (el && th) el.scrollTo({ left: th.offsetLeft - (el.clientWidth - th.offsetWidth) / 2, behavior: "smooth" });
  }, [activeIndex]);

  const tone = (i: number) => (i === activeIndex ? "bg-blue-lt text-blue font-bold" : "");
  return (
    <div className="flex min-h-0 min-w-0 flex-col">
      <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2 text-[11px] font-bold text-slate-500">
        <span>파일 미리보기 (처음 {block.preview_rows.length}행)</span>
        {activeField && (
          <span className="text-blue">
            {activeField.label}: {activeIndex === null ? "매핑 안 함" : `${columnLetter(activeIndex)}열`}
          </span>
        )}
      </div>
      <div ref={box} className="relative min-h-0 overflow-auto rounded-md border border-slate-200">
        <table className="border-collapse text-[10.5px] text-slate-700">
          <thead className="text-slate-500">
            <tr className="bg-slate-100">
              <th className="border border-slate-200 px-2 py-1 font-bold">행</th>
              {block.columns.map((c) => (
                <th key={c.index} data-col={c.index} className={cn("border border-slate-200 px-2 py-1 font-bold", tone(c.index))}>
                  {columnLetter(c.index)}
                </th>
              ))}
            </tr>
            <tr className="bg-slate-50 align-bottom">
              <th className="border border-slate-200 px-2 py-1" />
              {block.columns.map((c) => (
                <th
                  key={c.index}
                  className={cn(
                    "whitespace-nowrap border border-slate-200 px-2 py-1 text-left font-bold",
                    used.has(c.index) ? "text-slate-700" : "text-slate-400",
                    tone(c.index),
                  )}
                >
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.preview_rows.map((r) => (
              <tr key={r.row}>
                <td className="border border-slate-200 bg-slate-50 px-2 py-1 text-center text-slate-400">{r.row}</td>
                {r.cells.map((v, i) => (
                  <td key={i} className={cn("whitespace-nowrap border border-slate-200 px-2 py-1 tabular-nums", tone(i))}>
                    {v}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
