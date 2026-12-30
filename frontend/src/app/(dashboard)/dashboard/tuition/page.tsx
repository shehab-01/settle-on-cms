"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { Section } from "@/components/common/section";
import { ExclusionReasons } from "@/components/ieqas/exclusion-reasons";
import { SettleOnChecks } from "@/components/ieqas/checks";
import { FormStage, type FormGroup } from "@/components/ieqas/form-stage";
import { claimNote, fmtInt, formCodes, judgmentLook, termLabel, warningChecks, type Check } from "@/components/ieqas/format";
import { helpKey } from "@/components/ieqas/help-tip";
import {
  BasisOption,
  IndicatorHeader,
  LoadState,
  MissingNotice,
  useIndicator,
  useSchool,
} from "@/components/ieqas/indicator-shell";
import { RosterTable, type RosterColumn } from "@/components/ieqas/roster";
import type { IndicatorDetail, Stage, StudentInfo, TuitionRow } from "@/lib/api/ieqas";
import { basisTexts, y2 } from "@/lib/eval-year";
import { useYear } from "@/stores/year-store";

const CELLS: [key: string, label: string, input?: boolean][] = [
  ["b", "1) 외국인 유학생 수"],
  ["c", "2) 외국인 등록금 납입총액"],
  ["d", "3) 외국인 장학금 수혜총액"],
  ["e", "4) 내국인 학생 수", true],
  ["f", "5) 내국인 등록금 납입총액", true],
  ["g", "6) 내국인 장학금 수혜총액", true],
];

const FOREIGN: FormGroup = { title: "외국인 값 (단위: 천원)" };
const DOMESTIC: FormGroup = { title: "내국인 값 (단위: 천원)", second: true };

/** Wireframe K: what still works while a lower part of this page is out. */
const STILL_SHOWN = "다른 지표와 위의 부담률은 그대로 볼 수 있습니다.";

function cells(stage: Stage) {
  return CELLS.map(([key, label, input]) => ({ label, value: fmtInt(stage.cells[key]), input, help: helpKey(`tuition.cell.${key}`), group: input ? DOMESTIC : FOREIGN }));
}

