"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { Pill } from "@/components/common/pill";
import { Section } from "@/components/common/section";
import { SettleOnChecks } from "@/components/ieqas/checks";
import { FormStage, type FormCell } from "@/components/ieqas/form-stage";
import { COUNCIL_TEXT, fmtInt, formCodes, isCouncilCode, judgmentLook, termLabel, warningChecks, type Check } from "@/components/ieqas/format";
import { EnglishScoreTable, helpKey } from "@/components/ieqas/help-tip";
import { IndicatorHeader, LoadState, MissingNotice, useIndicator, useSchool } from "@/components/ieqas/indicator-shell";
import { RosterTable, type RosterColumn } from "@/components/ieqas/roster";
import { getDisclosureCompare, type IndicatorDetail, type LangRow, type Stage } from "@/lib/api/ieqas";
import type { TenantConfig } from "@/lib/api/tenant";
import { y2 } from "@/lib/eval-year";
import { cn } from "@/lib/utils";
import { useYear } from "@/stores/year-store";

type Tab = "new" | "enrolled";

const CIRCLED = ["", "①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩"];
const ENTRY_TRACK: Record<string, string> = {
  "한국어 비예체능": "1.한국어트랙-비예체능계열",
  "한국어 예체능": "2.한국어트랙-예체능계열",
  영어트랙: "3.영어트랙",
};
const MET_BY: Record<string, string> = { topik: "TOPIK", english: "영어트랙", country: "영어권", other: "기타 소명" };

/** Cells of each stage, as the C-2 form labels them: key, label, school-entered. */
const LAYOUT: Record<Tab, Record<"before" | "after", [string, string, boolean?][]>> = {
  new: {
    before: [
      ["n1", "1-1) TOPIK 학위과정"],
      ["n2", "1-2) TOPIK 학위과정(대학원)"],
      ["n3", "2-1) 영어트랙 학위과정"],
      ["n4", "2-2) 영어트랙 학위과정(대학원)"],
      ["d1", "3-1) 신입 유학생 수 학위과정", true],
      ["d2", "3-2) 신입 유학생 수 학위과정(대학원)", true],
    ],
    after: [
      ["n1", "1-1) TOPIK 학위과정"],
      ["n2", "1-2) TOPIK 학위과정(대학원)"],
      ["n3", "2-1) 영어트랙 학위과정"],
      ["n4", "2-2) 영어트랙 학위과정(대학원)"],
      ["n5", "3-1) 영어권(소명자)"],
      ["n6", "3-2) 영어권(대학원)"],
      ["n7", "4-1) 기타(소명자)"],
      ["n8", "4-2) 기타(대학원)"],
      ["d1", "5-1) 유학생 수", true],
      ["d2", "5-2) 유학생 수(대학원)", true],
    ],
  },
  enrolled: {
    before: [
      ["n1", "1-1) TOPIK 학위과정"],
      ["n2", "1-2) TOPIK 학위과정(대학원)"],
      ["n3", "2-1) 영어트랙 학위과정"],
      ["n4", "2-2) 영어트랙 학위과정(대학원)"],
      ["n5", "3-1) 영어권"],
      ["n6", "3-2) 영어권(대학원)"],
      ["d1", "4-1) 재학 유학생 수", true],
      ["d2", "4-2) 재학 유학생 수(대학원)", true],
    ],
    after: [
      ["n1", "1-1) TOPIK 학위과정"],
      ["n2", "1-2) TOPIK 학위과정(대학원)"],
      ["n3", "2-1) 영어트랙 학위과정"],
      ["n4", "2-2) 영어트랙 학위과정(대학원)"],
      ["n5", "3-1) 영어권"],
      ["n6", "3-2) 영어권(대학원)"],
      ["n7", "4-1) 기타(소명자)"],
      ["n8", "4-2) 기타(대학원)"],
      ["d1", "5-1) 유학생 수", true],
      ["d2", "5-2) 유학생 수(대학원)", true],
    ],
  },
};

