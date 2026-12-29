"use client";

import * as React from "react";
import { Paperclip, Trash2 } from "lucide-react";

import { HiddenEntries } from "@/components/common/hidden-entries";
import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { Pill, type PillTone } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { COUNCIL_TEXT, fmtRatio, isCouncilCode, termLabel } from "@/components/ieqas/format";
import { DropoutClaimGuide, EnglishScoreTable, HelpTip, helpKey } from "@/components/ieqas/help-tip";
import { schoolLine, useSchool } from "@/components/ieqas/indicator-shell";
import { EvidenceZipLink } from "@/components/ieqas/submission-card";
import {
  deleteEvidence,
  downloadEvidence,
  EVIDENCE_ACCEPT,
  NO_ROW,
  REASON_OTHER,
  getClaims,
  getClaimTabs,
  putClaims,
  uploadEvidence,
  type ClaimEdit,
  type ClaimIndicator,
  type ClaimRow,
  type ClaimScreen,
  type ClaimsBody,
  type ClaimTab,
} from "@/lib/api/ieqas-claims";
import { y2 } from "@/lib/eval-year";
import { cn } from "@/lib/utils";
import { useClosedYear, useYear } from "@/stores/year-store";

const CIRCLED = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩"];
const codeMark = (indicator: ClaimIndicator, code: number) => (indicator === "dropout" ? String(code) : CIRCLED[code - 1] ?? String(code));

/** The official form's text for a 소명 code: 언어 신입·재학 비고(소명자), 중도탈락 소명내용. */
const codeHelp = (indicator: ClaimIndicator, code: number) => helpKey(`${indicator.replace("lang_", "")}.claim.${code}`);

const STATUS: Record<string, { text: string; tone: PillTone }> = {
  counted: { text: "인정", tone: "green" },
  already_met: { text: "이미 충족", tone: "slate" },
  over_cap: { text: "상한 초과", tone: "amber" },
  excluded_new: { text: "분모 제외", tone: "blue" },
  not_new: { text: "신입생 아님", tone: "red" },
  requirement_not_met: { text: "요건 미달", tone: "red" },
  completion_out: { text: "인정 기간 밖", tone: "red" },
  not_this_year: { text: "이 연도 미인정", tone: "red" },
  no_evidence: { text: "미반영", tone: "red" },
  rejected: { text: "불인정", tone: "red" },
  outside: { text: "대상 아님", tone: "slate" },
  not_counted: { text: "미반영", tone: "red" },
};

/** One wording for a 소명 without its 증빙, on every tab (WO-R1). */
const NEEDS_EVIDENCE = "증빙 필요";

type CodeDraft = Record<string, { code: number; other_reason: string; term: string; pretest: string; completed: string }>;
type RowDraft = Record<string, { reason: number | null; memo: string }>;
type Draft = { codes: CodeDraft; rows: RowDraft };

const rowKey = (r: { student_no: string; key?: string }) => `${r.student_no}|${r.key ?? ""}`;

function draftOf(screen: ClaimScreen): Draft {
  const codes: CodeDraft = {};
  const rows: RowDraft = {};
  for (const r of screen.rows) {
    if (screen.kind === "code" && r.code != null) {
      codes[r.student_no] = { code: r.code, other_reason: r.other_reason ?? "", term: r.term ?? "", pretest: r.pretest_score ?? "", completed: r.completed_on ?? "" };
    }
    if (screen.kind === "row" && r.claimed) rows[rowKey(r)] = { reason: r.reason ?? null, memo: r.memo ?? "" };
  }
  return { codes, rows };
}

function bodyOf(kind: ClaimScreen["kind"], draft: Draft): ClaimsBody {
  if (kind === "row") {
    return {
      rows: Object.keys(draft.rows)
        .sort()
        .map((k) => {
          const at = k.indexOf("|");
          return { student_no: k.slice(0, at), key: k.slice(at + 1), reason: draft.rows[k].reason, memo: draft.rows[k].memo.trim() || null };
        }),
    };
  }
  return {
    claims: Object.entries(draft.codes).map(
      ([student_no, c]): ClaimEdit => ({
        student_no,
        code: c.code,
        other_reason: c.other_reason.trim() || null,
        term: c.term.trim() || null,
        pretest_score: c.pretest && Number.isFinite(Number(c.pretest)) ? c.pretest : null,
        completed_on: c.completed || null,
      }),
    ),
  };
}

