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

/** WO-H8 (3): beside the button, and at the top of the screen it opens */
export const CONNECT_HELP =
  "엑셀의 어느 열이 세틀온의 어느 항목인지 연결하는 화면입니다. 세틀온 항목마다 파일 열을 하나씩 고릅니다. 자동으로 연결된 것이 틀릴 수 있으니 필수(*) 항목은 꼭 확인하세요. 저장하면 같은 머리글의 파일은 다음에 자동으로 연결됩니다.";

/** "E · 학번 · 202200001" (WO-M1: the column's name and one value). */
function optionLabel(c: MappingColumn): string {
  return `${columnLetter(c.index)} · ${c.header} · ${c.samples[0] ?? "(비어 있음)"}`;
}

/**
 * 열 연결 확인·수정 (WO-M1, H8, H9): shown when a required item has no column, or on demand. The form's items are on the
 * left, the file's first rows stay beside them with Excel's column letters, and the column of the chosen item is
 * highlighted. Each item says what looks wrong with its column or recommends one. "저장하고 적용" keeps the connection
 * for files with the same headers and checks the file again.
 * Tuition files with two semesters per row (From/To) map the To-학기 fields too.
 */
export function MappingEditor({
  form,
  block,
  busy,
  onApply,
  onClose,
}: {
  /** the form's name, for the title */
  form: string;
  block: MappingBlock;
  busy: boolean;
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

  const column = (index: number) => block.columns.find((c) => c.index === index);

  /** What to say under an item: the server's look at the saved choice, and what changed since. */
  function noteOf(f: MappingField): { text: string; suggest: number | null } | null {
    const value = draft[f.field] ?? null;
    const others = value === null ? [] : block.fields.filter((o) => o.field !== f.field && draft[o.field] === value);
    if (others.length > 0) {
      return { text: `연결이 맞는지 확인하세요. 같은 열이 ${others.map((o) => o.label).join(", ")} 항목에도 연결되어 있습니다`, suggest: null };
    }
    const suggest = f.suggest !== value ? f.suggest : null;
    if (isMissing(f)) return { text: "필수 항목인데 연결된 열이 없습니다", suggest };
    if (value !== f.matched) return null;
    if (f.state === "doubt") return { text: f.message, suggest };
    return suggest !== null && value === null ? { text: "", suggest } : null;
  }

  function fieldRow(f: MappingField) {
    const value = draft[f.field];
    const note = noteOf(f);
    const suggested = note && note.suggest !== null ? column(note.suggest) : undefined;
    return (
      <div
        key={f.field}
        className={cn(
          "grid grid-cols-[1fr_auto_1.7fr] items-center gap-x-2 rounded-md px-1.5 py-[3px]",
          active === f.field && "bg-blue-lt",
        )}
      >
        <span className="text-[11px] font-semibold text-slate-600">
          {f.label}
          {f.required && <span className="ml-0.5 text-red">*</span>}
        </span>
        <span className="text-[11px] text-slate-400">→</span>
        <select
          aria-label={f.label}
          value={value === null || value === undefined ? "" : String(value)}
          onFocus={() => setActive(f.field)}
          onChange={(e) => {
            setActive(f.field);
            setDraft((d) => ({ ...d, [f.field]: e.target.value === "" ? null : Number(e.target.value) }));
          }}
          className={cn(
            "w-full min-w-0 truncate rounded-md border bg-white px-2 py-[5px] text-[11px] font-medium text-slate-700 outline-none transition focus:border-blue",
            isMissing(f) ? "border-red-300 bg-red-50" : note?.text ? "border-orange bg-orange-lt" : "border-slate-200",
          )}
        >
          <option value="">— 연결 안 함 —</option>
          {block.columns.map((c) => (
            <option key={c.index} value={String(c.index)}>
              {optionLabel(c)}
            </option>
          ))}
        </select>
        {note && (
          <div className="col-start-3 mt-0.5 text-[10.5px] font-semibold leading-[1.5] text-orange">
            {note.text}
            {suggested && (
              <button
                type="button"
                onClick={() => {
                  setActive(f.field);
                  setDraft((d) => ({ ...d, [f.field]: suggested.index }));
                }}
                className={cn("rounded border border-blue-md bg-white px-1.5 text-blue hover:bg-blue-lt", note.text && "ml-1.5")}
              >
                추천: {columnLetter(suggested.index)} · {suggested.header}
                {suggested.samples[0] && ` (${suggested.samples[0]})`}
              </button>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="z-[95] flex max-h-[88vh] flex-col gap-3 sm:max-w-[1120px]">
        <DialogHeader>
          <DialogTitle className="text-[15px] font-bold">열 연결 확인·수정 · {form}</DialogTitle>
          <DialogDescription className="text-[12.5px] font-medium leading-[1.7] text-slate-700">{CONNECT_HELP}</DialogDescription>
          <div className="text-[11px] font-medium text-slate-500">
            {block.header_row}행까지 머리글로 인식되었습니다. 항목을 고르면 파일 미리보기에서 그 열이 강조됩니다.
          </div>
        </DialogHeader>

        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 overflow-y-auto md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] md:overflow-hidden">
          <div className="min-h-0 md:overflow-y-auto md:pr-1">
            <div className="mb-1 grid grid-cols-[1fr_auto_1.7fr] gap-x-2 px-1.5 text-[11px] font-bold text-slate-500">
              <span>세틀온 항목</span>
              <span>→</span>
              <span>파일 열</span>
            </div>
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
            필수 항목이 연결되지 않았습니다: {missingRequired.map((f) => f.label).join(", ")}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-[10.5px] font-semibold text-slate-500">
            저장하면 같은 머리글의 파일은 다음에 자동으로 연결됩니다
          </span>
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
              {busy ? "저장하는 중…" : "저장하고 적용"}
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
            {activeField.label}: {activeIndex === null ? "연결 안 함" : `${columnLetter(activeIndex)}열`}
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
