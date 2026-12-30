"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { Section } from "@/components/common/section";
import { SettleOnChecks } from "@/components/ieqas/checks";
import { FormStage } from "@/components/ieqas/form-stage";
import { COUNCIL_TEXT, fmtInt, fmtRatio, formCodes, isCouncilCode, judgmentLook, termLabel, warningChecks, type Check } from "@/components/ieqas/format";
import { IndicatorHeader, LoadState, MissingNotice, useIndicator, useSchool } from "@/components/ieqas/indicator-shell";
import { RosterTable, type RosterColumn } from "@/components/ieqas/roster";
import type { DropoutClaimRow, IndicatorDetail, Stage } from "@/lib/api/ieqas";
import { y2 } from "@/lib/eval-year";
import { useYear } from "@/stores/year-store";

const CLAIM_CODE: Record<number, string> = { 1: "1. 2학기 미만 수료자", 2: "2. 편입·재입학", 3: "3. 기타" };

function cells(stage: Stage, prefix = "") {
  return [
    { label: `${prefix}중도탈락 학생수`, value: fmtInt(stage.cells.dropped), input: true },
    { label: `${prefix}외국인 재적학생 수`, value: fmtInt(stage.cells.enrolled), input: true },
    { label: `${prefix}중도탈락률 (단위 %)`, value: fmtRatio(stage.ratio) },
  ];
}

/** 중도탈락률 (WO-07, wireframe screen 8): the C-1 form — 정보공시, 소명값, 소명자 명단, 적용 기준. */
export default function Page() {
  const [config] = useSchool();
  const { detail, setDetail, error, reload } = useIndicator<DropoutClaimRow>("dropout");

  return (
    <>
      <IndicatorHeader
        title="중도탈락률"
        config={config}
        breadcrumb={["인증관리", "중도탈락률"]}
        intro={`양식(${formCodes("dropout")})과 같은 구조입니다. 실태조사 양식에는 이 지표가 없습니다.`}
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
                form="dropout"
                indicator="dropout"
                stage={detail.before}
                title="□ 정보공시"
                badge="공시 4-바-2 학위과정"
                cells={cells(detail.before)}
                onSaved={(d) => setDetail(d as IndicatorDetail<DropoutClaimRow>)}
                note={
                  <>
                    산식: (25.3.1~26.2.28 중도탈락 학생 수) ÷ (25.4.1 외국인 재적학생 수). 공시 4-바-2 학위과정 값입니다.
                    공시값은{" "}
                    <Link href="/dashboard/upload" className="font-semibold text-blue hover:underline">
                      공시 파일 가져오기
                    </Link>
                    로 입력합니다.
                  </>
                }
              />
            )}
          </Section>
          <Section data={detail} onRetry={reload}>
            {() => (
              <FormStage
                form="dropout"
                indicator="dropout"
                stage={detail.after}
                title="□ 소명값 (정보공시와 불일치 시 작성)"
                help="dropout.same"
                badge="★소명자 반영 후"
                cells={cells(detail.after, "소명 ")}
                noReview
                note="정보공시와 최종 제출값이 같으면 작성하지 않습니다. 소명자 명단에서 인정된 학생만큼 탈락 학생수에서 뺍니다."
              />
            )}
          </Section>
          <Section title={ROSTER_TITLE} data={detail} onRetry={reload}>
            {() => <Roster detail={detail} />}
          </Section>
          <Section title="SettleOn 확인" data={detail} onRetry={reload}>
            {() => <SettleOnChecks checks={checks(detail)} />}
          </Section>
          <Section title="적용 기준" data={detail} onRetry={reload}>
            {() => <Basis detail={detail} />}
          </Section>
        </div>
      )}
    </>
  );
}

const ROSTER_TITLE = "■ 소명자";