/** The form's column explanation of a cell: its keys come in pairs (학위과정, 대학원). */
const CELL_HELP: Record<string, string> = {
  n1: "topik", n2: "topik", n3: "english", n4: "english", n5: "country", n6: "country", n7: "other", n8: "other", d1: "count", d2: "count",
};

function cells(tab: Tab, stage: Stage, config: TenantConfig | null): FormCell[] {
  // 4-바-1 학위과정(대학원) is the 4년제 대학's 대학원 only; 전문대학·대학원대학 enter everything in 학위과정 (TC-13)
  const noGrad = config !== null && config.school_type !== "4YEAR";
  return LAYOUT[tab][stage.stage].map(([key, label, input]) => ({
    label,
    input,
    help: helpKey(`${tab}.${CELL_HELP[key]}`),
    value: noGrad && label.includes("대학원") ? "해당 없음" : fmtInt(stage.cells[key]),
  }));
}

/** 공인언어능력 신입·재학 (WO-06, wireframe screens 5–6): the C-2 form's layout, one tab each. */
export default function Page() {
  return (
    <React.Suspense fallback={<LoadState error={null} loading />}>
      <Language />
    </React.Suspense>
  );
}

function Language() {
  const router = useRouter();
  const params = useSearchParams();
  const tab: Tab = params.get("tab") === "enrolled" ? "enrolled" : "new";
  const [config] = useSchool();
  const year = useYear();

  return (
    <>
      <IndicatorHeader
        title={tab === "new" ? "공인언어능력 · 신입" : "공인언어능력 · 재학"}
        config={config}
        breadcrumb={["인증관리", "공인언어능력", tab === "new" ? "신입" : "재학"]}
        intro={
          tab === "new"
            ? `기준일: 신입 ${y2(year - 1)}-2학기·${y2(year)}-1학기 신·편입. 양식(${formCodes("lang_new")})과 같은 구조입니다.`
            : `기준일: 평가연도 4.1 (정보공시 4-바-1 외국인 유학생 언어능력). 양식(${formCodes("lang_enrolled")})과 같은 구조입니다.`
        }
      />
      <div className="mb-4 flex rounded-lg border border-slate-200 bg-white p-0.5 sm:w-fit">
        {(["new", "enrolled"] as Tab[]).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => router.replace(t === "new" ? "?" : "?tab=enrolled", { scroll: false })}
            className={cn(
              "flex-1 rounded-md px-4 py-1.5 text-[12.5px] font-bold transition sm:flex-none",
              tab === t ? "bg-blue text-white" : "text-slate-600 hover:text-blue",
            )}
          >
            {t === "new" ? "신입" : "재학"}
          </button>
        ))}
      </div>
      {tab === "new" ? <LangTab key="new" tab="new" config={config} /> : <LangTab key="enrolled" tab="enrolled" config={config} />}
    </>
  );
}

