"use client";

import * as React from "react";

import { HiddenEntries } from "@/components/common/hidden-entries";
import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { Pill } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { termLabel } from "@/components/ieqas/format";
import { LoadState } from "@/components/ieqas/indicator-shell";
import {
  getMissingAll,
  postSupplement,
  revertSupplement,
  SupplementRefused,
  type MissingAll,
  type HiddenInput,
  type MissingRow,
  type MissingSource,
  type SavedInput,
  type SupplementItem,
} from "@/lib/api/ieqas-inputs";
import { cn } from "@/lib/utils";
import { useClosedYear, useYear } from "@/stores/year-store";

const SOURCES: { source: MissingSource; title: string; optional?: boolean }[] = [
  { source: "1", title: "학생 기본정보 (양식 1)" },
  { source: "6", title: "등록금·장학금 (양식 6)" },
  { source: "9", title: "법령교육 운영 (양식 9)" },
  { source: "10", title: "내국인 집계" },
  { source: "6", title: "확인할 항목 (양식 6)", optional: true },
];

const YN = ["Y", "N"];

/** How each fillable field is typed. Choices follow the official form columns (ieqas/uploads/forms.py). */
type FieldInput =
  | { kind: "select"; options: string[] }
  | { kind: "date" }
  | { kind: "number"; unit: string }
  | { kind: "text"; placeholder: string };

const FIELD_INPUT: Record<string, FieldInput> = {
  program_level: { kind: "select", options: ["학부", "전문학사", "석사", "박사", "석박사통합", "전문기술석사"] },
  admission_kind: { kind: "select", options: ["신입", "편입", "재입학"] },
  entry_track: { kind: "select", options: ["1.한국어트랙-비예체능계열", "2.한국어트랙-예체능계열", "3.영어트랙"] },
  admission_term: { kind: "text", placeholder: "예: {year}년도 1학기" },
  enrollment_status: { kind: "select", options: ["재학", "휴학", "자퇴", "제적", "졸업", "수료"] },
  status_changed_on: { kind: "date" },
  billed_amount: { kind: "number", unit: "원" },
  refunded: { kind: "select", options: YN },
  payment_method: { kind: "select", options: ["완납", "분할", "일부"] },
  returned_on: { kind: "date" },
  scholarship_type: {
    kind: "select",
    options: ["교내", "성적우수", "저소득층", "근로", "교직원", "기타", "외국인전형", "교외", "생활비성"],
  },
  scholarship_confirmed: { kind: "select", options: YN },
  scholarship_settled: { kind: "select", options: YN },
  edu_date: { kind: "date" },
  minutes: { kind: "number", unit: "분" },
};

const ROW_LIMIT = 300;

/** WO-H5: what holds an indicator back, apart from what may stay blank */
const leftText = (d: MissingAll) => `확정을 막는 항목 ${d.count}건 · 선택 입력 ${d.optional.length}건 남음`;

const target = ({ source, field, student_no, semester, program_id }: MissingRow | SavedInput) => ({
  source,
  field,
  student_no,
  semester,
  program_id,
});

function shownValue(v: HiddenInput["value"]): string {
  return typeof v === "boolean" ? (v ? "Y" : "N") : v === null ? "—" : String(v);
}

function rowKey(r: MissingRow): string {
  return [r.source, r.field, r.student_no ?? "", r.semester ?? "", r.program_id ?? ""].join("|");
}

function ValueInput({
  field,
  value,
  onChange,
  disabled,
  invalid,
}: {
  field: string;
  value: string;
  onChange: (v: string) => void;
  disabled?: boolean;
  invalid?: boolean;
}) {
  const year = useYear();
  const spec = FIELD_INPUT[field] ?? { kind: "text", placeholder: "" };
  const cls = cn(
    "h-8 w-full min-w-[150px] rounded-md border bg-amber-lt px-2 text-[12px] font-semibold text-slate-800 outline-none focus:border-blue focus:bg-white",
    invalid ? "border-red" : "border-slate-200",
  );
  if (spec.kind === "select") {
    return (
      <select className={cls} value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled}>
        <option value="">선택</option>
        {spec.options.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
    );
  }
  if (spec.kind === "date") {
    return <input type="date" className={cls} value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled} />;
  }
  if (spec.kind === "number") {
    return (
      <div className="flex items-center gap-1">
        <input
          className={cn(cls, "text-right tabular-nums")}
          inputMode="numeric"
          value={value === "" ? "" : Number(value).toLocaleString("ko-KR")}
          onChange={(e) => onChange(e.target.value.replace(/\D/g, ""))}
          disabled={disabled}
        />
        <span className="text-[11px] font-semibold text-slate-400">{spec.unit}</span>
      </div>
    );
  }
  return (
    <input
      className={cls}
      value={value}
      placeholder={spec.placeholder.replace("{year}", String(year))}
      onChange={(e) => onChange(e.target.value)}
      disabled={disabled}
    />
  );
}