function sameDraft(a: Draft, b: Draft): boolean {
  return JSON.stringify(bodyOf("code", a)) === JSON.stringify(bodyOf("code", b)) &&
    JSON.stringify(bodyOf("row", a)) === JSON.stringify(bodyOf("row", b));
}

/** 사전평가 점수 under this student's minimum: shown, never blocks the save (WO-R4). */
function below(d: CodeDraft[string], r: ClaimRow): boolean {
  return d.pretest !== "" && !!r.pretest_min && Number(d.pretest) < Number(r.pretest_min);
}

/** 어학연수 수료일 outside this student's 인정 기간: saved, but the 소명 is not counted. */
function outsidePeriod(d: CodeDraft[string], r: ClaimRow): boolean {
  return !!d.completed && !!r.completion_from && !!r.completion_to && (d.completed < r.completion_from || d.completed > r.completion_to);
}

/** What a row 소명 still needs before it can be saved, or null (the server checks the same). */
function unsaved(key: string, d: RowDraft[string]): string | null {
  const no = key.slice(0, key.indexOf("|"));
  if (d.reason === REASON_OTHER && !d.memo.trim()) return `${no}: 소명 사유가 기타이면 메모를 적어야 합니다.`;
  if (key.endsWith(`|${NO_ROW}`) && d.reason === null) return `${no}: 이수 행이 없는 학생은 소명 사유를 골라야 저장할 수 있습니다.`;
  return null;
}

function Tabs({ tabs, active, onPick }: { tabs: ClaimTab[]; active: ClaimIndicator | null; onPick: (k: ClaimIndicator) => void }) {
  return (
    <div className="mb-4 flex flex-wrap gap-2">
      {tabs.map((t) => (
        <button
          key={t.indicator}
          type="button"
          onClick={() => onPick(t.indicator)}
          className={cn(
            "rounded-lg border px-3 py-2 text-left transition",
            active === t.indicator ? "border-blue bg-blue-lt" : "border-slate-200 bg-white hover:border-blue-md",
          )}
        >
          <div className="text-[12.5px] font-bold text-slate-800">{t.label}</div>
          <div className="text-[10.5px] font-semibold text-slate-500">
            소명 {t.total} · 반영 {t.counted}
            {t.no_evidence > 0 && <span className="text-amber-ink"> · 증빙 없음 {t.no_evidence}</span>}
          </div>
        </button>
      ))}
    </div>
  );
}

function EvidenceCell({
  row,
  indicator,
  onChanged,
  setError,
}: {
  row: ClaimRow;
  indicator: ClaimIndicator;
  onChanged: () => void;
  setError: (m: string | null) => void;
}) {
  const closed = useClosedYear() !== null;
  const input = React.useRef<HTMLInputElement>(null);
  const [busy, setBusy] = React.useState(false);
  async function attach(file: File) {
    setBusy(true);
    setError(null);
    try {
      await uploadEvidence(indicator, row.student_no, file);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "증빙을 올리지 못했습니다.");
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }
  async function remove(id: string, name: string) {
    if (!window.confirm(`${name} 증빙을 삭제할까요?`)) return;
    setError(null);
    try {
      await deleteEvidence(id);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "삭제하지 못했습니다.");
    }
  }
  return (
    <div className="flex flex-col gap-0.5">
      {row.evidence.map((f) => (
        <span key={f.id} className="flex items-center gap-1">
          <button type="button" onClick={() => downloadEvidence(f)} className="max-w-[150px] truncate text-blue hover:underline" title={f.file_name}>
            {f.file_name}
          </button>
          {!closed && (
            <button type="button" onClick={() => remove(f.id, f.file_name)} className="text-slate-300 hover:text-red" aria-label="증빙 삭제">
              <Trash2 className="size-3" />
            </button>
          )}
        </span>
      ))}
      {row.evidence_ref && !row.evidence.length && <span className="text-slate-500">증빙 ID {row.evidence_ref}</span>}
      {!closed && (
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={busy}
          className="flex items-center gap-1 text-[11px] font-semibold text-slate-500 hover:text-blue disabled:opacity-50"
        >
          <Paperclip className="size-3" />
          {busy ? "올리는 중…" : row.evidence.length ? "추가" : "첨부"}
        </button>
      )}
      <input
        ref={input}
        type="file"
        accept={EVIDENCE_ACCEPT}
        className="hidden"
        onChange={(e) => e.target.files?.[0] && attach(e.target.files[0])}
      />
    </div>
  );
}

