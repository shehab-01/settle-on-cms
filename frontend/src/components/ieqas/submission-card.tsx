"use client";

import * as React from "react";

import { Notice } from "@/components/common/notice";
import { Pill } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { TRACK_LABEL } from "@/components/ieqas/format";
import { qualHref } from "@/components/qualitative/state";
import { message, Tick } from "@/components/settings/year-check";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { Track } from "@/lib/api/ieqas";
import type { QualOverview } from "@/lib/api/qualitative";
import type { ReportFile } from "@/lib/api/reports";
import {
  downloadBestPracticeCover,
  downloadBestPracticeValues,
  downloadBlankForm,
  downloadEvidenceZip,
  downloadFilledForm,
  downloadProofZip,
  getSubmission,
  saveChecks,
  type SubmissionChecks,
  type SubmissionState,
} from "@/lib/api/submission";

const plain =
  "rounded-md border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-bold text-slate-600 hover:text-blue disabled:opacity-50";
const linkClass = "font-semibold text-blue hover:underline";

/** 별첨2: what the 담당자 gets ready (the work order's words; examples are added as 기획 confirms them in the 편람). */
const EVIDENCE_GUIDE = [
  "증빙은 별도 목차를 만들어 보고서와 별도 파일로 내고, 보고서 본문에는 관련 증빙의 쪽수를 적습니다.",
  "한국법령 이해교육: 1시간 이상 이수 확인 증빙이 필수입니다.",
  "공인 언어능력: iBT는 응시일에 따라 59점 또는 3.5 기준입니다.",
];
const RULE_COPY = "단순 동영상 30% 규정: 규정 사본이 필수입니다.";

/** 별첨1, 시트 3 of the 실태조사: SettleOn calculates nothing for it. */
const SHEET3_GUIDE = [
  "제정여부는 Y 또는 N을 고릅니다. 규정내용에는 규정명, 조항, 시행일, 30% 이내 기준의 핵심 문구를 적는 것을 권장합니다.",
  "편람 판정 요건: 유학생의 해당 학년 또는 학기 이수학점 기준(신청학점 불인정)으로 단순 동영상 강의를 30% 이내로 제한하는 규정이어야 하고, 2026년 3월 이전에 시행되어야 합니다. 학칙이 아니어도 내규나 규정처럼 강제력이 있으면 인정하고, 지침이나 가이드처럼 권고 성격이면 인정하지 않습니다.",
  "별첨2에 규정 사본을 넣습니다(필수 제출 자료).",
  "규정이 없을 때 운영실적으로 갈음할 수 있는지는 2026년 공고문으로 확인하세요. 2025년 심사에서는 2024년 2학기~2025년 1학기 운영실적으로 갈음할 수 있었고, 이후 인정 여부는 지침 개정 시 바뀔 수 있다고 편람에 적혀 있습니다.",
];

type Row = { name: string; optional?: boolean; state: React.ReactNode; action: React.ReactNode };

