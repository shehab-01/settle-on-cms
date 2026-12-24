"use client";

import * as React from "react";

import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { Pill, type PillTone } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { DropoutClaimGuide } from "@/components/ieqas/help-tip";
import { fmtInt, fmtRatio } from "@/components/ieqas/format";
import { LoadState, schoolLine, useSchool } from "@/components/ieqas/indicator-shell";
import {
  deleteDisclosureEvidence,
  downloadDisclosureEvidence,
  EVIDENCE_ACCEPT,
  EVIDENCE_MAX_MB,
  FILE_KIND_LABEL,
  getCompare,
  getDisclosures,
  getImports,
  getSchoolNames,
  importDisclosure,
  putDisclosure,
  putSchoolNames,
  SCHOOL_LEVEL_LABEL,
  setMismatchReason,
  uploadDisclosureEvidence,
  type CompareEntry,
  type DisclosureCompareFull,
  type DisclosureImportRow,
  type DisclosureIndicator,
  type SchoolNames,
  type StoredDisclosures,
} from "@/lib/api/ieqas-inputs";
import { useAuthStore } from "@/stores/auth-store";
import { cn } from "@/lib/utils";

const INDICATORS: { key: DisclosureIndicator; label: string; form: string }[] = [
  { key: "lang_enrolled", label: "언어 재학 (소명 전)", form: "4-바-1" },
  { key: "dropout", label: "중도탈락", form: "4-바-2" },
];

const STATUS: Record<CompareEntry["status"], { text: string; tone: PillTone }> = {
  match: { text: "일치", tone: "green" },
  mismatch: { text: "불일치", tone: "red" },
  missing: { text: "공시값 없음", tone: "orange" },
  not_applicable: { text: "해당 없음", tone: "slate" },
};

const input =
  "h-8 w-full rounded-md border border-slate-200 bg-white px-2 text-[12px] font-semibold text-slate-800 outline-none focus:border-blue disabled:bg-slate-50";
const button =
  "rounded-lg bg-blue px-3.5 py-[6px] text-[12px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50";
const ghost =
  "rounded-lg border border-slate-200 px-3 py-[5px] text-[11.5px] font-bold text-slate-600 hover:border-blue-md disabled:opacity-50";

type Msg = { tone: "ok" | "err"; text: string } | null;

function Message({ msg }: { msg: Msg }) {
  if (!msg) return null;
  return (
    <div className={cn("mt-2 text-[11.5px] font-semibold", msg.tone === "ok" ? "text-green" : "text-red")}>{msg.text}</div>
  );
}

function errText(e: unknown, fallback: string): string {
  return e instanceof Error ? e.message : fallback;
}

function signed(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return n > 0 ? `+${fmtInt(n)}` : fmtInt(n);
}

// ───────────── 불러오기 ─────────────

