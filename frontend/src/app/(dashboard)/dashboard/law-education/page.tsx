"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { Section } from "@/components/common/section";
import { SettleOnChecks } from "@/components/ieqas/checks";
import { FormStage } from "@/components/ieqas/form-stage";
import { claimNote, fmtInt, formCodes, judgmentLook, termLabel, warningChecks, type Check } from "@/components/ieqas/format";
import { HelpTip } from "@/components/ieqas/help-tip";
import {
  BasisOption,
  IndicatorHeader,
  LoadState,
  MissingNotice,
  useIndicator,
  useSchool,
} from "@/components/ieqas/indicator-shell";
import { RosterTable, type RosterColumn } from "@/components/ieqas/roster";
import officialText from "@/data/official-text.json";
import type { IndicatorDetail, LawAttendance, LawProgram, Stage } from "@/lib/api/ieqas";
import { updateTenantConfig, type TenantConfig } from "@/lib/api/tenant";
import { basisTexts } from "@/lib/eval-year";
import { cn } from "@/lib/utils";
import { useClosedYear, useYear } from "@/stores/year-store";

type Detail = IndicatorDetail<never>;

/** 한국법령 이해교육 이수율 (WO-05, wireframe screen 7): the B-1 form's layout. One student counts once. */
export default function Page() {
  const [config, reloadConfig] = useSchool();
  const basis = basisTexts(useYear()).law;
  const { detail, setDetail, error, reload } = useIndicator<never>("law_edu");

  function settingsSaved() {
    reloadConfig();
    reload();
  }

  return (
    <>
      <IndicatorHeader
        title="한국법령 이해교육 이수율"
        config={config}
        breadcrumb={["인증관리", "한국법령이수율"]}
        intro={`양식(${formCodes("law_edu")})과 같은 구조입니다. 한 학생은 한 번만 실적으로 계산합니다.`}
      />
      <BasisOption
        form="law"
        field="law_basis_option"
        config={config}
        onSaved={settingsSaved}
        options={[
          { value: "option1", label: "선택1", detail: `${basis.option1.day} 재학 외국인 유학생 중 ${basis.option1.period} 이수율` },
          { value: "option2", label: "선택2", detail: `${basis.option2.day} 재학 외국인 유학생 중 ${basis.option2.period} 이수율` },
        ]}
        note={<LeaversToggle config={config} onSaved={settingsSaved} />}
      />

      <LoadState error={error} loading={!detail && !error} />
      {detail && (
        <div className="flex flex-col gap-4">
          <Section data={detail} onRetry={reload}>
            {() => <MissingNotice detail={detail} />}
          </Section>
          <Section data={detail} onRetry={reload}>
            {() => (
              <FormStage
                form="law"
                indicator="law_edu"
                stage={detail.before}
                title="1. 한국법령 이해교육 이수율 (단위 %)"
                badge="★소명자 반영 전"
                cells={[]}
                table={<ProgramTable detail={detail} stage={detail.before} />}
                onSaved={(d) => setDetail(d as Detail)}
                note="산식 ②/①×100%, 소수점 2자리. 프로그램명·실시일자는 운영계획서와 결과보고서와 같아야 합니다."
              />
            )}
          </Section>
          <Section data={detail} onRetry={reload}>
            {() => (
              <FormStage
                form="law"
                indicator="law_edu"
                stage={detail.after}
                title="2. 한국법령 이해교육 이수율 소명 값 (단위 %)"
                badge="★소명자 반영 후"
                cells={[]}
                table={<ProgramTable detail={detail} stage={detail.after} />}
                onSaved={(d) => setDetail(d as Detail)}
                note="소명 값은 소명 전 값에서 소명자를 빼거나 더한 값입니다."
              />
            )}
          </Section>
          <Section title={ROSTER_TITLE} data={detail} onRetry={reload}>
            {() => <Roster detail={detail} />}
          </Section>
          <Section title="SettleOn 확인" data={detail} onRetry={reload}>
            {() => (
              <SettleOnChecks
                checks={checks(detail)}
                basis={`판정 기준: ${detail.after.threshold ?? ""}, 연 1회 이상, 1시간 이상`}
                result={judgmentLook(detail.after.judgment, detail.after.status)}
                resultText={detail.after.ratio ? `${detail.after.ratio}%` : undefined}
              />
            )}
          </Section>
        </div>
      )}
    </>
  );
}

function LeaversToggle({ config, onSaved }: { config: TenantConfig | null; onSaved: () => void }) {
  const closed = useClosedYear() !== null;
  const [saving, setSaving] = React.useState(false);
  async function toggle(value: boolean) {
    setSaving(true);
    try {
      await updateTenantConfig({ law_exclude_leavers: value });
      onSaved();
    } finally {
      setSaving(false);
    }
  }
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        <input
          id="law-exclude-leavers"
          type="checkbox"
          checked={!!config?.law_exclude_leavers}
          disabled={!config || saving || closed}
          onChange={(e) => toggle(e.target.checked)}
        />
        <label htmlFor="law-exclude-leavers">기준시점 이후 자퇴·제적·휴학한 학생은 모수에서 제외합니다.</label>
        <HelpTip k="law.leavers">근거</HelpTip>
      </div>
      <div className="mt-1 pl-5 text-[10.5px] font-medium text-slate-400">
        &ldquo;{officialText["law.leavers"].lines[0]}&rdquo; ({officialText["law.leavers"].source})
      </div>
    </div>
  );
}