/** 제출 파일 준비 (WO-31): the state of every file the 재단 takes; the values and judgments stay on 종합 판정. */
export function SubmissionCard({
  track,
  blocked,
  report,
  proofs,
  onDownload,
}: {
  track: Track;
  /** the report cannot be made yet: the filled workbook has to say the same, so it waits too */
  blocked: boolean;
  /** the latest 제출용 report */
  report: ReportFile | undefined;
  /** 별첨2 of 신규인증, from 정성 실적 자료 */
  proofs: QualOverview["proofs"] | undefined;
  onDownload: (f: ReportFile) => void;
}) {
  const [state, setState] = React.useState<SubmissionState | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [nameOpen, setNameOpen] = React.useState<boolean | null>(null); // 학교 실명 공개: always chosen, never assumed
  const [guide, setGuide] = React.useState<"evidence" | "sheet3" | null>(null);

  React.useEffect(() => {
    getSubmission(track)
      .then(setState)
      .catch((e) => setError(message(e, "불러오지 못했습니다.")));
  }, [track]);

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(message(e, fallback));
    } finally {
      setBusy(false);
    }
  }
  const tick = (key: keyof SubmissionChecks, on: boolean) =>
    run(async () => {
      const checks = await saveChecks(track, { [key]: on });
      setState((s) => s && { ...s, checks });
    }, "저장하지 못했습니다.");

  const survey = track === "survey";
  const proofsRow: Row = {
    name: "별첨2 증빙자료",
    state: proofs && (
      <>
        정성 실적 자료에서 올린 증빙 <b>{proofs.count}개</b>를 목차 순서로 자동 묶음{" "}
        {proofs.missing_pages.length > 0 && <Pill tone="amber">쪽수 미입력 {proofs.missing_pages.length}개</Pill>}
      </>
    ),
    action: proofs && (
      <button
        type="button"
        disabled={busy || proofs.count === 0}
        onClick={() => run(() => downloadProofZip(proofs.zip), "내려받지 못했습니다.")}
        className={plain}
      >
        압축 파일 받기
      </button>
    ),
  };
  const evidenceRow = (state: SubmissionState): Row => ({
    name: "별첨2 증빙자료",
    state: (
      <>
        {state.checks.evidence ? <Pill tone="green">준비했음</Pill> : <Pill tone="amber">준비 안 함</Pill>}{" "}
        {survey && "규정 사본은 필수 · "}
        <button type="button" onClick={() => setGuide("evidence")} className={linkClass}>
          지표별 증빙 안내 보기
        </button>
      </>
    ),
    action: (
      <Tick checked={state.checks.evidence} disabled={busy} onChange={(on) => tick("evidence", on)}>
        준비했음
      </Tick>
    ),
  });
  const rows: Row[] = state
    ? [
        {
          name: "보고서",
          state: report ? (
            <>
              <Pill tone="green">제출용</Pill> <span className="break-all">{report.file_name}</span>
            </>
          ) : (
            <>
              <Pill>제출용 없음</Pill> 마감한 뒤에 만든 보고서가 제출용입니다.
              {track === "new" && " 정성 6개 지표도 모두 완료 또는 해당없음이어야 합니다."}
            </>
          ),
          action: report && (
            <button type="button" onClick={() => onDownload(report)} className={plain}>
              내려받기
            </button>
          ),
        },
        {
          name: "별첨1 엑셀자료",
          state: (
            <>
              {!state.form
                ? `${state.year}년 재단 양식이 아직 없습니다.`
                : survey
                  ? "재단 공식 양식 · 시트 5개 중 4개 자동 채움"
                  : "재단 공식 양식 · 명단과 소명자 비고 포함"}
              {track === "new" && state.form && (
                <>
                  {" "}
                  <Pill tone="red">A-1·B-2·B-3 시트 직접 작성</Pill>
                </>
              )}
              {survey && (
                <>
                  {" "}
                  <Pill tone="red">3번 시트 직접 작성</Pill>
                  <span className="mt-1.5 block rounded-lg bg-red-lt px-3 py-2 text-[11.5px] leading-[1.6] text-slate-700">
                    3번 시트(단순 동영상 수업 30% 규정)는 SettleOn이 계산하지 않습니다. 엑셀에서 제정여부(Y/N)와 규정내용을 직접
                    적으세요.{" "}
                    <button type="button" onClick={() => setGuide("sheet3")} className={linkClass}>
                      작성 안내 보기
                    </button>
                  </span>
                </>
              )}
              {state.form && blocked && (
                <span className="block text-[11.5px] text-slate-500">
                  값을 채운 파일은 위 카드에서 보고서를 만들 수 있게 되면 받을 수 있습니다.
                </span>
              )}
              {state.form_warnings.map((n) => (
                <span key={n} className="mt-1.5 block rounded-lg bg-amber-lt px-3 py-2 text-[11.5px] leading-[1.6] text-slate-700">
                  {n}
                </span>
              ))}
              {state.form_notes.map((n) => (
                <span key={n} className="block text-[11.5px] text-slate-500">
                  {n}
                </span>
              ))}
            </>
          ),
          action: (
            <div className="flex gap-2">
              <button
                type="button"
                disabled={busy || !state.form || blocked}
                onClick={() => run(() => downloadFilledForm(state), "내려받지 못했습니다.")}
                className={plain}
              >
                값 채워서 받기
              </button>
              <button
                type="button"
                disabled={busy || !state.form}
                onClick={() => run(() => downloadBlankForm(state), "내려받지 못했습니다.")}
                className={plain}
              >
                빈 양식 받기
              </button>
            </div>
          ),
        },
        track === "new" ? proofsRow : evidenceRow(state),
        {
          name: "별첨3 소명 증빙",
          optional: true,
          state: state.claims.total > 0 ? <Claims claims={state.claims} /> : "소명 없음, 제출 안 함",
          action: state.claims.total > 0 && (
            <button
              type="button"
              disabled={busy}
              onClick={() => run(() => downloadEvidenceZip(state), "내려받지 못했습니다.")}
              className={plain}
            >
              zip과 목차 받기
            </button>
          ),
        },
        {
          name: "우수사례 보고서",
          optional: survey,
          state: (
            <>
              {!survey && <Pill tone="red">필수</Pill>}{" "}
              {survey ? "필요 시 제출 (실태조사는 선택)" : "미제출 시 미신청으로 간주될 수 있습니다"}
              <span className="block text-[11.5px] text-slate-500">
                본문은 담당자가 한글에서 씁니다. 참고할 실적은{" "}
                <Link href={qualHref("report", undefined, track)} className={linkClass}>
                  정성 실적 자료
                </Link>
                에 있습니다.
              </span>
              <fieldset className="mt-1 flex flex-wrap items-center gap-x-3 text-[11.5px]">
                <legend className="float-left mr-3 text-slate-500">표지의 학교 실명 공개 여부</legend>
                {[true, false].map((open) => (
                  <label key={String(open)} className="flex items-center gap-1">
                    <input
                      type="radio"
                      name="name-open"
                      checked={nameOpen === open}
                      onChange={() => setNameOpen(open)}
                    />
                    {open ? "공개" : "비공개"}
                  </label>
                ))}
              </fieldset>
            </>
          ),
          action: (
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={busy || nameOpen === null}
                title={nameOpen === null ? "학교 실명 공개 여부를 먼저 고르세요" : undefined}
                onClick={() => nameOpen !== null && run(() => downloadBestPracticeCover(state, nameOpen), "표지를 만들지 못했습니다.")}
                className={plain}
              >
                표지 만들기
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => run(() => downloadBestPracticeValues(state), "내려받지 못했습니다.")}
                className={plain}
              >
                근거 자료 받기
              </button>
              <Tick checked={state.checks.best_practice} disabled={busy} onChange={(on) => tick("best_practice", on)}>
                제출함
              </Tick>
            </div>
          ),
        },
      ]
    : [];

  return (
    <SectionCard title={`제출 파일 준비 · ${TRACK_LABEL[track]}`}>
      <p className="text-[12px] font-medium text-slate-500">
        재단에 내는 파일의 준비 상태만 보여 줍니다. 지표 값과 판정은 종합 판정에서 봅니다.
      </p>
      {state && !survey && !state.checks.best_practice && (
        <Notice tone="warn">우수사례 보고서가 아직 제출 확인되지 않았습니다. 필수 서류입니다.</Notice>
      )}
      {!state && !error && <p className="mt-3 text-[12px] font-medium text-slate-400">불러오는 중…</p>}
      <ul className="mt-2 divide-y divide-slate-100">
        {rows.map((r) => (
          <li key={r.name} className="flex flex-wrap items-start gap-x-4 gap-y-1.5 py-2.5 text-[12px]">
            <div className="w-[130px] shrink-0 pt-0.5 font-bold text-slate-800">
              {r.name}
              {r.optional && <span className="ml-1 text-[11px] font-semibold text-slate-400">선택</span>}
            </div>
            <div className="min-w-[220px] flex-1 pt-0.5 font-medium leading-[1.7] text-slate-600">{r.state}</div>
            <div className="shrink-0">{r.action}</div>
          </li>
        ))}
      </ul>
      {error && <p className="mt-2 text-[11.5px] font-semibold text-red">{error}</p>}

      {guide && (
        <Guide
          title={guide === "sheet3" ? "3번 시트(단순 동영상 30% 규정) 작성 안내" : "지표별 증빙 안내"}
          lines={guide === "sheet3" ? SHEET3_GUIDE : survey ? [...EVIDENCE_GUIDE, RULE_COPY] : EVIDENCE_GUIDE}
          onClose={() => setGuide(null)}
        />
      )}
    </SectionCard>
  );
}

