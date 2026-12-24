"use client";

import * as React from "react";

import { TenantLink as Link } from "@/components/common/tenant-link";
import {
  FILE_KIND_LABEL,
  importDisclosure,
  previewDisclosure,
  SCHOOL_LEVEL_LABEL,
  type DisclosurePreview,
  type ImportOptions,
} from "@/lib/api/ieqas-inputs";
import { fmtInt } from "@/components/ieqas/format";
import { cn } from "@/lib/utils";

const ACCEPT = ".xlsx,.xls,.csv";
/** The numbers of a file worth checking before 확정 (4-바-1, 4-바-2). */
const TOTALS: [string, string][] = [
  ["enrolled", "재적 유학생"],
  ["topik", "TOPIK"],
  ["english_track", "영어트랙"],
  ["english_country", "영어권"],
  ["dropped", "중도탈락"],
];

type Item = {
  id: number;
  file: File;
  level: string;
  titleYear: string;
  schoolName: string;
  showOptions: boolean;
  preview: DisclosurePreview | null;
  error: string | null;
  acknowledged: boolean;
};

const input =
  "h-8 w-full rounded-md border border-slate-200 bg-white px-2 text-[11.5px] font-semibold text-slate-800 outline-none focus:border-blue disabled:bg-slate-50";

function options(item: Item): ImportOptions {
  return {
    school_level: item.level || undefined,
    title_year: item.titleYear ? Number(item.titleYear) : undefined,
    school_name: item.schoolName.trim() || undefined,
  };
}

function errText(e: unknown, fallback: string): string {
  return e instanceof Error ? e.message : fallback;
}

const slot = (p: DisclosurePreview) => `${p.file_kind}|${p.school_level}|${p.base_year}`;

/**
 * 양식 (10) 대학알리미 공시값 (WO-R9): the 4-바-1 and 4-바-2 files as downloaded, several at once. 파일 검증 shows what
 * each holds for this school and what it would replace; 확정 stores them and the 공시 대조 is recomputed.
 */