function Status({ row, selected, noReason }: { row: ClaimRow; selected: boolean; noReason?: boolean }) {
  if (!selected && row.claim_status !== "outside") return <span className="text-slate-300">—</span>;
  if (noReason) return <Pill tone="amber">사유 미입력</Pill>;
  const s = row.claim_status ? STATUS[row.claim_status] : null;
  return s ? <Pill tone={s.tone}>{s.text}</Pill> : <Pill tone="slate">계산 중</Pill>;
}

function Preview({ screen, dirty, children }: { screen: ClaimScreen; dirty: boolean; children?: React.ReactNode }) {
  const before = screen.before.ratio;
  const after = screen.after.ratio;
  const diff = before !== null && after !== null ? Number(after) - Number(before) : null;
  const cap = screen.after.detail?.cap as { percent?: string } | undefined;
  return (
    <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1 rounded-lg bg-slate-50 px-4 py-3">
      <span className="text-[12px] font-semibold text-slate-500">
        소명 전 <b className="text-[15px] tabular-nums text-slate-800">{before !== null ? `${fmtRatio(before)}%` : "—"}</b>
      </span>
      <span className="text-[12px] font-semibold text-slate-500">
        소명 후 <b className="text-[15px] tabular-nums text-blue">{after !== null ? `${fmtRatio(after)}%` : "—"}</b>
        {diff !== null && (
          <span className="ml-1.5 text-[11.5px]">
            ({diff >= 0 ? "+" : ""}
            {diff.toFixed(2)}%p{cap?.percent ? `, 상한 ${Number(cap.percent)}%p` : ""})
          </span>
        )}
      </span>
      {dirty && <span className="text-[11px] font-bold text-amber-ink">저장 전 미리보기</span>}
      {children}
    </div>
  );
}