/** Fill one value into every empty cell of a field in the group (e.g. 300 students without 입학유형). */
function BulkFill({
  fields,
  labels,
  onFill,
  disabled,
}: {
  fields: string[];
  labels: Record<string, string>;
  onFill: (field: string, value: string) => void;
  disabled?: boolean;
}) {
  const [field, setField] = React.useState(fields[0] ?? "");
  const [value, setValue] = React.useState("");
  React.useEffect(() => {
    if (!fields.includes(field)) setField(fields[0] ?? "");
  }, [fields, field]);
  if (fields.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 text-[11.5px] font-semibold text-slate-500">
      일괄 채우기
      <select
        className="h-8 rounded-md border border-slate-200 bg-white px-2 text-[12px] font-semibold text-slate-700"
        value={field}
        onChange={(e) => {
          setField(e.target.value);
          setValue("");
        }}
        disabled={disabled}
      >
        {fields.map((f) => (
          <option key={f} value={f}>
            {labels[f] ?? f}
          </option>
        ))}
      </select>
      <div className="w-[200px]">
        <ValueInput field={field} value={value} onChange={setValue} disabled={disabled} />
      </div>
      <button
        type="button"
        disabled={disabled || !value}
        onClick={() => onFill(field, value)}
        className="rounded-lg border border-slate-200 px-3 py-[5px] text-[11.5px] font-bold text-slate-600 hover:border-blue-md disabled:opacity-50"
      >
        선택하지 않은 칸에만 채우기
      </button>
      <span className="text-[10.5px] font-medium text-slate-400">이미 고른 칸은 바꾸지 않습니다</span>
    </div>
  );
}