export function DisclosureUpload({ onCommitted }: { onCommitted?: () => void }) {
  const [items, setItems] = React.useState<Item[]>([]);
  const [busy, setBusy] = React.useState<"validate" | "commit" | null>(null);
  const [done, setDone] = React.useState<string[]>([]);
  const [recalcError, setRecalcError] = React.useState<string | null>(null);
  const [dragging, setDragging] = React.useState(false);
  const inputRef = React.useRef<HTMLInputElement>(null);
  const nextId = React.useRef(1);

  function add(files: FileList | null | undefined) {
    if (!files?.length || busy) return;
    const added = Array.from(files).map((file) => ({
      id: nextId.current++,
      file,
      level: "",
      titleYear: "",
      schoolName: "",
      showOptions: false,
      preview: null,
      error: null,
      acknowledged: false,
    }));
    setItems((cur) => [...cur, ...added]);
    setDone([]);
    setRecalcError(null);
  }

  const patch = (id: number, p: Partial<Item>) => setItems((cur) => cur.map((x) => (x.id === id ? { ...x, ...p } : x)));

  async function validate() {
    setBusy("validate");
    await Promise.all(
      items.map((item) =>
        previewDisclosure(item.file, options(item))
          .then((preview) => patch(item.id, { preview, error: null, acknowledged: false }))
          .catch((e) => {
            const error = errText(e, "파일을 읽지 못했습니다.");
            // 학교명·연도·구분을 못 찾은 파일은 옵션을 열어 다시 시도하게 한다
            patch(item.id, {
              preview: null,
              error,
              acknowledged: false,
              ...(/학교명|행이 없습니다|연도|구분|열 구성/.test(error) ? { showOptions: true } : {}),
            });
          }),
      ),
    );
    setBusy(null);
  }

  async function commit() {
    setBusy("commit");
    setRecalcError(null);
    const stored: string[] = [];
    // one at a time: each import rebuilds the same 공시값 row
    for (const item of items) {
      try {
        const res = await importDisclosure(item.file, options(item), item.acknowledged);
        const imp = res.import;
        stored.push(
          `${imp.file_name}: ${FILE_KIND_LABEL[imp.file_kind]} · ${SCHOOL_LEVEL_LABEL[imp.school_level]} · 기준연도 ${imp.base_year} (${imp.matched_rows.length}행 합산)`,
        );
        setItems((cur) => cur.filter((x) => x.id !== item.id));
        if (res.ieqas?.ok === false) setRecalcError(res.ieqas.error ?? "알 수 없는 오류");
      } catch (e) {
        patch(item.id, { preview: null, error: errText(e, "반영하지 못했습니다.") });
      }
    }
    setDone(stored);
    setBusy(null);
    if (stored.length) onCommitted?.();
  }

  const slots = items.flatMap((x) => (x.preview ? [slot(x.preview)] : []));
  const isDouble = (x: Item) => !!x.preview && slots.filter((s) => s === slot(x.preview!)).length > 1;
  const ready =
    items.length > 0 &&
    items.every((x) => x.preview && !isDouble(x) && (x.preview.warnings.length === 0 || x.acknowledged));

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => {
          add(e.target.files);
          e.target.value = "";
        }}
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
          add(e.dataTransfer.files);
        }}
        className={cn(
          "cursor-pointer rounded-xl border-[1.5px] border-dashed px-4 py-[30px] text-center text-xs font-semibold transition",
          dragging
            ? "border-blue bg-blue-lt text-blue"
            : "border-slate-300 bg-slate-50 text-slate-400 hover:border-blue hover:bg-blue-lt hover:text-blue",
        )}
      >
        {items.length ? "파일을 더 추가하려면 드래그하거나 클릭" : "엑셀 파일을 드래그하거나 클릭하여 업로드"}
        <div className="mt-1.5 text-[10.5px] font-medium text-slate-400">
          4-바-1, 4-바-2 파일을 함께 선택할 수 있습니다. 대학원 파일이 따로 있으면 같이 선택하세요.
          <br />
          지원 형식 .xlsx, .xls, .csv
        </div>
      </div>

      <div className="mt-3 rounded-md border border-blue-md bg-blue-lt px-[13px] py-[10px] text-[11.5px] font-medium leading-[1.6] text-blue">
        <b>이 양식은 이전 공시값을 대체합니다.</b> 확정하면 같은 종류(4-바-1 · 4-바-2)와 학교 구분의 공시값이 새 파일의
        값으로 바뀌고 공시 대조가 자동으로 계산됩니다. 대학과 대학원 파일은 학교명으로 합산합니다.
      </div>

      {items.map((item) => (
        <FileCard
          key={item.id}
          item={item}
          busy={busy !== null}
          double={isDouble(item)}
          onPatch={(p) => patch(item.id, p)}
          onRemove={() => setItems((cur) => cur.filter((x) => x.id !== item.id))}
        />
      ))}

      {done.length > 0 && (
        <div className="mt-3 rounded-lg border border-green-200 bg-green-50 p-3 text-[11px] font-semibold text-slate-600">
          <div className="mb-1 font-bold text-green-700">업로드 완료 · 대학알리미 공시값</div>
          {done.map((d) => (
            <div key={d}>{d}</div>
          ))}
          {recalcError && <div className="mt-1 text-red">다시 계산하지 못했습니다: {recalcError}</div>}
          <Link href="/dashboard/disclosures" className="mt-1.5 inline-block font-bold text-blue hover:underline">
            공시 대조 결과 보기 →
          </Link>
        </div>
      )}

      <div className="mt-[14px] flex items-center justify-end gap-2">
        {items.length > 0 && !ready && (
          <span className="mr-auto text-[10.5px] font-semibold text-slate-400">모든 파일을 검증한 뒤 확정할 수 있습니다</span>
        )}
        <button
          type="button"
          onClick={validate}
          disabled={!items.length || busy !== null}
          className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 transition hover:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "validate" ? "검증 중…" : "파일 검증"}
        </button>
        <button
          type="button"
          onClick={commit}
          disabled={!ready || busy !== null}
          className="rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "commit" ? "업로드 중…" : "업로드 확정"}
        </button>
      </div>
    </>
  );
}