export default function ClaimsPage() {
  const [school] = useSchool();
  const year = useYear();
  const closed = useClosedYear() !== null;
  const [tabs, setTabs] = React.useState<ClaimTab[]>([]);
  const [active, setActive] = React.useState<ClaimIndicator | null>(null);
  const [saved, setSaved] = React.useState<ClaimScreen | null>(null);
  const [shown, setShown] = React.useState<ClaimScreen | null>(null);
  const [draft, setDraft] = React.useState<Draft>({ codes: {}, rows: {} });
  const [filter, setFilter] = React.useState<"targets" | "claimed" | "all">("targets");
  const [addNo, setAddNo] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [saving, setSaving] = React.useState(false);

  const loadTabs = React.useCallback(() => {
    getClaimTabs()
      .then((t) => {
        setTabs(t);
        // 점검 links here with ?indicator=…: open that tab on the 소명 already entered
        const asked = t.find((x) => x.indicator === new URLSearchParams(window.location.search).get("indicator"));
        setActive((cur) => {
          if (cur === null && asked) setFilter("claimed");
          return cur ?? asked?.indicator ?? t[0]?.indicator ?? null;
        });
      })
      .catch((e) => setError(e instanceof Error ? e.message : "불러오지 못했습니다."));
  }, []);
  React.useEffect(loadTabs, [loadTabs]);

  const load = React.useCallback((indicator: ClaimIndicator) => {
    setError(null);
    getClaims(indicator)
      .then((s) => {
        setSaved(s);
        setShown(s);
        setDraft(draftOf(s));
      })
      .catch((e) => setError(e instanceof Error ? e.message : "불러오지 못했습니다."));
  }, []);
  React.useEffect(() => {
    if (active) {
      setSaved(null);
      setShown(null);
      setNotice(null);
      load(active);
    }
  }, [active, load]);

  const dirty = !!saved && !sameDraft(draft, draftOf(saved));

  // 미리보기: the values for the draft, computed without saving
  React.useEffect(() => {
    if (!saved || !active) return;
    if (!dirty) {
      setShown(saved);
      return;
    }
    const t = window.setTimeout(() => {
      putClaims(active, bodyOf(saved.kind, draft), true)
        .then((s) => {
          setShown(s);
          setError(null);
        })
        .catch((e) => setError(e instanceof Error ? e.message : "미리보기를 계산하지 못했습니다."));
    }, 400);
    return () => window.clearTimeout(t);
  }, [draft, dirty, saved, active]);

  async function save() {
    if (!active || !saved) return;
    setSaving(true);
    setError(null);
    try {
      const s = await putClaims(active, bodyOf(saved.kind, draft));
      setSaved(s);
      setShown(s);
      setDraft(draftOf(s));
      setNotice(s.ieqas?.ok === false ? `저장했지만 다시 계산하지 못했습니다: ${s.ieqas.error ?? ""}` : "저장했습니다. 모든 지표를 다시 계산했습니다.");
      loadTabs();
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장하지 못했습니다.");
    } finally {
      setSaving(false);
    }
  }

  function setCode(no: string, code: number | null) {
    setDraft((d) => {
      const codes = { ...d.codes };
      if (code === null) delete codes[no];
      else codes[no] = { ...(codes[no] ?? { other_reason: "", term: "", pretest: "", completed: "" }), code };
      return { ...d, codes };
    });
  }
  function setCodeField(no: string, field: "other_reason" | "term" | "pretest" | "completed", value: string) {
    setDraft((d) => (d.codes[no] ? { ...d, codes: { ...d.codes, [no]: { ...d.codes[no], [field]: value } } } : d));
  }
  function toggleRow(k: string) {
    setDraft((d) => {
      const rows = { ...d.rows };
      if (rows[k]) delete rows[k];
      else rows[k] = { reason: null, memo: "" };
      return { ...d, rows };
    });
  }
  function setRow(k: string, patch: Partial<RowDraft[string]>) {
    setDraft((d) => ({ ...d, rows: { ...d.rows, [k]: { ...(d.rows[k] ?? { reason: null, memo: "" }), ...patch } } }));
  }
  async function addRowStudent(no: string) {
    if (!shown || !active) return;
    if (active === "law_edu") {
      // 이수 행이 없어도 소명할 수 있는 사유 3종이 있어, 학번만으로 추가합니다
      const k = `${no}|${NO_ROW}`;
      const next: Draft = { ...draft, rows: { ...draft.rows, [k]: draft.rows[k] ?? { reason: null, memo: "" } } };
      try {
        setShown(await putClaims(active, bodyOf("row", next), true)); // refuses a 학번 that is not in 양식 1
      } catch (e) {
        setError(e instanceof Error ? e.message : "추가하지 못했습니다.");
        return;
      }
      setRow(k, {});
      setFilter("claimed");
    } else {
      const mine = shown.rows.filter((r) => r.student_no === no);
      if (!mine.length) {
        setError(`${no}: 소명할 등록금 행이 없습니다. 이미 소명 전 값에 반영된 학생이거나, 등록금 내역(양식 6)에 없는 학번입니다. 고지액이 있어야 계산할 수 있으므로 양식 6에 행을 먼저 올려 주세요.`);
        return;
      }
      for (const r of mine) if (!draft.rows[rowKey(r)]) setRow(rowKey(r), {});
      setFilter("claimed");
    }
    setError(null);
    setAddNo("");
  }
  function addStudent() {
    const no = addNo.trim();
    if (!no || !shown) return;
    if (shown.kind === "row") return void addRowStudent(no);
    if (!draft.codes[no]) setCode(no, shown.codes[shown.codes.length - 1]?.code ?? 1);
    setAddNo("");
  }
  function afterEvidence() {
    if (!active) return;
    if (!dirty) load(active);
    else getClaims(active).then(setSaved).catch(() => undefined); // keeps the draft; the preview reruns
    loadTabs();
  }

  const screen = shown;
  const kind = screen?.kind ?? "code";
  const lastCode = screen?.codes[screen.codes.length - 1]?.code;
  const selected = (r: ClaimRow) => (kind === "row" ? !!draft.rows[rowKey(r)] : !!draft.codes[r.student_no]);
  const rows = (screen?.rows ?? []).filter((r) => {
    if (filter === "all") return true;
    if (filter === "claimed") return selected(r);
    if (kind === "row" || active === "dropout") return true;
    return selected(r) || r.candidate || !r.met_by || r.outside;
  });

  const blocker = kind === "row" ? (Object.entries(draft.rows).map(([k, d]) => unsaved(k, d)).find(Boolean) ?? null) : null;

  return (
    <>
      <PageHeader title="소명 입력" subtitle={schoolLine(school)} />
      <Tabs tabs={tabs} active={active} onPick={(k) => (dirty && !window.confirm("저장하지 않은 소명이 있습니다. 이동할까요?") ? null : setActive(k))} />
      {error && <Notice tone="danger" className="mb-3">{error}</Notice>}
      {notice && <Notice tone="good" className="mb-3">{notice}</Notice>}

      {screen && kind === "code" && (
        <SectionCard
          title={`${screen.label} 소명 유형`}
          className="mb-4"
          action={active === "lang_new" || active === "lang_enrolled" ? <span className="text-[11px] font-semibold text-slate-400">코드표는 신입·재학이 다릅니다</span> : undefined}
        >
          <div className="grid grid-cols-1 gap-x-6 gap-y-1 text-[12px] md:grid-cols-2">
            {screen.codes.map((c) => (
              <div key={c.code} className="flex gap-2">
                <span className="w-5 font-bold text-blue">{codeMark(screen.indicator, c.code)}</span>
                <span className="text-slate-700">
                  <HelpTip k={codeHelp(screen.indicator, c.code)}>{c.label}</HelpTip>
                </span>
              </div>
            ))}
          </div>
          {screen.pretest_code !== null && (
            <div className="mt-2 text-[11px] font-medium text-slate-500">
              사전평가 점수로 소명하면 아래 표에서 {codeMark(screen.indicator, screen.pretest_code)}을 고르고 점수를 입력하세요. 기준보다 낮으면
              &ldquo;기준 미달&rdquo;로 표시하며 저장은 됩니다. 사회통합프로그램 단계로 소명하면 점수를 비워 두세요.
            </div>
          )}
          {screen.completion_code !== null && (
            <div className="mt-1 text-[11px] font-medium text-slate-500">
              {codeMark(screen.indicator, screen.completion_code)}은 어학연수 수료일을 함께 입력하세요. 입학일 직전 2년 이내에 수료해야 인정하며, 비어 있으면
              &ldquo;수료일 확인 필요&rdquo;로 표시합니다.
            </div>
          )}
          {screen.notices.map((n) => (
            <div key={n} className="mt-1 text-[11px] font-medium text-slate-500">
              {n}
            </div>
          ))}
          {screen.english_scores.length > 0 && (
            <div className="mt-3">
              <EnglishScoreTable rows={screen.english_scores} />
            </div>
          )}
          {screen.indicator === "dropout" && <DropoutClaimGuide className="mt-3" />}
        </SectionCard>
      )}

      {screen && screen.hidden.length > 0 && (
        <HiddenEntries
          className="mb-4"
          what="소명"
          rows={screen.hidden.map((h) => [h.student_no, h.place ?? "—", h.text, h.memo ?? "—"])}
          columns={["학번", "학기·프로그램ID", "소명", "메모"]}
        />
      )}

      {screen && (
        <SectionCard
          title={kind === "row" ? "소명 표시 (양식 행)" : "소명 대상 학생"}
          action={
            <div className="flex items-center gap-1">
              {(
                [
                  ["targets", kind === "row" ? "소명 후보" : "소명 대상"],
                  ["claimed", "소명 입력됨"],
                  ["all", "전체"],
                ] as const
              ).map(([v, label]) => (
                <button
                  key={v}
                  type="button"
                  onClick={() => setFilter(v)}
                  className={cn(
                    "rounded-md px-2 py-1 text-[11px] font-bold",
                    filter === v ? "bg-blue text-white" : "text-slate-500 hover:bg-slate-100",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
          }
        >
          {screen.rows.some((r) => r.needs_evidence && (r.claim_status === "counted" || r.claim_status === "excluded_new")) && (
            <div className="mb-2 text-[11px] font-medium text-slate-500">
              &ldquo;{NEEDS_EVIDENCE}&rdquo;로 표시된 소명도 소명 후 값에 반영됩니다. 제출 전에 증빙을 첨부하세요.
            </div>
          )}
          {active !== "lang_new" && ( // the 보고서 has no 소명 내용 line for 신입
            <div className="mb-2 text-[11px] font-semibold text-slate-600">
              {kind === "row" ? "메모에" : "기타 사유에"} 적은 내용은 보고서의 소명 내용에 그대로 나옵니다. 이름·학번 같은 개인정보는 적지 마세요.
            </div>
          )}
          {kind === "row" && (
            <div className="mb-2 text-[11px] font-medium text-slate-500">
              {active === "tuition"
                ? `소명 전 값에서 빠진 등록금 행입니다. 학기 순(${y2(year - 1)}-2 → ${y2(year)}-1)으로, 각 학기 안에서 소명자를 먼저 보여 줍니다. 사유 목록은 재단 답변 전 임시 목록입니다.`
                : "소명 전 값에 산입되지 않은 학생과 이수 행입니다. 입학 전 이수 · 사회통합프로그램 5단계 이상 · 조기적응프로그램은 교육시간(60분)과 평가 기간 검사를 건너뜁니다 (2026 편람 신규 42쪽, 모니터링 82쪽, 실태조사 111쪽)."}{" "}
              사유와 메모는 명단 내려받기의 비고(소명자)에 들어갑니다. 양식을 다시 올리면 파일의 비고로 바뀝니다{active === "law_edu" ? " (이수 행이 없는 소명은 유지)" : ""}.
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full min-w-max border-collapse text-[12px]">
              <thead className="bg-slate-50 text-slate-500">
                <tr className="[&>th]:border-b [&>th]:border-slate-200 [&>th]:px-2.5 [&>th]:py-1.5 [&>th]:text-left [&>th]:font-bold">
                  <th>연번</th>
                  <th>학번</th>
                  <th>이름</th>
                  {kind === "row" ? (
                    <>
                      <th>{active === "tuition" ? "학기" : "프로그램"}</th>
                      <th>소명 전 제외 사유</th>
                      <th>소명</th>
                      <th>
                        <HelpTip k={active === "tuition" ? "tuition.note" : "law.note"}>소명 사유</HelpTip>
                      </th>
                      <th>메모</th>
                    </>
                  ) : (
                    <>
                      <th>{active === "dropout" ? "기간 내 탈락" : "소명 전"}</th>
                      <th>소명 유형</th>
                      {active === "dropout" && <th>연도/학기</th>}
                      <th>기타 사유</th>
                    </>
                  )}
                  <th>증빙</th>
                  <th>상태</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const sel = selected(r);
                  const d = draft.codes[r.student_no];
                  const rd = draft.rows[rowKey(r)];
                  return (
                    <tr key={kind === "row" ? `${rowKey(r)}|${r.row_no}` : r.student_no} className="border-b border-slate-100 align-top [&>td]:px-2.5 [&>td]:py-1.5">
                      <td className="tabular-nums text-slate-400">{r.seq ?? "—"}</td>
                      <td className="font-semibold text-slate-700">{r.student_no}</td>
                      <td className="text-slate-700">{r.name ?? <span className="text-slate-400">명단에 없음</span>}</td>
                      {kind === "row" ? (
                        <>
                          <td>{active === "tuition" ? termLabel(r.semester) : r.has_row === false ? "—" : r.program_id}{active === "law_edu" && r.has_row && r.completed === false ? " (미이수)" : ""}</td>
                          <td className="max-w-[320px] text-[11px] text-slate-500">{(r.notes ?? []).join(" · ") || "—"}</td>
                          <td>
                            <input type="checkbox" checked={sel} onChange={() => toggleRow(rowKey(r))} disabled={closed} aria-label={`${r.student_no} 소명`} />
                          </td>
                          <td className="bg-amber-lt/60">
                            <select
                              value={rd?.reason ?? ""}
                              onChange={(e) => setRow(rowKey(r), { reason: e.target.value ? Number(e.target.value) : null })}
                              className="h-7 max-w-[210px] rounded border border-slate-200 bg-white px-1 text-[12px] font-semibold"
                              aria-label={`${r.student_no} 소명 사유`}
                              disabled={closed}
                            >
                              <option value="">선택</option>
                              {screen.reasons.map((x) => (
                                <option key={x.code} value={x.code}>
                                  {x.label}
                                  {x.code === REASON_OTHER ? " (메모 필수)" : ""}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td>
                            <input
                              value={rd?.memo ?? ""}
                              onChange={(e) => setRow(rowKey(r), { memo: e.target.value })}
                              disabled={!rd || closed}
                              placeholder={rd?.reason === REASON_OTHER ? "메모 (필수)" : active === "tuition" && rd?.reason === 1 ? "지연 사유" : "메모"}
                              aria-label={`${r.student_no} 메모`}
                              className={cn(
                                "h-7 w-44 rounded border px-1.5 text-[12px] disabled:bg-slate-50",
                                rd?.reason === REASON_OTHER && !rd.memo.trim() ? "border-orange" : "border-slate-200",
                              )}
                            />
                          </td>
                        </>
                      ) : (
                        <>
                          <td className="text-[11px] text-slate-500">
                            {active === "dropout" ? (r.dropped_in_window ? "예" : "아니오") : r.met_by ? `충족 (${r.met_by})` : r.outside ? "대상 아님" : "미충족"}
                            {r.candidate ? <Pill tone="blue" className="ml-1">① 후보</Pill> : null}
                          </td>
                          <td className="bg-amber-lt/60">
                            <select
                              value={d?.code ?? ""}
                              onChange={(e) => setCode(r.student_no, e.target.value ? Number(e.target.value) : null)}
                              className="h-7 max-w-[220px] rounded border border-slate-200 bg-white px-1 text-[12px] font-semibold"
                              aria-label={`${r.student_no} 소명 유형`}
                              disabled={closed}
                            >
                              <option value="">선택</option>
                              {screen.codes.map((c) => (
                                <option key={c.code} value={c.code}>
                                  {codeMark(screen.indicator, c.code)} {c.label.length > 24 ? `${c.label.slice(0, 23)}…` : c.label}
                                </option>
                              ))}
                            </select>
                            {d && screen.pretest_code !== null && d.code === screen.pretest_code && (
                              <label className="mt-1 flex items-center gap-1.5 text-[11px] font-semibold text-slate-600">
                                사전평가 점수
                                <input
                                  value={d.pretest}
                                  onChange={(e) => /^\d{0,3}(\.\d{0,2})?$/.test(e.target.value) && setCodeField(r.student_no, "pretest", e.target.value)}
                                  inputMode="decimal"
                                  placeholder={r.pretest_min ? `${r.pretest_min} 이상` : ""}
                                  aria-label={`${r.student_no} 사전평가 점수`}
                                  disabled={closed}
                                  className={cn("h-7 w-20 rounded border bg-white px-1.5 text-right tabular-nums", below(d, r) ? "border-orange" : "border-slate-200")}
                                />
                                {r.pretest_min && <span className="font-medium text-slate-400">기준 {r.pretest_min}점</span>}
                              </label>
                            )}
                            {d && screen.completion_code !== null && d.code === screen.completion_code && (
                              <label className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] font-semibold text-slate-600">
                                어학연수 수료일
                                <input
                                  type="date"
                                  value={d.completed}
                                  onChange={(e) => setCodeField(r.student_no, "completed", e.target.value)}
                                  aria-label={`${r.student_no} 어학연수 수료일`}
                                  disabled={closed}
                                  className={cn("h-7 rounded border bg-white px-1.5 tabular-nums", !d.completed || outsidePeriod(d, r) ? "border-orange" : "border-slate-200")}
                                />
                                {r.completion_from && r.completion_to && (
                                  <span className="font-medium text-slate-400">
                                    인정 {r.completion_from} ~ {r.completion_to}
                                  </span>
                                )}
                              </label>
                            )}
                            {isCouncilCode(screen.indicator, d?.code) && (
                              <div className="mt-0.5">
                                <Pill tone="amber">{COUNCIL_TEXT}</Pill>
                              </div>
                            )}
                            {r.source === "upload" && sel && <div className="mt-0.5 text-[10px] text-slate-400">업로드 값</div>}
                          </td>
                          {active === "dropout" && (
                            <td>
                              <input
                                value={d?.term ?? ""}
                                onChange={(e) => setCodeField(r.student_no, "term", e.target.value)}
                                disabled={!d || closed}
                                placeholder={`${year - 1}-1`}
                                className="h-7 w-20 rounded border border-slate-200 px-1.5 text-[12px] disabled:bg-slate-50"
                              />
                            </td>
                          )}
                          <td>
                            <input
                              value={d?.other_reason ?? ""}
                              onChange={(e) => setCodeField(r.student_no, "other_reason", e.target.value)}
                              disabled={!d || closed}
                              placeholder={d && d.code === lastCode ? "기타 사유 (필수)" : ""}
                              className={cn(
                                "h-7 w-44 rounded border px-1.5 text-[12px] disabled:bg-slate-50",
                                d && d.code === lastCode && !d.other_reason.trim() ? "border-orange" : "border-slate-200",
                              )}
                            />
                          </td>
                        </>
                      )}
                      <td className="text-[11.5px]">
                        <EvidenceCell row={r} indicator={screen.indicator} onChanged={afterEvidence} setError={setError} />
                      </td>
                      <td>
                        <Status row={r} selected={sel} noReason={kind === "row" && sel && !rd?.reason} />
                        {sel && r.needs_evidence && (
                          <div className="mt-0.5">
                            <Pill tone="orange">{NEEDS_EVIDENCE}</Pill>
                          </div>
                        )}
                        {d && d.code === screen.pretest_code && below(d, r) && (
                          <div className="mt-0.5">
                            <Pill tone="amber">기준 미달</Pill>
                          </div>
                        )}
                        {d && screen.completion_code !== null && d.code === screen.completion_code && !d.completed && (
                          <div className="mt-0.5">
                            <Pill tone="amber">수료일 확인 필요</Pill>
                          </div>
                        )}
                        {kind === "code" && sel && r.claim_status && r.claim_status !== "counted" && r.notes?.length ? (
                          <div className="mt-0.5 max-w-[220px] text-[10.5px] text-slate-500">{r.notes.join(" · ")}</div>
                        ) : null}
                      </td>
                    </tr>
                  );
                })}
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={11} className="py-6 text-center text-[12px] font-semibold text-slate-400">
                      {kind === "row" ? "소명 후보가 없습니다." : "표시할 학생이 없습니다."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {!closed && <div className="mt-3 flex items-center gap-2">
            <input
              value={addNo}
              onChange={(e) => setAddNo(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && addStudent()}
              placeholder={kind === "row" ? "학번으로 추가" : "명단에 없는 학번 추가"}
              className="h-8 w-48 rounded border border-slate-200 px-2 text-[12px]"
            />
            <button type="button" onClick={addStudent} className="rounded-lg border border-slate-200 px-3 py-[5px] text-[12px] font-bold text-slate-600 hover:border-blue-md">
              추가
            </button>
          </div>}

          <div className="mt-4 text-[11.5px] font-medium text-slate-500">
            소명을 넣어도 소명 전 값은 바뀌지 않고 소명 후 값만 변합니다.
          </div>
          <div className="mt-2">
            <Preview screen={screen} dirty={dirty}>
              {school && school.track !== "new" && <EvidenceZipLink track={school.track} version={tabs} />}
            </Preview>
          </div>
          {blocker && <div className="mt-2 text-[11.5px] font-semibold text-orange">{blocker}</div>}
          {!closed && <div className="mt-3 flex gap-2">
            <button
              type="button"
              onClick={save}
              disabled={!dirty || saving || !!blocker}
              className="rounded-lg bg-blue px-4 py-[7px] text-[12px] font-bold text-white hover:opacity-90 disabled:opacity-50"
            >
              {saving ? "저장 중…" : "저장"}
            </button>
            <button
              type="button"
              onClick={() => saved && (setDraft(draftOf(saved)), setShown(saved))}
              disabled={!dirty || saving}
              className="rounded-lg border border-slate-200 px-4 py-[7px] text-[12px] font-bold text-slate-600 hover:border-blue-md disabled:opacity-50"
            >
              취소
            </button>
          </div>}
        </SectionCard>
      )}
      {!screen && !error && <div className="py-10 text-center text-xs font-semibold text-slate-400">불러오는 중…</div>}
    </>
  );
}