/** The form has this many program rows (B-1 E12:E16). */
const FORM_ROWS = 5;

/** The B-1 program table of one stage, in the form's shape (WO-34, 5): 구분 and 재학생수 ① each one cell beside all rows,
 * 참여학생수 per program, 소계 ② de-duplicated. The same rows before and after 소명. */
function ProgramTable({ detail, stage }: { detail: Detail; stage: Stage }) {
  const programs = detail.programs ?? [];
  const attendance = detail.attendance ?? [];
  const counted = (a: LawAttendance) => (stage.stage === "before" ? a.counted_before : a.counted_after);
  const raw = (p: LawProgram) =>
    attendance.filter((a) => a.has_row !== false && !a.direct && a.program_id === p.program_id && (counted(a) || a.reasons.some((r) => r.startsWith("중복")))).length;
  // 소명 인정 students: a line of their own, or on a program's row when the rule says so (WO-R3)
  const direct = Number(stage.detail.direct_claims ?? 0);
  const placedOn = (stage.detail.direct_program as string | null | undefined) ?? null;
  const shownCount = (p: LawProgram) => raw(p) + (p.program_id === placedOn ? direct : 0);
  const total = programs.reduce((n, p) => n + (p.qualifies ? raw(p) : 0), direct);
  const participants = Number(stage.cells.participants ?? 0);
  const enrolled = stage.cells.enrolled;
  const leavers = detail.excluded_leavers?.length ?? 0;
  const cell = "border border-slate-200 px-2.5 py-1.5";
  type Line = { key: string; name: React.ReactNode; count: React.ReactNode; input?: boolean };
  const lines: Line[] = programs.map((p) => ({
    key: p.program_id,
    name: (
      <>
        {p.name}
        {!p.qualifies && <span className="ml-2 text-[10.5px] font-bold text-red">인정 안 됨: {p.reasons.join(", ")}</span>}
      </>
    ),
    count: p.qualifies ? fmtInt(shownCount(p)) : "—",
    input: true,
  }));
  if (programs.length === 0) lines.push({ key: "none", name: <span className="text-slate-400">운영현황(양식 9) 없음</span>, count: "" });
  if (direct > 0 && placedOn === null) {
    lines.push({ key: "direct", name: "소명 인정 (입학 전 이수 · 사회통합프로그램 · 조기적응프로그램)", count: fmtInt(direct) });
  }
  // the 소명 line of the 소명 후 table is a blank row in the other one, so both have the same rows
  const claimLine = Number(detail.after.detail.direct_claims ?? 0) > 0 && !detail.after.detail.direct_program ? 1 : 0;
  const rows = Math.max(FORM_ROWS, programs.length + claimLine);
  while (lines.length < rows) lines.push({ key: `blank${lines.length}`, name: "\u00a0", count: "", input: true });
  return (
    <table className="w-full min-w-max border-collapse text-[11.5px]">
      <thead className="bg-(--form-head) text-slate-800">
        <tr>
          <th className={`${cell} text-center font-bold`}>1) 구분</th>
          <th className={`${cell} text-center font-bold`}>2) 교육프로그램명</th>
          <th className={`${cell} text-center font-bold`}>3) 선택 기준일 재학생수(명) ①</th>
          <th className={`${cell} text-center font-bold`}>4) 참여학생수(명) ②</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((line, i) => (
          <tr key={line.key}>
            {i === 0 && (
              <td rowSpan={lines.length + 1} className={`${cell} bg-(--form-head) font-semibold text-slate-700`}>
                평가대상 기준시점
                <span className="block">(선택)</span>
              </td>
            )}
            <td className={cn(cell, "font-semibold text-slate-800", line.input && "bg-amber-lt")}>{line.name}</td>
            {i === 0 && (
              <td rowSpan={lines.length + 1} className={`${cell} text-center font-bold tabular-nums`}>
                {fmtInt(enrolled)}
                {leavers > 0 && (
                  <span className="block text-[10.5px] font-semibold text-slate-400">(기준시점 후 {leavers}명 제외)</span>
                )}
              </td>
            )}
            <td className={cn(cell, "text-right font-bold tabular-nums", line.input && "bg-amber-lt")}>{line.count}</td>
          </tr>
        ))}
        <tr>
          <td className={`${cell} bg-(--form-head) text-center font-bold text-slate-700`}>소계</td>
          <td className={`${cell} text-right font-extrabold tabular-nums`}>
            {fmtInt(participants)}
            {total > participants && (
              <span className="ml-1 text-[10.5px] font-semibold text-slate-400">
                (두 번 이상 참여 {total - participants}건은 1명으로 계산)
              </span>
            )}
          </td>
        </tr>
      </tbody>
    </table>
  );
}