function LangTab({ tab, config }: { tab: Tab; config: TenantConfig | null }) {
  const key = tab === "new" ? "lang_new" : "lang_enrolled";
  const { detail, setDetail, error, reload } = useIndicator<LangRow>(key);
  const [disclosure, setDisclosure] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (tab !== "enrolled") return;
    getDisclosureCompare()
      .then((c) => setDisclosure(c.lang_enrolled?.status ?? null))
      .catch(() => setDisclosure(null));
  }, [tab]);

  const saved = (d: IndicatorDetail) => setDetail(d as IndicatorDetail<LangRow>);
  const name = tab === "new" ? "언어능력(신입)" : "언어능력(재학)";

  return (
    <>
      <LoadState error={error} loading={!detail && !error} />
      {detail && (
        <div className="flex flex-col gap-4">
          <Section data={detail} onRetry={reload}>
            {() => <MissingNotice detail={detail} />}
          </Section>
          <Section data={detail} onRetry={reload}>
            {() => (
              <FormStage
                indicator={key}
                stage={detail.before}
                title={`1. ${name} (단위 %)`}
                help={helpKey(`${tab}.formula_before`)}
                badge={tab === "new" ? "★소명자 반영 전" : "★소명자 반영 전 = 정보공시 기재"}
                cells={cells(tab, detail.before, config)}
                onSaved={saved}
                note={
                  tab === "new"
                    ? "신입: TOPIK 3급 이상(전문대·예체능 2급) · 영어트랙 · 신입 유학생 수. 학위과정(대학원)은 4년제 대학의 대학원과정입니다. 대학원대학은 반드시 학위과정 칸에 입력합니다."
                    : "재학: TOPIK 4급 이상(전문대·예체능 3급) · 영어트랙 · 영어권 · 재학 유학생 수. 학위과정(대학원)은 4년제 대학의 대학원과정입니다. 대학원대학은 반드시 학위과정 칸에 입력합니다."
                }
              />
            )}
          </Section>
          <Section data={detail} onRetry={reload}>
            {() => (
              <FormStage
                indicator={key}
                stage={detail.after}
                title={`2. ${name} 소명 값 (단위 %)`}
                help={helpKey(`${tab}.formula_after`)}
                badge="★소명자 반영 후"
                cells={cells(tab, detail.after, config)}
                onSaved={saved}
                note={`'기타' 칸에는 소명 ${tab === "new" ? "①~⑧·⑩" : "①~⑨"} 소명자를 반영합니다. 소명 값은 소명 전 값에서 빼거나 더한 값입니다.`}
              />
            )}
          </Section>
          <Section data={detail} onRetry={reload}>
            {() => <EnglishScoreTable rows={detail.english_scores} />}
          </Section>
          <Section title={ROSTER_TITLE} data={detail} onRetry={reload}>
            {() => <Roster tab={tab} detail={detail} />}
          </Section>
          <Section title="SettleOn 확인" data={detail} onRetry={reload}>
            {() => (
              <SettleOnChecks
                checks={checks(tab, detail, disclosure)}
                basis={`판정 기준: ${detail.after.threshold ?? ""}`}
                result={judgmentLook(detail.after.judgment, detail.after.status)}
                resultText={
                  detail.after.ratio
                    ? `${detail.after.ratio}%${detail.after.judgment !== detail.before.judgment ? ", 소명 후" : ""}`
                    : undefined
                }
              />
            )}
          </Section>
        </div>
      )}
    </>
  );
}

const ROSTER_TITLE = "3. 지표 관련 세부현황 — 학생 기본정보 · 언어능력";

function basisTerm(detail: IndicatorDetail<LangRow>): string {
  const day = detail.before.detail.basis_date;
  if (typeof day !== "string") return "";
  const [y, m] = day.split("-").map(Number);
  return termLabel(`${m >= 3 && m <= 8 ? y : m < 3 ? y - 1 : y}-${m >= 3 && m <= 8 ? 1 : 2}`);
}