/** 외국인 유학생 등록금 부담률 (WO-04, WO-19, wireframe screen 4): the A-3 form's layout. */
export default function Page() {
  const [config, reloadConfig] = useSchool();
  const year = useYear();
  const basis = basisTexts(year).tuition;
  const { detail, setDetail, error, reload } = useIndicator<TuitionRow>("tuition");

  function basisSaved() {
    reloadConfig();
    reload();
  }

  return (
    <>
      <IndicatorHeader
        title="외국인 유학생 등록금 부담률"
        config={config}
        breadcrumb={["인증관리", "등록금부담률"]}
        intro={`양식(${formCodes("tuition")})과 같은 구조입니다. 단위는 천원이며 명단의 원 단위 값에서 끝 3자리를 절사해 집계합니다.`}
      />
      <BasisOption
        form="tuition"
        field="tuition_basis_option"
        config={config}
        onSaved={basisSaved}
        options={[
          { value: "option1", label: "선택1", detail: basis.option1 },
          { value: "option2", label: "선택2", detail: basis.option2 },
        ]}
        note="두 옵션은 섞어 쓸 수 없습니다. 바꾸면 모든 지표를 다시 계산합니다."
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
                form="tuition"
                indicator="tuition"
                stage={detail.before}
                title="1. 외국인 유학생 등록금 부담률 (단위 %)"
                help="tuition.formula"
                badge="★소명자 반영 전"
                cells={cells(detail.before)}
                onSaved={(d) => setDetail(d as IndicatorDetail<TuitionRow>)}
                note="산식 [{(②-③)/①}/{(⑤-⑥)/④}]×100, 소수점 2자리. ①~③은 명단에서 자동 집계, ④~⑥은 대학이 입력합니다 (대학 기준 설정의 내국인 집계). 해당 값은 보고서와 같아야 합니다."
              />
            )}
          </Section>
          <Section data={detail} onRetry={reload}>
            {() => (
              <FormStage
                form="tuition"
                indicator="tuition"
                stage={detail.after}
                title="2. 외국인 유학생 등록금 부담률 소명 값 (단위 %) (선택)"
                help="tuition.claim_value"
                badge="★소명자 반영 후"
                cells={cells(detail.after)}
                onSaved={(d) => setDetail(d as IndicatorDetail<TuitionRow>)}
                note="소명 값은 소명 전 값에서 소명자를 빼거나 더한 값입니다. 소명자는 명단 비고에 표시합니다."
              />
            )}
          </Section>
          <Section title={ROSTER_TITLE} note={STILL_SHOWN} data={detail} onRetry={reload}>
            {() => <Roster detail={detail} />}
          </Section>
          <Section title="SettleOn 확인" note={STILL_SHOWN} data={detail} onRetry={reload}>
            {() => (
              <SettleOnChecks
                checks={checks(detail, year)}
                basis={`판정 기준: ${config?.is_capital ? "수도권" : "비수도권"} ${detail.after.threshold ?? ""}`}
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

const ROSTER_TITLE = "3. 지표 관련 세부현황";

function Roster({ detail }: { detail: IndicatorDetail<TuitionRow> }) {
  const year = useYear();
  const rows = detail.rows ?? [];
  const who = (no: string): StudentInfo | undefined => detail.students?.[no];
  const columns: RosterColumn<TuitionRow>[] = [
    { help: "tuition.seq", render: (_, i) => i + 1 },
    { help: "tuition.term", render: (r) => termLabel(r.semester) },
    { help: "tuition.name", render: (r) => who(r.student_no)?.name ?? "" },
    { help: "tuition.no", render: (r) => r.student_no },
    { help: "tuition.billed", render: (r) => fmtInt(r.billed_amount), csv: (r) => r.billed_amount, align: "right" },
    { help: "tuition.paid_date", render: (r) => r.paid_date ?? "" },
    {
      help: "tuition.scholarship",
      render: (r) => fmtInt(r.scholarship_amount),
      csv: (r) => r.scholarship_amount,
      align: "right",
    },
    { help: "tuition.scholarship_date", render: (r) => r.scholarship_paid_date ?? "" },
    { help: "tuition.note", render: claimNote, input: true, remark: true },
    {
      label: "반영",
      screenOnly: true,
      render: (r) =>
        r.missing.length > 0 ? (
          <Pill tone="orange">미입력</Pill>
        ) : r.included_before ? (
          <Pill tone="green">반영</Pill>
        ) : r.included_after ? (
          <Pill tone="purple">소명 후 반영</Pill>
        ) : (
          <Pill tone="slate">집계 제외</Pill>
        ),
    },
    {
      label: "확인 사항",
      screenOnly: true,
      wrap: true,
      render: (r) => (
        <ExclusionReasons
          reasons={r.reasons}
          warnings={r.warnings}
          excluded={!r.included_before && !r.included_after && r.missing.length === 0}
        />
      ),
    },
  ];
  return (
    <RosterTable
      form="tuition"
      list="tuition"
      guide={["tuition.formula", "tuition.target", "tuition.guide"]}
      caution={`※ 학기별 "소명자" 선기재 후 ${year - 1}년 2학기 → ${year}년 1학기 순으로 기재 · 별첨 소명자료, 증빙자료에 연번 필수 기재 · 증빙연번과 엑셀연번이 맞지 않을 경우 평가 불가`}
      title={ROSTER_TITLE}
      columns={columns}
      rows={rows}
      filename="등록금_세부현황.csv"
      muted={(r) => !r.included_before && !r.included_after}
      empty="등록금·장학금 내역(양식 6)을 업로드하면 명단이 표시됩니다."
      footnote={`학기 순(${y2(year - 1)}년도 2학기 → ${y2(year)}년도 1학기), 각 학기 안에서 소명자 먼저 정렬합니다. 장학금이 등록금보다 많아도 보정하지 않고 경고만 합니다.`}
    />
  );
}

function checks(detail: IndicatorDetail<TuitionRow>, year: number): Check[] {
  const rows = detail.rows ?? [];
  const out: Check[] = [];
  const excluded: Record<string, number> = {};
  for (const r of rows) {
    if (!r.included_before && !r.included_after && r.missing.length === 0) {
      for (const reason of r.reasons) excluded[reason] = (excluded[reason] ?? 0) + 1;
    }
  }
  const excludedText = Object.entries(excluded).map(([reason, n]) => `${reason} ${n}건`);
  out.push(
    excludedText.length
      ? { tone: "check", text: `집계 제외: ${excludedText.join(", ")}` }
      : { tone: "ok", text: "분할납부·환불·휴학 제외 대상 0건" },
  );
  const claims = rows.filter((r) => r.is_claim);
  if (claims.length) {
    const counted = claims.filter((r) => r.included_after).length;
    const evidence = detail.after.detail.claims?.no_evidence;
    out.push({ tone: "check", text: `소명자 ${claims.length}명 중 ${counted}명이 소명 후 값에 반영됨${evidence ? ` · 증빙 필요 ${evidence}명` : ""}` });
  }
  const missing = rows.filter((r) => r.missing.length > 0);
  if (missing.length) out.push({ tone: "error", text: `미입력 행 ${missing.length}건: 채우면 판정이 확정됩니다` });
  for (const r of rows) {
    for (const w of r.warnings) {
      out.push({ tone: "check", text: `${detail.students?.[r.student_no]?.name || r.student_no} (${termLabel(r.semester)}): ${w}` });
    }
  }
  const terms = rows.map((r) => r.semester);
  const sorted = terms.every((t, i) => i === 0 || terms[i - 1] <= t);
  if (rows.length) out.push({ tone: sorted ? "ok" : "check", text: `학기 정렬: ${y2(year - 1)}년도 2학기 → ${y2(year)}년도 1학기` });
  return [...out, ...warningChecks(detail.after)];
}