const ROSTER_TITLE = "3. 지표 관련 세부현황";

function termOf(day: string | undefined): string {
  if (!day) return "";
  const [y, m] = day.split("-").map(Number);
  return termLabel(m >= 3 && m <= 8 ? `${y}-1` : m < 3 ? `${y - 1}-2` : `${y}-2`);
}

function Roster({ detail }: { detail: Detail }) {
  const year = useYear();
  const programs = Object.fromEntries((detail.programs ?? []).map((p) => [p.program_id, p]));
  const who = (no: string) => detail.students?.[no];
  const columns: RosterColumn<LawAttendance>[] = [
    { help: "law.seq", render: (_, i) => i + 1 },
    { help: "law.name", render: (r) => who(r.student_no)?.name ?? "" },
    { help: "law.dept", render: (r) => who(r.student_no)?.department || who(r.student_no)?.field_group || "" },
    { help: "law.no", render: (r) => r.student_no },
    { help: "law.term", render: (r) => termOf(programs[r.program_id]?.edu_date) },
    { help: "law.program", render: (r) => (r.has_row === false ? (r.claim_label ?? "") : (programs[r.program_id]?.name ?? r.program_id)) },
    { help: "law.date", render: (r) => programs[r.program_id]?.edu_date ?? "" },
    { help: "law.content", render: (r) => programs[r.program_id]?.topic ?? "" },
    {
      help: "law.topic",
      render: (r) => (programs[r.program_id] ? (programs[r.program_id].topic_required_included ? "Y" : "N") : ""),
    },
    {
      help: "law.hour",
      render: (r) => {
        const p = programs[r.program_id];
        if (!p) return "";
        return p.minutes >= 60 ? "Y" : `N (${p.minutes}분)`;
      },
    },
    { help: "law.note", render: claimNote, input: true, remark: true },
    {
      label: "반영",
      screenOnly: true,
      render: (r) =>
        r.counted_before ? (
          <Pill tone="green">이수 인정</Pill>
        ) : r.counted_after ? (
          <Pill tone="purple">소명 후 인정</Pill>
        ) : r.reasons.some((x) => x.startsWith("중복")) ? (
          <Pill tone="slate">중복</Pill>
        ) : (
          <Pill tone="red">인정 안 됨</Pill>
        ),
    },
    { label: "확인 사항", screenOnly: true, wrap: true, render: (r) => [...r.reasons, ...(r.needs_evidence && r.counted_after ? ["증빙 필요: 제출 전 소명 증빙을 첨부하세요"] : [])].join(" · ") },
  ];
  return (
    <RosterTable
      form="law"
      list="law_edu"
      guide={["law.formula", "law.target", "law.guide"]}
      caution={`※ 학기별 "소명자" 선기재 후 ${year - 1}년도 → ${year}년도 순으로 기재 · 별첨 소명자료, 증빙자료에 연번 필수 기재 · 증빙연번과 엑셀연번이 맞지 않을 경우 평가 불가`}
      title={ROSTER_TITLE}
      columns={columns}
      rows={detail.attendance ?? []}
      filename="법령교육_세부현황.csv"
      muted={(r) => !r.counted_before && !r.counted_after}
      footnote="학기 순으로, 각 학기 안에서 소명자 먼저 정렬합니다. 이수 행이 없는 소명자는 맨 뒤에 둡니다."
      empty="법령교육 이수 명단(양식 7)과 운영현황(양식 9)을 업로드하면 명단이 표시됩니다."
    />
  );
}

function checks(detail: Detail): Check[] {
  const rows = detail.attendance ?? [];
  const out: Check[] = [];
  const duplicates = rows.filter((r) => r.reasons.some((x) => x.startsWith("중복"))).length;
  out.push({ tone: "ok", text: `참여 학생 중복 제거: ${duplicates}건이 다른 프로그램과 겹쳐 1명으로 계산` });
  const claims = detail.after.detail.claims;
  if (claims?.total) {
    out.push({
      tone: claims.no_evidence ? "check" : "ok",
      text: `소명자 ${claims.total}명 중 ${claims.counted}명이 소명 후 값에 반영됨${claims.no_evidence ? ` · 증빙 필요 ${claims.no_evidence}명` : ""}`,
    });
  }
  const unknown = rows.filter((r) => r.reasons.includes("운영현황(양식 9)에 없는 프로그램")).length;
  out.push(
    unknown
      ? { tone: "error", text: `운영현황(9)에 없는 프로그램 참여 ${unknown}건` }
      : { tone: "ok", text: "프로그램명이 운영현황(9)과 일치" },
  );
  for (const r of rows) {
    if (r.counted_before || r.counted_after) continue;
    const reasons = r.reasons.filter((x) => !x.startsWith("중복") && x !== "운영현황(양식 9)에 없는 프로그램");
    if (reasons.length) {
      out.push({ tone: "excluded", text: `${detail.students?.[r.student_no]?.name || r.student_no}: ${reasons.join(", ")}, 이수로 인정하지 않음` });
    }
  }
  return [...out, ...warningChecks(detail.after)];
}