function Roster({ tab, detail }: { tab: Tab; detail: IndicatorDetail<LangRow> }) {
  const who = (no: string) => detail.students?.[no];
  const term = (r: LangRow) => (tab === "new" ? termLabel(who(r.student_no)?.admission_term) : basisTerm(detail));
  const claim = (r: LangRow) => (r.claim_code ? `${CIRCLED[r.claim_code] ?? r.claim_code} 소명` : "");
  const columns: RosterColumn<LangRow>[] = [
    { label: "연번", help: helpKey(`${tab}.seq`), render: (_, i) => i + 1 },
    { label: "연도/학기", help: helpKey(`${tab}.term`), render: term },
    { label: "성명", help: helpKey(`${tab}.name`), render: (r) => who(r.student_no)?.name ?? "" },
    { label: "국적", help: helpKey(`${tab}.nationality`), render: (r) => who(r.student_no)?.nationality ?? "" },
    {
      label: "계열(학과)", help: helpKey(`${tab}.dept`),
      render: (r) => [who(r.student_no)?.field_group, who(r.student_no)?.department].filter(Boolean).join("/"),
    },
    { label: "학번", help: helpKey(`${tab}.no`), render: (r) => r.student_no },
    ...(tab === "enrolled"
      ? [{ label: "학적상태", help: helpKey("enrolled.status"), render: (r: LangRow) => who(r.student_no)?.enrollment_status ?? "" }]
      : []),
    { label: "입학유형", help: helpKey(`${tab}.track`), render: (r) => ENTRY_TRACK[who(r.student_no)?.entry_track ?? ""] ?? who(r.student_no)?.entry_track ?? "" },
    { label: "성적취득일자", help: helpKey(`${tab}.date`), render: (r) => r.test_date ?? "", input: true },
    { label: "언어능력시험", help: helpKey(`${tab}.test`), render: (r) => r.test ?? "", input: true },
    { label: "비고(소명자)", render: claim, input: true, remark: true },
    ...(tab === "new" ? [{ label: "기타 소명사유", help: helpKey("new.reason"), render: (r: LangRow) => r.claim_reason ?? "", input: true, remark: true }] : []),
    {
      label: "반영",
      screenOnly: true,
      render: (r) =>
        r.met_by ? (
          <Pill tone="green">{MET_BY[r.met_by] ?? r.met_by}</Pill>
        ) : r.counted_after ? (
          <Pill tone="purple">소명 후 · {MET_BY[r.counted_after] ?? r.counted_after}</Pill>
        ) : !r.in_after ? (
          <Pill tone="slate">소명 후 분모 제외</Pill>
        ) : (
          <Pill tone="slate">미충족</Pill>
        ),
    },
    { label: "확인 사항", screenOnly: true, render: (r) => [...(isCouncilCode(`lang_${tab}`, r.claim_code) ? [COUNCIL_TEXT] : []), ...r.notes].join(" · ") },
  ];
  return (
    <RosterTable
      title={ROSTER_TITLE}
      columns={columns}
      rows={detail.rows ?? []}
      filename={tab === "new" ? "언어능력_신입_세부현황.csv" : "언어능력_재학_세부현황.csv"}
      muted={(r) => !r.met_by && !r.counted_after}
      empty="학생 기본정보(양식 1)와 언어능력 성적(양식 2)을 업로드하면 명단이 표시됩니다."
    />
  );
}

function checks(tab: Tab, detail: IndicatorDetail<LangRow>, disclosure: string | null): Check[] {
  const out: Check[] = [];
  const after = detail.after.detail as Record<string, unknown>;
  if (tab === "enrolled") {
    if (disclosure === "match") out.push({ tone: "ok", text: "소명 전 값이 공시 4-바-1과 일치" });
    if (disclosure === "mismatch") out.push({ tone: "check", text: "소명 전 값이 공시 4-바-1과 다릅니다 (공시 대조에서 사유 입력)" });
    if (disclosure === "missing") out.push({ tone: "check", text: "공시 4-바-1 값이 아직 없습니다" });
    const excluded = (after.excluded_new as string[] | undefined) ?? [];
    if (excluded.length) out.push({ tone: "check", text: `소명 ② 신입생 ${excluded.length}명은 소명 후 분모에서 제외` });
    const candidates = (after.claim1_candidates as string[] | undefined) ?? [];
    if (candidates.length) {
      out.push({ tone: "check", text: `소명 ① 일정기준 충족 후보 ${candidates.length}명: 소명을 입력하면 소명 후 값에 반영됩니다` });
    }
  }
  const cap = after.cap as { percent: string; limit: number; used: number; dropped: number } | undefined;
  if (cap) {
    out.push({
      tone: cap.dropped ? "check" : "ok",
      text: `자체평가 인정 상한 ${cap.percent}%p (최대 ${cap.limit}명) 중 ${cap.used}명 반영${cap.dropped ? `, 상한 초과 ${cap.dropped}명 미반영` : ""}`,
    });
  }
  const claims = detail.after.detail.claims;
  if (claims?.total) {
    out.push({
      tone: claims.no_evidence ? "check" : "ok",
      text: `소명 ${claims.total}건 중 ${claims.counted}건 반영${claims.no_evidence ? ` · 증빙 필요 ${claims.no_evidence}건` : ""}`,
    });
  }
  out.push({ tone: "check", text: `소명 유형 코드는 ${tab === "new" ? "신입 ①~⑩" : "재학 ①~⑨"} 표 사용` });
  return [...out, ...warningChecks(detail.after)];
}