function FileCard({
  item,
  busy,
  double,
  onPatch,
  onRemove,
}: {
  item: Item;
  busy: boolean;
  double: boolean;
  onPatch: (p: Partial<Item>) => void;
  onRemove: () => void;
}) {
  const p = item.preview;
  // an option changes how the file is read, so its 검증 result no longer holds
  const setOption = (o: Partial<Item>) => onPatch({ ...o, preview: null, error: null, acknowledged: false });
  const cell = "border border-slate-200 px-2 py-1 text-left";
  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3 text-[11px] font-medium text-slate-700">
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate font-bold text-blue" title={item.file.name}>
          {item.file.name}
        </span>
        <button
          type="button"
          onClick={() => onPatch({ showOptions: !item.showOptions })}
          className="font-bold text-slate-500 underline underline-offset-2 hover:text-blue"
        >
          {item.showOptions ? "옵션 닫기" : "옵션"}
        </button>
        <button type="button" onClick={onRemove} disabled={busy} className="font-bold text-slate-400 hover:text-red disabled:opacity-50">
          빼기
        </button>
      </div>

      {item.showOptions && (
        <div className="mt-2 grid grid-cols-1 gap-2 rounded-md bg-slate-50 p-2 sm:grid-cols-3">
          <label className="flex flex-col gap-1 font-bold text-slate-500">
            학교 구분
            <select className={input} value={item.level} onChange={(e) => setOption({ level: e.target.value })} disabled={busy}>
              <option value="">자동 판별</option>
              {Object.entries(SCHOOL_LEVEL_LABEL).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 font-bold text-slate-500">
            공시 연도 (제목)
            <input
              className={input}
              inputMode="numeric"
              placeholder="자동"
              value={item.titleYear}
              onChange={(e) => setOption({ titleYear: e.target.value.replace(/\D/g, "") })}
              disabled={busy}
            />
          </label>
          <label className="flex flex-col gap-1 font-bold text-slate-500">
            파일의 학교명
            <input
              className={input}
              placeholder="비우면 우리 학교명"
              value={item.schoolName}
              onChange={(e) => setOption({ schoolName: e.target.value })}
              disabled={busy}
            />
          </label>
        </div>
      )}

      {item.error && (
        <div className="mt-2 rounded border border-red-200 bg-red-50 px-2 py-1.5 font-semibold text-red-600">{item.error}</div>
      )}

      {p && (
        <>
          <div className="mt-2 font-semibold text-slate-600">
            {FILE_KIND_LABEL[p.file_kind]} · {SCHOOL_LEVEL_LABEL[p.school_level]} · 공시 {p.title_year} / 기준연도 {p.base_year} ·{" "}
            {p.matched_rows.length}행 합산
          </div>
          <table className="mt-1.5 w-full border-collapse">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                {["항목", ...(p.current ? ["현재 적용 중"] : []), "새 파일"].map((h) => (
                  <th key={h} className={cn(cell, "font-bold")}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {p.current && (
                <tr>
                  <td className={cell}>파일</td>
                  <td className={cn(cell, "break-all")}>
                    {p.current.file_name}
                    <div className="text-[10px] text-slate-400">{p.current.datetime} (한국 시간)</div>
                  </td>
                  <td className={cn(cell, "break-all")}>{p.file_name}</td>
                </tr>
              )}
              {TOTALS.filter(([k]) => k in p.totals).map(([k, label]) => (
                <tr key={k} className="tabular-nums">
                  <td className={cell}>{label}</td>
                  {p.current && <td className={cell}>{fmtInt(p.current.totals[k] ?? 0)}</td>}
                  <td className={cn(cell, p.current && p.current.totals[k] !== p.totals[k] && "font-bold text-blue")}>
                    {fmtInt(p.totals[k])}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {p?.notices.map((n) => (
        <div key={n} className="mt-2 font-semibold text-slate-500">
          {n}
        </div>
      ))}
      {double && (
        <div className="mt-2 font-semibold text-red">같은 종류와 학교 구분의 파일이 두 개입니다. 하나를 빼 주세요.</div>
      )}
      {p && p.warnings.length > 0 && (
        <div className="mt-2 rounded-md border border-amber/60 bg-amber-lt px-2.5 py-2 font-semibold text-amber-ink">
          {p.warnings.map((w) => (
            <div key={w}>{w}</div>
          ))}
          <label className="mt-1.5 flex cursor-pointer items-center gap-2 font-bold">
            <input
              type="checkbox"
              checked={item.acknowledged}
              disabled={busy}
              onChange={(e) => onPatch({ acknowledged: e.target.checked })}
              className="h-[14px] w-[14px] accent-[var(--blue)]"
            />
            위 내용을 확인했고 그대로 반영합니다
          </label>
        </div>
      )}
    </div>
  );
}