function ImportCard({
  imports,
  onImported,
}: {
  imports: DisclosureImportRow[];
  onImported: (compare: DisclosureCompareFull, text: string) => void;
}) {
  const [file, setFile] = React.useState<File | null>(null);
  const [level, setLevel] = React.useState("");
  const [titleYear, setTitleYear] = React.useState("");
  const [schoolName, setSchoolName] = React.useState("");
  const [showOptions, setShowOptions] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<Msg>(null);
  const fileRef = React.useRef<HTMLInputElement>(null);

  async function run() {
    if (!file) return;
    setBusy(true);
    setMsg(null);
    try {
      const res = await importDisclosure(file, {
        school_level: level || undefined,
        title_year: titleYear ? Number(titleYear) : undefined,
        school_name: schoolName.trim() || undefined,
      });
      const imp = res.import;
      const text = `${imp.file_name}: ${FILE_KIND_LABEL[imp.file_kind]} · ${SCHOOL_LEVEL_LABEL[imp.school_level]} · 기준연도 ${imp.base_year} (${imp.matched_rows.length}행 합산)`;
      setMsg({ tone: "ok", text: `가져왔습니다. ${text}` });
      setFile(null);
      if (fileRef.current) fileRef.current.value = "";
      onImported(res.compare, text);
    } catch (e) {
      const text = errText(e, "가져오지 못했습니다.");
      setMsg({ tone: "err", text });
      // 학교명·연도·구분을 못 찾은 경우: 옵션을 열어 다시 시도하게 한다
      if (/학교명|행이 없습니다|연도|구분|열 구성/.test(text)) setShowOptions(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <SectionCard title="대학알리미 공시값 불러오기" className="mb-4">
      <div className="flex flex-wrap items-center gap-2">
        <input
          ref={fileRef}
          type="file"
          accept=".xlsx,.xls,.csv"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="text-[12px] file:mr-2 file:rounded-md file:border-0 file:bg-blue-lt file:px-3 file:py-1.5 file:text-[12px] file:font-bold file:text-blue"
          disabled={busy}
        />
        <button type="button" onClick={run} disabled={!file || busy} className={button}>
          {busy ? "가져오는 중…" : "가져오기"}
        </button>
        <button type="button" onClick={() => setShowOptions((v) => !v)} className={ghost}>
          {showOptions ? "옵션 닫기" : "옵션"}
        </button>
      </div>
      <div className="mt-2 text-[11px] font-medium text-slate-500">
        4-바-1 · 4-바-2 파일 (xlsx · csv). 대학과 대학원 파일은 학교명으로 합산합니다. 같은 구분의 파일을 다시 올리면 바뀝니다.
      </div>
      {showOptions && (
        <div className="mt-3 grid grid-cols-1 gap-2 rounded-lg bg-slate-50 p-3 sm:grid-cols-3">
          <label className="flex flex-col gap-1 text-[11px] font-bold text-slate-500">
            학교 구분
            <select className={input} value={level} onChange={(e) => setLevel(e.target.value)} disabled={busy}>
              <option value="">자동 판별</option>
              {Object.entries(SCHOOL_LEVEL_LABEL).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-[11px] font-bold text-slate-500">
            공시 연도 (제목)
            <input
              className={input}
              inputMode="numeric"
              placeholder="자동 (제목에서 읽음)"
              value={titleYear}
              onChange={(e) => setTitleYear(e.target.value.replace(/\D/g, ""))}
              disabled={busy}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] font-bold text-slate-500">
            파일의 학교명
            <input
              className={input}
              placeholder="비우면 우리 학교명"
              value={schoolName}
              onChange={(e) => setSchoolName(e.target.value)}
              disabled={busy}
            />
          </label>
        </div>
      )}
      <Message msg={msg} />

      {imports.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-max border-collapse text-[12px]">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                {["파일", "종류", "구분", "공시 / 기준연도", "합산 행", "가져온 때"].map((h) => (
                  <th key={h} className="border-b border-slate-200 px-2.5 py-1.5 text-left font-bold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {imports.map((r) => (
                <tr key={r.id} className="border-b border-slate-100">
                  <td className="px-2.5 py-1.5 font-semibold text-slate-700">{r.file_name}</td>
                  <td className="px-2.5 py-1.5">{FILE_KIND_LABEL[r.file_kind] ?? r.file_kind}</td>
                  <td className="px-2.5 py-1.5">{SCHOOL_LEVEL_LABEL[r.school_level] ?? r.school_level}</td>
                  <td className="px-2.5 py-1.5 tabular-nums">
                    {r.title_year} / {r.base_year}
                  </td>
                  <td className="px-2.5 py-1.5 tabular-nums">{r.matched_rows.length}</td>
                  <td className="px-2.5 py-1.5 text-slate-500">{r.created_at?.slice(0, 16).replace("T", " ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SectionCard>
  );
}

// ───────────── 대조 결과 ─────────────

function CompareTable({ compare }: { compare: DisclosureCompareFull }) {
  const rows: React.ReactNode[] = [];
  for (const ind of INDICATORS) {
    const entry = compare[ind.key];
    if (!entry) continue;
    if (entry.status === "missing" || entry.status === "not_applicable") {
      rows.push(
        <tr key={ind.key} className="border-b border-slate-100">
          <td className="px-2.5 py-2 font-semibold text-slate-700">
            {ind.label}
            {entry.base_year ? <span className="ml-1 text-slate-400">({entry.base_year})</span> : null}
          </td>
          <td className="px-2.5 py-2 text-slate-400" colSpan={3}>
            {entry.status === "missing" ? `${ind.form} 공시값을 불러오거나 직접 입력하세요` : "이 학교 유형·트랙에는 대조하지 않습니다"}
          </td>
          <td className="px-2.5 py-2">
            <Pill tone={STATUS[entry.status].tone}>{STATUS[entry.status].text}</Pill>
          </td>
          <td className="px-2.5 py-2 text-slate-400">—</td>
        </tr>,
      );
      continue;
    }
    const unit = "명";
    for (const item of entry.items) {
      rows.push(
        <tr key={`${ind.key}-${item.field}`} className={cn("border-b border-slate-100", !item.match && "bg-red-lt")}>
          <td className="px-2.5 py-2 font-semibold text-slate-700">
            {ind.label} <span className="font-medium text-slate-500">· {item.label}</span>
          </td>
          <td className="px-2.5 py-2 text-right tabular-nums">{item.settleon === null ? "—" : `${fmtInt(item.settleon)}${unit}`}</td>
          <td className="px-2.5 py-2 text-right tabular-nums">
            {item.disclosure === null ? "—" : `${fmtInt(item.disclosure)}${unit}`}
          </td>
          <td className={cn("px-2.5 py-2 text-right tabular-nums", item.diff ? "font-bold text-red" : "")}>
            {item.diff === null ? "—" : `${signed(item.diff)}${item.diff ? unit : ""}`}
          </td>
          <td className="px-2.5 py-2">
            <Pill tone={item.match ? "green" : "red"}>{item.match ? "일치" : "불일치"}</Pill>
          </td>
          <td className="px-2.5 py-2 text-[11.5px] font-semibold">
            {item.match ? (
              <span className="text-slate-500">확인 완료</span>
            ) : (
              <a href={`#mismatch-${ind.key}`} className="text-blue hover:underline">
                소명 사유 입력
              </a>
            )}
          </td>
        </tr>,
      );
    }
    if (ind.key === "lang_enrolled" && (entry.settleon_ratio || entry.disclosure_ratio)) {
      const same = entry.settleon_ratio !== null && entry.settleon_ratio === entry.disclosure_ratio;
      rows.push(
        <tr key="lang-ratio" className="border-b border-slate-200 bg-slate-50/60">
          <td className="px-2.5 py-2 font-bold text-slate-700">{ind.label} · 충족률</td>
          <td className="px-2.5 py-2 text-right font-bold tabular-nums">
            {entry.settleon_ratio ? `${fmtRatio(entry.settleon_ratio)}%` : "—"}
          </td>
          <td className="px-2.5 py-2 text-right font-bold tabular-nums">
            {entry.disclosure_ratio ? `${fmtRatio(entry.disclosure_ratio)}%` : "—"}
          </td>
          <td className="px-2.5 py-2 text-right tabular-nums">
            {entry.settleon_ratio && entry.disclosure_ratio
              ? `${(Number(entry.settleon_ratio) - Number(entry.disclosure_ratio)).toFixed(2)}%p`
              : "—"}
          </td>
          <td className="px-2.5 py-2">
            <Pill tone={same ? "green" : "red"}>{same ? "일치" : "불일치"}</Pill>
          </td>
          <td className="px-2.5 py-2" />
        </tr>,
      );
    }
  }
  return (
    <SectionCard title="대조 결과" className="mb-4">
      <div className="overflow-x-auto">
        <table className="w-full min-w-max border-collapse text-[12px]">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              {["지표", "SettleOn 값", "공시값", "차이", "상태", "조치"].map((h, i) => (
                <th
                  key={h}
                  className={cn("border-b border-slate-200 px-2.5 py-1.5 font-bold", i >= 1 && i <= 3 ? "text-right" : "text-left")}
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
      </div>
      <div className="mt-2 text-[11px] font-medium text-slate-500">
        SettleOn 값: 언어 재학은 소명 전 서식 칸, 중도탈락은 학생 명단을 다시 센 값입니다.
      </div>
      <Notice tone="danger">
        공시와 다른 값을 사유 없이 제출하면 인증 철회 사유가 될 수 있습니다. 사유와 증빙을 반드시 입력하세요.
      </Notice>
    </SectionCard>
  );
}

// ───────────── 불일치 소명 ─────────────

function MismatchCard({
  indicator,
  label,
  entry,
  onChange,
}: {
  indicator: DisclosureIndicator;
  label: string;
  entry: CompareEntry;
  onChange: (compare: DisclosureCompareFull) => void;
}) {
  const [reason, setReason] = React.useState(entry.reason ?? "");
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<Msg>(null);
  const fileRef = React.useRef<HTMLInputElement>(null);

  React.useEffect(() => setReason(entry.reason ?? ""), [entry.reason]);

  async function act(fn: () => Promise<DisclosureCompareFull>, ok: string) {
    setBusy(true);
    setMsg(null);
    try {
      onChange(await fn());
      setMsg({ tone: "ok", text: ok });
    } catch (e) {
      setMsg({ tone: "err", text: errText(e, "처리하지 못했습니다.") });
    } finally {
      setBusy(false);
    }
  }

  function attach(file: File | undefined) {
    if (!file || entry.base_year === undefined) return;
    if (file.size > EVIDENCE_MAX_MB * 1024 * 1024) {
      setMsg({ tone: "err", text: `증빙 파일은 ${EVIDENCE_MAX_MB}MB까지 올릴 수 있습니다.` });
      return;
    }
    act(() => uploadDisclosureEvidence(indicator, entry.base_year as number, file), "증빙을 첨부했습니다.").finally(() => {
      if (fileRef.current) fileRef.current.value = "";
    });
  }

  const evidence = entry.evidence ?? [];
  const pending = entry.status === "mismatch" && (!entry.reason || evidence.length === 0);

  return (
    <div id={`mismatch-${indicator}`} className="mb-3 scroll-mt-20 rounded-lg border border-slate-200 p-4 last:mb-0">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-[13px] font-bold text-slate-800">{label}</span>
        {entry.base_year && <span className="text-[11.5px] font-semibold text-slate-400">기준연도 {entry.base_year}</span>}
        <Pill tone={STATUS[entry.status].tone}>{STATUS[entry.status].text}</Pill>
        {pending && <Pill tone="amber">사유·증빙 필요</Pill>}
      </div>
      <label className="block text-[11.5px] font-bold text-slate-500">
        사유 입력
        <textarea
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          rows={2}
          placeholder="예: 2학기 미만 수료자 2명 제외 (성적증명서 첨부)"
          className="mt-1 w-full rounded-md border border-slate-200 bg-amber-lt px-2.5 py-2 text-[12.5px] font-medium text-slate-800 outline-none focus:border-blue focus:bg-white"
          disabled={busy}
        />
      </label>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <button
          type="button"
          className={button}
          disabled={busy || reason.trim() === (entry.reason ?? "")}
          onClick={() => act(() => setMismatchReason(indicator, reason), "사유를 저장했습니다.")}
        >
          사유 저장
        </button>
        <input
          ref={fileRef}
          type="file"
          accept={EVIDENCE_ACCEPT}
          className="hidden"
          onChange={(e) => attach(e.target.files?.[0])}
        />
        <button type="button" className={ghost} disabled={busy} onClick={() => fileRef.current?.click()}>
          증빙 첨부
        </button>
        <span className="text-[11px] font-medium text-slate-400">pdf · 이미지 · hwp · 오피스 · zip, {EVIDENCE_MAX_MB}MB까지</span>
      </div>
      {evidence.length > 0 && (
        <ul className="mt-2 space-y-1">
          {evidence.map((f) => (
            <li key={f.id} className="flex items-center gap-2 text-[12px]">
              <button
                type="button"
                onClick={() => downloadDisclosureEvidence(f).catch((e) => setMsg({ tone: "err", text: errText(e, "내려받지 못했습니다.") }))}
                className="font-semibold text-blue hover:underline"
              >
                {f.file_name}
              </button>
              <span className="text-slate-400">{Math.max(1, Math.round(f.size_bytes / 1024)).toLocaleString("ko-KR")}KB</span>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(`${f.file_name} 증빙을 삭제할까요?`)) {
                    act(() => deleteDisclosureEvidence(f.id), "증빙을 삭제했습니다.");
                  }
                }}
                className="text-[11px] font-bold text-slate-400 hover:text-red"
              >
                삭제
              </button>
            </li>
          ))}
        </ul>
      )}
      <Message msg={msg} />
    </div>
  );
}

// ───────────── 직접 입력 ─────────────

const LANG_FIELDS: [string, string][] = [
  ["enrolled", "유학생 수"],
  ["topik", "TOPIK"],
  ["english_track", "영어트랙"],
  ["english_country", "영어권"],
];
const DROPOUT_FIELDS: [string, string][] = [
  ["enrolled", "재적"],
  ["dropped", "중도탈락"],
  ["claimed_enrolled", "소명 후 재적 (C-1)"],
  ["claimed_dropped", "소명 후 탈락 (C-1)"],
];

function ManualEntry({
  stored,
  compare,
  hasGrad,
  onSaved,
}: {
  stored: StoredDisclosures;
  compare: DisclosureCompareFull;
  hasGrad: boolean;
  onSaved: () => void;
}) {
  const [open, setOpen] = React.useState(false);
  const [indicator, setIndicator] = React.useState<DisclosureIndicator>("dropout");
  const [values, setValues] = React.useState<Record<string, string>>({});
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<Msg>(null);

  const fields: [string, string][] =
    indicator === "dropout"
      ? DROPOUT_FIELDS
      : LANG_FIELDS.flatMap(([f, l]) => [
          [`${f}_degree`, `${l} · 학위과정`] as [string, string],
          ...(hasGrad ? [[`${f}_grad`, `${l} · 학위과정(대학원)`] as [string, string]] : []),
        ]);

  // Prefill from the stored value for the compared base year (or the latest stored one).
  React.useEffect(() => {
    const row = stored[indicator];
    const baseYear = compare[indicator]?.base_year ?? row?.base_year;
    const next: Record<string, string> = {
      base_year: baseYear ? String(baseYear) : "",
      title_year: row?.title_year ? String(row.title_year) : "",
    };
    const all = indicator === "dropout" ? DROPOUT_FIELDS.map(([f]) => f) : LANG_FIELDS.flatMap(([f]) => [`${f}_degree`, `${f}_grad`]);
    for (const f of all) {
      const v = row && row.base_year === baseYear ? row[f] : null;
      next[f] = v === null || v === undefined ? "" : String(v);
    }
    setValues(next);
  }, [indicator, stored, compare]);

  async function save() {
    const baseYear = Number(values.base_year);
    if (!baseYear) {
      setMsg({ tone: "err", text: "기준연도를 입력하세요." });
      return;
    }
    const titleYear = Number(values.title_year) || (indicator === "dropout" ? baseYear + 1 : baseYear);
    const num = (k: string) => (values[k] ? Number(values[k]) : null);
    const body =
      indicator === "dropout"
        ? {
            title_year: titleYear,
            base_year: baseYear,
            enrolled: num("enrolled"),
            dropped: num("dropped"),
            claimed_enrolled: num("claimed_enrolled"),
            claimed_dropped: num("claimed_dropped"),
          }
        : {
            title_year: titleYear,
            base_year: baseYear,
            enrolled_degree: num("enrolled_degree"),
            enrolled_grad: hasGrad ? num("enrolled_grad") : null,
            topik_degree: num("topik_degree"),
            topik_grad: hasGrad ? num("topik_grad") : null,
            english_track_degree: num("english_track_degree"),
            english_track_grad: hasGrad ? num("english_track_grad") : null,
            english_country_degree: num("english_country_degree"),
            english_country_grad: hasGrad ? num("english_country_grad") : null,
          };
    setBusy(true);
    setMsg(null);
    try {
      const res = await putDisclosure(indicator, body);
      setMsg({
        tone: res.ieqas?.ok === false ? "err" : "ok",
        text: res.ieqas?.ok === false ? `저장했지만 다시 계산하지 못했습니다: ${res.ieqas.error ?? ""}` : "저장했습니다. 다시 계산했습니다.",
      });
      onSaved();
    } catch (e) {
      setMsg({ tone: "err", text: errText(e, "저장하지 못했습니다.") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <SectionCard
      title="공시값 직접 입력"
      className="mb-4"
      action={
        <button type="button" className={ghost} onClick={() => setOpen((v) => !v)}>
          {open ? "닫기" : "열기"}
        </button>
      }
    >
      {!open ? (
        <div className="text-[11.5px] font-medium text-slate-500">
          공시 파일이 없을 때 양식 (11) 값을 직접 입력합니다. 저장하면 이 지표의 공시값이 입력값으로 바뀝니다.
        </div>
      ) : (
        <>
          <div className="mb-3 flex gap-1.5">
            {INDICATORS.map((ind) => (
              <button
                key={ind.key}
                type="button"
                onClick={() => setIndicator(ind.key)}
                className={cn(
                  "rounded-md px-3 py-1 text-[12px] font-bold",
                  indicator === ind.key ? "bg-blue text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200",
                )}
              >
                {ind.form} {ind.key === "dropout" ? "중도탈락" : "언어능력"}
              </button>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              ["base_year", "기준연도"] as [string, string],
              ["title_year", "공시 연도 (제목)"] as [string, string],
              ...fields,
            ].map(([key, label]) => (
              <label key={key} className="flex flex-col gap-1 text-[11px] font-bold text-slate-500">
                {label}
                <input
                  className={cn(input, key.endsWith("year") ? "" : "bg-amber-lt text-right tabular-nums")}
                  inputMode="numeric"
                  value={values[key] ?? ""}
                  onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.value.replace(/\D/g, "") }))}
                  disabled={busy}
                />
              </label>
            ))}
          </div>
          <div className="mt-3 flex items-center gap-2">
            <button type="button" className={button} onClick={save} disabled={busy}>
              {busy ? "저장 중…" : "저장"}
            </button>
          </div>
          <Message msg={msg} />
        </>
      )}
    </SectionCard>
  );
}

// ───────────── 학교명 매핑 ─────────────

function SchoolNamesCard() {
  const canManage = useAuthStore((s) => s.canManageUsers);
  const [names, setNames] = React.useState<SchoolNames | null>(null);
  const [rows, setRows] = React.useState<{ alias: string; note: string }[]>([]);
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<Msg>(null);

  const apply = (n: SchoolNames) => {
    setNames(n);
    setRows(n.aliases.map((a) => ({ alias: a.alias, note: a.note ?? "" })));
  };

  React.useEffect(() => {
    getSchoolNames()
      .then(apply)
      .catch((e) => setMsg({ tone: "err", text: errText(e, "불러오지 못했습니다.") }));
  }, []);

  async function save() {
    setBusy(true);
    setMsg(null);
    try {
      apply(
        await putSchoolNames(
          rows.filter((r) => r.alias.trim()).map((r) => ({ alias: r.alias.trim(), note: r.note.trim() || null })),
        ),
      );
      setMsg({ tone: "ok", text: "저장했습니다." });
    } catch (e) {
      setMsg({ tone: "err", text: errText(e, "저장하지 못했습니다.") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <SectionCard title="공시 파일의 학교명" className="mb-4">
      <div className="mb-2 text-[11.5px] font-medium text-slate-500">
        공시 파일은 학교명으로 찾습니다. 파일에 다른 이름(예: 캠퍼스명, 옛 이름)으로 있으면 별칭으로 등록하세요.
        {!canManage && " 별칭 변경은 학교 관리자만 할 수 있습니다."}
      </div>
      {names && (
        <div className="mb-2 text-[12px] font-semibold text-slate-700">
          학교명: <span className="text-slate-900">{names.school}</span>
        </div>
      )}
      <div className="space-y-1.5">
        {rows.map((r, i) => (
          <div key={i} className="flex gap-2">
            <input
              className={cn(input, "max-w-[260px]")}
              value={r.alias}
              placeholder="파일의 학교명"
              onChange={(e) => setRows((cur) => cur.map((x, j) => (j === i ? { ...x, alias: e.target.value } : x)))}
              disabled={!canManage || busy}
            />
            <input
              className={input}
              value={r.note}
              placeholder="메모"
              onChange={(e) => setRows((cur) => cur.map((x, j) => (j === i ? { ...x, note: e.target.value } : x)))}
              disabled={!canManage || busy}
            />
            {canManage && (
              <button
                type="button"
                onClick={() => setRows((cur) => cur.filter((_, j) => j !== i))}
                className="text-[11px] font-bold text-slate-400 hover:text-red"
              >
                삭제
              </button>
            )}
          </div>
        ))}
        {rows.length === 0 && <div className="text-[11.5px] text-slate-400">등록된 별칭이 없습니다.</div>}
      </div>
      {canManage && (
        <div className="mt-3 flex gap-2">
          <button type="button" className={ghost} onClick={() => setRows((cur) => [...cur, { alias: "", note: "" }])}>
            별칭 추가
          </button>
          <button type="button" className={button} onClick={save} disabled={busy}>
            저장
          </button>
        </div>
      )}
      <Message msg={msg} />
    </SectionCard>
  );
}

// ───────────── page ─────────────

/** 공시 대조 (WO-09, wireframe screen 09): 대학알리미 공시값 vs SettleOn, with the 불일치 소명 (사유 + 증빙). */
export default function DisclosuresPage() {
  const [config] = useSchool();
  const [compare, setCompare] = React.useState<DisclosureCompareFull | null>(null);
  const [imports, setImports] = React.useState<DisclosureImportRow[]>([]);
  const [stored, setStored] = React.useState<StoredDisclosures>({});
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(() => {
    setError(null);
    getCompare()
      .then(setCompare)
      .catch((e) => setError(errText(e, "불러오지 못했습니다.")));
    getImports()
      .then(setImports)
      .catch(() => undefined);
    getDisclosures()
      .then(setStored)
      .catch(() => undefined);
  }, []);
  React.useEffect(load, [load]);

  const mismatched = compare
    ? INDICATORS.filter(({ key }) => {
        const e = compare[key];
        return e && (e.status === "mismatch" || e.reason || (e.evidence?.length ?? 0) > 0);
      })
    : [];

  return (
    <>
      <PageHeader title="공시 대조" subtitle={schoolLine(config)} />
      <ImportCard
        imports={imports}
        onImported={(c) => {
          setCompare(c);
          getImports().then(setImports).catch(() => undefined);
          getDisclosures().then(setStored).catch(() => undefined);
        }}
      />
      <LoadState error={error} loading={!compare && !error} />
      {compare && (
        <>
          <CompareTable compare={compare} />
          <SectionCard title="불일치 소명" className="mb-4">
            <DropoutClaimGuide className="mb-3" />
            {mismatched.length === 0 ? (
              <div className="text-[12px] font-medium text-slate-500">공시와 다른 값이 없습니다.</div>
            ) : (
              mismatched.map(({ key, label }) => (
                <MismatchCard
                  key={key}
                  indicator={key}
                  label={label}
                  entry={compare[key] as CompareEntry}
                  onChange={setCompare}
                />
              ))
            )}
          </SectionCard>
          <ManualEntry
            stored={stored}
            compare={compare}
            hasGrad={config?.school_type === "4YEAR"}
            onSaved={load}
          />
        </>
      )}
      <SchoolNamesCard />
    </>
  );
}