/** 저장한 항목 (WO-H4), folded: look at what was saved, change it, or put it back to "선택". */
function SavedItems({
  items,
  locked,
  onChange,
}: {
  items: SavedInput[];
  locked: boolean;
  onChange: (item: SavedInput, value: string | null) => Promise<void>;
}) {
  const [edited, setEdited] = React.useState<Record<string, string>>({});
  const [all, setAll] = React.useState(false);
  const button =
    "rounded-lg border border-slate-200 px-2.5 py-[5px] text-[11px] font-bold text-slate-600 hover:border-blue-md disabled:opacity-40";
  const drop = (id: string) => setEdited((cur) => Object.fromEntries(Object.entries(cur).filter(([k]) => k !== id)));
  return (
    <details className="mt-4 rounded-xl border border-slate-200 bg-white px-5 py-3.5">
      <summary className="cursor-pointer text-[13px] font-bold text-slate-800">저장한 항목 {items.length}건</summary>
      <div className="mt-1 text-[11.5px] font-medium leading-[1.6] text-slate-500">
        값을 바꾸고 저장하거나 &ldquo;선택으로 되돌리기&rdquo;를 누르면 파일 값 또는 기본 규칙(납부방식 완납, 복학일은 학적변동일)으로
        봅니다. 바꾼 내용은 감사 로그에 남습니다.
      </div>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full min-w-max border-collapse text-[12px]">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              {["학번", "이름", "학기", "항목", "저장한 값", "저장한 사람 · 시각", "고치기"].map((h) => (
                <th key={h} className="border-b border-slate-200 px-2.5 py-1.5 text-left font-bold">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(all ? items : items.slice(0, ROW_LIMIT)).map((s) => {
              const value = edited[s.id] ?? s.value;
              return (
                <tr key={s.id} className="border-b border-slate-100">
                  <td className="px-2.5 py-1.5 font-semibold tabular-nums text-slate-700">{s.student_no ?? s.program_id}</td>
                  <td className="px-2.5 py-1.5">{s.name ?? "—"}</td>
                  <td className="px-2.5 py-1.5">{s.semester ? termLabel(s.semester) : "—"}</td>
                  <td className="px-2.5 py-1.5 font-semibold text-slate-600">{s.label}</td>
                  <td className="px-2.5 py-1">
                    <ValueInput
                      field={s.field}
                      value={value}
                      onChange={(v) => setEdited((cur) => ({ ...cur, [s.id]: v }))}
                      disabled={locked}
                    />
                  </td>
                  <td className="px-2.5 py-1.5 text-[11.5px] text-slate-500">
                    {s.saved_by ?? "—"} · {s.saved_at}
                  </td>
                  <td className="whitespace-nowrap px-2.5 py-1">
                    <button
                      type="button"
                      disabled={locked || value === s.value || !value.trim()}
                      onClick={() => onChange(s, value.trim()).then(() => drop(s.id))}
                      className={cn(button, "mr-1.5")}
                    >
                      저장
                    </button>
                    <button type="button" disabled={locked} onClick={() => onChange(s, null).then(() => drop(s.id))} className={button}>
                      선택으로 되돌리기
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {items.length > ROW_LIMIT && !all && (
        <button type="button" onClick={() => setAll(true)} className="mt-2 text-[11.5px] font-bold text-blue hover:underline">
          나머지 {items.length - ROW_LIMIT}건 더 보기
        </button>
      )}
    </details>
  );
}

/** 보완 입력 (X-03, WO-18): fill the 미입력 items that hold indicators at 확정 불가, all or nothing. */
export default function SupplementPage() {
  const [data, setData] = React.useState<MissingAll | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [values, setValues] = React.useState<Record<string, string>>({});
  const [problems, setProblems] = React.useState<Record<string, string>>({});
  const [filter, setFilter] = React.useState<string>("");
  const [saving, setSaving] = React.useState(false);
  const locked = useClosedYear() !== null || saving;
  const [message, setMessage] = React.useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const [showAll, setShowAll] = React.useState<Record<string, boolean>>({});

  const load = React.useCallback(() => {
    setError(null);
    getMissingAll()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "불러오지 못했습니다."));
  }, []);
  React.useEffect(load, [load]);

  const labels = React.useMemo(() => {
    const out: Record<string, string> = {};
    for (const r of data?.items ?? []) r.indicators.forEach((k, i) => (out[k] = r.indicator_labels[i] ?? k));
    return out;
  }, [data]);

  const fieldLabel = (source: string, field: string) => data?.fields?.[source]?.[field] ?? field;
  const optional = data?.optional ?? [];
  const visible = (data?.items ?? []).filter((r) => !filter || r.indicators.includes(filter));
  const filled = [...(data?.items ?? []), ...optional].filter((r) => (values[rowKey(r)] ?? "").trim() !== "");

  function show(res: Awaited<ReturnType<typeof postSupplement>>, done: string) {
    setData(res);
    setMessage({
      tone: res.ieqas?.ok === false ? "err" : "ok",
      text:
        res.ieqas?.ok === false
          ? `${done} 다시 계산하지 못했습니다: ${res.ieqas.error ?? ""}`
          : `${done} 다시 계산했습니다${res.ieqas?.label ? ` · ${res.ieqas.label}` : ""}. ${leftText(res)}.`,
    });
  }

  /** a changed value of 저장한 항목, or "선택으로 되돌리기" (value null) */
  async function change(item: SavedInput, value: string | null): Promise<void> {
    setSaving(true);
    setMessage(null);
    try {
      if (value === null) show(await revertSupplement(item.id), "1건을 선택으로 되돌렸습니다.");
      else show(await postSupplement([{ ...target(item), value }]), "1건을 저장했습니다.");
    } catch (e) {
      const text = e instanceof SupplementRefused ? e.problems[0]?.message : e instanceof Error ? e.message : null;
      setMessage({ tone: "err", text: text ?? "저장하지 못했습니다." });
    } finally {
      setSaving(false);
    }
  }

  async function save() {
    if (filled.length === 0) return;
    const keys = filled.map(rowKey);
    const items: SupplementItem[] = filled.map((r) => ({ ...target(r), value: values[rowKey(r)].trim() }));
    setSaving(true);
    setMessage(null);
    setProblems({});
    try {
      const res = await postSupplement(items);
      setValues({});
      show(res, `${res.updated}건을 저장했습니다.`);
    } catch (e) {
      if (e instanceof SupplementRefused) {
        const byKey: Record<string, string> = {};
        e.problems.forEach((p) => {
          if (keys[p.index]) byKey[keys[p.index]] = p.message;
        });
        setProblems(byKey);
        setMessage({ tone: "err", text: `${e.problems.length}건을 저장할 수 없어 아무것도 저장하지 않았습니다. 빨간 칸을 고치세요.` });
      } else {
        setMessage({ tone: "err", text: e instanceof Error ? e.message : "저장하지 못했습니다." });
      }
    } finally {
      setSaving(false);
    }
  }

  const messageLine = message && (
    <span className={cn("block w-full text-[11.5px] font-semibold", message.tone === "ok" ? "text-green" : "text-red")}>
      {message.text}
    </span>
  );

  return (
    <>
      <PageHeader
        title="보완 입력"
        subtitle="미입력 항목을 채우면 확정 불가가 풀립니다 (재업로드하면 이 입력은 파일 값으로 바뀝니다)"
      />
      <LoadState error={error} loading={!data && !error} />
      {data && (
        <SectionCard className="mb-4">
          <div className={cn("text-[15px] font-bold", data.count > 0 ? "text-orange" : "text-slate-800")}>{leftText(data)}</div>
          <div className="mt-1 text-[11.5px] font-medium text-slate-500">납부방식·복학일은 비워 두어도 지표는 확정됩니다.</div>
        </SectionCard>
      )}
      {data && data.hidden.length > 0 && (
        <HiddenEntries
          className="mb-4"
          what="보완 입력"
          rows={data.hidden.map((h) => [h.student_no ?? h.program_id ?? "—", h.semester ?? "—", h.label, shownValue(h.value)])}
          columns={["학번·프로그램ID", "학기", "항목", "입력값"]}
        />
      )}

      {data && data.count + optional.length > 0 && (
        <>
          {data.count > 0 && <div className="mb-4 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setFilter("")}
              className={cn(
                "rounded-full px-3 py-1 text-[12px] font-bold",
                filter === "" ? "bg-blue text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200",
              )}
            >
              전체 {data.count}
            </button>
            {Object.entries(data.by_indicator).map(([key, n]) => (
              <button
                key={key}
                type="button"
                onClick={() => setFilter(filter === key ? "" : key)}
                className={cn(
                  "rounded-full px-3 py-1 text-[12px] font-bold",
                  filter === key ? "bg-blue text-white" : "bg-orange-lt text-orange hover:opacity-80",
                )}
              >
                {labels[key] ?? key} {n}
              </button>
            ))}
          </div>}

          {SOURCES.map(({ source, title, optional: isOptional }) => {
            const section = isOptional ? `${source}-optional` : source;
            const rows = isOptional ? optional : visible.filter((r) => r.source === source);
            if (rows.length === 0) return null;
            if (source === "10") {
              return (
                <SectionCard key={source} title={title} className="mb-4">
                  <Notice tone="warn" className="mt-0">
                    내국인 집계가 없는 학기: {rows.map((r) => termLabel(r.semester)).join(", ")}.{" "}
                    <Link href="/dashboard/settings" className="font-bold underline">
                      대학 기준 설정
                    </Link>
                    의 내국인 집계에서 입력하세요.
                  </Notice>
                </SectionCard>
              );
            }
            const fields = Array.from(new Set(rows.map((r) => r.field)));
            const shown = showAll[section] ? rows : rows.slice(0, ROW_LIMIT);
            return (
              <SectionCard
                key={section}
                title={title}
                className="mb-4"
                action={<span className="text-[11.5px] font-semibold text-slate-400">{rows.length}건</span>}
              >
                {isOptional && (
                  <Notice tone="info" className="mb-3 mt-0">
                    비워 두어도 지표는 확정됩니다. 납부방식이 비어 있으면 완납으로, 복학일이 비어 있으면 양식 1의 학적변동일로 봅니다. 분할·일부
                    납부한 학생과, 기준학기보다 먼저 납부하고 복학한 학생만 입력하세요.
                  </Notice>
                )}
                <div className="mb-3">
                  <BulkFill
                    fields={fields}
                    labels={Object.fromEntries(fields.map((f) => [f, fieldLabel(source, f)]))}
                    disabled={locked}
                    onFill={(field, value) =>
                      setValues((cur) => {
                        const next = { ...cur };
                        for (const r of rows) {
                          const k = rowKey(r);
                          if (r.field === field && !(next[k] ?? "").trim()) next[k] = value;
                        }
                        return next;
                      })
                    }
                  />
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-max border-collapse text-[12px]">
                    <thead className="bg-slate-50 text-slate-500">
                      <tr>
                        {[source === "9" ? "프로그램ID" : "학번", ...(source === "9" ? [] : ["이름"]),
                          ...(source === "6" ? ["학기"] : []), "항목", "입력", ...(isOptional ? [] : ["막는 지표"])].map((h) => (
                          <th key={h} className="border-b border-slate-200 px-2.5 py-1.5 text-left font-bold">
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {shown.map((r) => {
                        const k = rowKey(r);
                        const problem = problems[k];
                        return (
                          <tr key={k} className={cn("border-b border-slate-100 align-top", problem && "bg-red-lt")}>
                            <td className="px-2.5 py-1.5 font-semibold tabular-nums text-slate-700">
                              {source === "9" ? r.program_id : r.student_no}
                            </td>
                            {source !== "9" && <td className="px-2.5 py-1.5">{r.name ?? "—"}</td>}
                            {source === "6" && <td className="px-2.5 py-1.5">{termLabel(r.semester)}</td>}
                            <td className="px-2.5 py-1.5 font-semibold text-slate-600">{fieldLabel(source, r.field)}</td>
                            <td className="px-2.5 py-1">
                              <ValueInput
                                field={r.field}
                                value={values[k] ?? ""}
                                onChange={(v) => {
                                  setValues((cur) => ({ ...cur, [k]: v }));
                                  if (problem) setProblems((cur) => ({ ...cur, [k]: "" }));
                                }}
                                disabled={locked}
                                invalid={!!problem}
                              />
                              {problem && <div className="mt-1 text-[11px] font-semibold text-red">{problem}</div>}
                            </td>
                            {!isOptional && (
                              <td className="px-2.5 py-1.5">
                                <div className="flex flex-wrap gap-1">
                                  {r.indicator_labels.map((l) => (
                                    <Pill key={l} tone="orange">
                                      {l}
                                    </Pill>
                                  ))}
                                </div>
                              </td>
                            )}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {rows.length > ROW_LIMIT && !showAll[section] && (
                  <button
                    type="button"
                    onClick={() => setShowAll((cur) => ({ ...cur, [section]: true }))}
                    className="mt-2 text-[11.5px] font-bold text-blue hover:underline"
                  >
                    나머지 {rows.length - ROW_LIMIT}건 더 보기
                  </button>
                )}
              </SectionCard>
            );
          })}

          <div className="sticky bottom-0 z-10 -mx-1 flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white/95 px-4 py-3 shadow-[0_-2px_8px_rgba(16,24,40,.06)] backdrop-blur">
            <button
              type="button"
              onClick={save}
              disabled={locked || filled.length === 0}
              className="rounded-lg bg-blue px-4 py-[7px] text-[12px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {saving ? "저장 중…" : `저장 (${filled.length}건)`}
            </button>
            <button
              type="button"
              onClick={() => {
                setValues({});
                setProblems({});
                setMessage(null);
              }}
              disabled={locked || filled.length === 0}
              className="rounded-lg border border-slate-200 px-4 py-[7px] text-[12px] font-bold text-slate-600 hover:border-blue-md disabled:opacity-50"
            >
              취소
            </button>
            <span className="text-[11px] font-medium text-slate-500">
              채운 항목만 보냅니다. 하나라도 틀리면 아무것도 저장하지 않습니다. 변경은 감사 로그에 남습니다.
            </span>
            {messageLine}
          </div>
        </>
      )}
      {data && data.count + optional.length === 0 && messageLine && <div className="mb-4 px-1">{messageLine}</div>}
      {data && data.saved.length > 0 && <SavedItems items={data.saved} locked={locked} onChange={change} />}
    </>
  );
}