function Claims({ claims }: { claims: SubmissionState["claims"] }) {
  const { total, attached, missing, folders } = claims;
  const rest = total - attached - missing;
  return (
    <>
      소명 {total}건 · 증빙 {attached}건 첨부 · 폴더: {folders.join(" · ")}
      {missing > 0 && (
        <span className="ml-1.5">
          <Pill tone="red">증빙 없는 소명 {missing}건</Pill>{" "}
          <Link href="/dashboard/claims" className={linkClass}>
            소명 입력 ›
          </Link>
        </span>
      )}
      {rest > 0 && <span className="block text-[11.5px] text-slate-500">첨부 파일이 없는 소명 {rest}건은 목차에만 나옵니다.</span>}
    </>
  );
}

function Guide({ title, lines, onClose }: { title: string; lines: string[]; onClose: () => void }) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="z-[96] max-h-[85vh] overflow-y-auto sm:max-w-[560px]">
        <DialogHeader>
          <DialogTitle className="pr-8 text-[14px] font-bold text-slate-900">{title}</DialogTitle>
          <DialogDescription className="sr-only">{title}</DialogDescription>
        </DialogHeader>
        <ul className="list-disc space-y-2 pl-4 text-[12.5px] font-medium leading-[1.7] text-slate-700">
          {lines.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      </DialogContent>
    </Dialog>
  );
}

/** "소명 증빙 묶음 받기" of the 소명 입력 screen: the same file, for the school's own track. */
export function EvidenceZipLink({ track, version }: { track: Track; version: unknown }) {
  const [state, setState] = React.useState<SubmissionState | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  React.useEffect(() => {
    getSubmission(track)
      .then(setState)
      .catch(() => setState(null));
  }, [track, version]);
  if (!state?.claims.total) return null;
  return (
    <span className="ml-auto text-[11.5px] font-medium text-slate-500">
      {state.claims.missing > 0 && <span className="mr-2 font-semibold text-red">증빙 없는 소명 {state.claims.missing}건</span>}
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          setError(null);
          downloadEvidenceZip(state)
            .catch((e) => setError(message(e, "내려받지 못했습니다.")))
            .finally(() => setBusy(false));
        }}
        className={linkClass}
      >
        {busy ? "받는 중…" : "소명 증빙 묶음 받기"}
      </button>
      {error && <span className="ml-2 font-semibold text-red">{error}</span>}
    </span>
  );
}