function Roster({ detail }: { detail: IndicatorDetail<DropoutClaimRow> }) {
  const year = useYear();
  const who = (no: string) => detail.students?.[no];
  const columns: RosterColumn<DropoutClaimRow>[] = [
    { help: "dropout.seq", render: (_, i) => i + 1 },
    { help: "dropout.term", render: (r) => termLabel(r.term) },
    { help: "dropout.name", render: (r) => who(r.student_no)?.name ?? "" },
    { help: "dropout.nationality", render: (r) => who(r.student_no)?.nationality ?? "" },
    { help: "dropout.dept", render: (r) => who(r.student_no)?.department ?? "" },
    { help: "dropout.no", render: (r) => r.student_no },
    { help: "dropout.code", render: (r) => CLAIM_CODE[r.code] ?? String(r.code), input: true },
    { help: "dropout.reason", render: (r) => r.other_reason ?? "", input: true, remark: true },
    {
      label: "반영",
      screenOnly: true,
      render: (r) => (r.counted ? <Pill tone="green">인정</Pill> : <Pill tone="red">미인정</Pill>),
    },
    { label: "확인 사항", screenOnly: true, wrap: true, render: (r) => [...(isCouncilCode("dropout", r.code) ? [COUNCIL_TEXT] : []), ...r.notes].join(" · ") },
  ];
  const rows = detail.rows ?? [];
  return (
    <RosterTable
      form="dropout"
      list="dropout"
      guide={["dropout.same"]}
      caution={`■ 소명자 (전체를 적는 것이 아니라 소명자만 기재) · 반드시 ${y2(year - 1)}년도 1학기 → ${y2(year - 1)}년도 2학기 순으로 기재`}
      title={ROSTER_TITLE}
      columns={columns}
      rows={rows}
      filename="중도탈락_소명자.csv"
      muted={(r) => !r.counted}
      empty="소명자가 없습니다. 소명자는 소명자 명단(양식 8) 업로드로 입력합니다."
      footnote={`불법체류자는 소명으로 제외할 수 없습니다 (2학기 미만 수료자 예외).`}
    />
  );
}

function checks(detail: IndicatorDetail<DropoutClaimRow>): Check[] {
  const out: Check[] = [];
  const before = detail.before;
  const roster = before.detail.roster as { enrolled: number; dropped: number } | undefined;
  if (roster) {
    const same = roster.enrolled === Number(before.cells.enrolled) && roster.dropped === Number(before.cells.dropped);
    out.push({
      tone: same ? "ok" : "check",
      text: same
        ? `공시 4-바-2와 명단 재계산 일치 (재적 ${fmtInt(roster.enrolled)}명 · 탈락 ${fmtInt(roster.dropped)}명)`
        : `명단 재계산 재적 ${fmtInt(roster.enrolled)}명 · 탈락 ${fmtInt(roster.dropped)}명 (공시 재적 ${fmtInt(before.cells.enrolled)}명 · 탈락 ${fmtInt(before.cells.dropped)}명)`,
    });
  }
  const rows = detail.rows ?? [];
  if (rows.length) {
    const counted = rows.filter((r) => r.counted).length;
    out.push({
      tone: "check",
      text: `공시 탈락 ${fmtInt(before.cells.dropped)}명, 소명 후 ${fmtInt(detail.after.cells.dropped)}명 (소명자 ${rows.length}명 중 ${counted}명 인정)`,
    });
    const evidence = detail.after.detail.claims?.no_evidence;
    if (evidence) out.push({ tone: "check", text: `증빙 필요 ${evidence}명: 제출 전에 소명 입력에서 증빙을 첨부하세요` });
  }
  return [...out, ...warningChecks(detail.after).filter((c) => !c.text.startsWith("명단 재계산"))];
}

function Basis({ detail }: { detail: IndicatorDetail<DropoutClaimRow> }) {
  const after = detail.after;
  const look = judgmentLook(after.judgment, after.status);
  const band = after.detail.band_n as number | undefined;
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-2 text-[13px] font-bold text-slate-800">적용 기준</div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-[12px] font-semibold text-slate-600">
          전체 유학생 {band !== undefined ? `${fmtInt(band)}명` : "—"} → {after.threshold ?? "—"}
          <span className="ml-2 text-[11px] font-medium text-slate-400">
            구간 판정 모수는 공시 4-바-2 총계(A)이며 대학 기준 설정에서 입력합니다.
          </span>
        </div>
        <Pill tone={look.tone}>
          {look.text}
          {after.ratio ? ` (${fmtRatio(after.ratio)}%)` : ""}
        </Pill>
      </div>
    </div>
  );
}
