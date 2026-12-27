"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { TRACK_LABEL } from "@/components/ieqas/format";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  closeYear,
  downloadClosing,
  getClosings,
  reopenYear,
  type YearClosing,
} from "@/lib/api/tenant";
import { openYear } from "@/lib/eval-year";
import { useAuthStore } from "@/stores/auth-store";
import { useClosedYear, useDraftYear, useOtherYear, useYearStore } from "@/stores/year-store";

import { DraftPanel } from "./draft-panel";
import { StartYear } from "./start-year";
import { CheckList, message, Tick, useYearCheck, WarningTicks } from "./year-check";

const fmtTime = (s: string) => new Date(s).toLocaleString("ko-KR", { dateStyle: "short", timeStyle: "short" });

/** 평가연도 관리 (WO-Y4, Y6, R2; wireframe v4 F): 점검 → 마감 → 새 연도 시작 of the year on the screen, 마감 해제, and the 마감
 * history. While the 초안 is on the screen: its 승격 and 삭제. */
export function YearManagement() {
  const year = useYearStore((s) => s.year);
  const past = useOtherYear();
  const closed = useClosedYear() !== null;
  const draft = useDraftYear();
  const canManage = useAuthStore((s) => s.canManageUsers);
  const card = React.useRef<HTMLDivElement>(null);
  const [closings, setClosings] = React.useState<YearClosing[]>([]);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    getClosings()
      .then(setClosings)
      .catch((e) => setError(message(e, "마감 이력을 불러오지 못했습니다.")));
  }, []);

  React.useEffect(() => {
    if (year === null || window.location.hash !== "#year-management") return;
    const t = setTimeout(() => card.current?.scrollIntoView({ block: "start" }), 600); // after the form above has loaded
    return () => clearTimeout(t);
  }, [year]);

  if (year === null) return null;
  const state = closed ? "마감" : draft !== null ? "초안" : past === null ? "진행 중" : "지난 연도 입력 중";

  return (
    <div ref={card} id="year-management" className="scroll-mt-24">
      <SectionCard
        title="평가연도 관리"
        className="mb-4"
        action={
          <Pill tone={closed ? "slate" : past === null ? "blue" : "amber"}>
            {year} · {state}
          </Pill>
        }
      >
        {draft !== null ? (
          <DraftPanel year={draft} />
        ) : closed ? (
          <Closed year={year} closing={closings.find((c) => c.year === year && !c.reopened_at)} canManage={canManage} />
        ) : (
          <Open year={year} canManage={canManage} />
        )}
        {past === null && <NewYear />}
        {error && <p className="mt-3 text-[11.5px] font-semibold text-red">{error}</p>}
        <History closings={closings} canManage={canManage} />
      </SectionCard>
    </div>
  );
}

/** Step 3 (WO-Y6): the next year begins as a 초안, also before this one is closed. */
function NewYear() {
  const next = useYearStore((s) => s.next);
  const draft = useYearStore((s) => s.years.find((y) => y.state === "draft"));
  const [starting, setStarting] = React.useState(false);
  if (!next && !draft) return null;
  return (
    <div className="mt-2">
      <Step n={3} title="새 연도 시작">
        <p className="text-[11.5px] font-medium leading-relaxed text-slate-500">
          {draft
            ? `${draft.year} 초안이 있습니다. 초안에서 점검을 통과하면 진행 중으로 올릴 수 있습니다.`
            : "재학생과 휴학생의 명단만 가져오고 나머지는 비웁니다. 이 연도를 마감하지 않아도 초안(확인용)으로 먼저 만들 수 있습니다."}
        </p>
        {draft ? (
          <Button size="sm" variant="outline" className="mt-3" onClick={() => openYear(draft.year)}>
            {draft.year} 초안 열기
          </Button>
        ) : (
          <Button size="sm" variant="outline" className="mt-3" onClick={() => setStarting(true)}>
            {next?.year} 새 연도 시작
          </Button>
        )}
      </Step>
      {starting && next && <StartYear year={next.year} students={next.students} onClose={() => setStarting(false)} />}
    </div>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-3 rounded-lg border border-slate-200 px-4 py-3">
      <span className="mt-px flex size-5 shrink-0 items-center justify-center rounded-full bg-blue text-[11px] font-bold text-white">{n}</span>
      <div className="min-w-0 flex-1">
        <div className="mb-1.5 text-[12.5px] font-bold text-slate-800">{title}</div>
        {children}
      </div>
    </div>
  );
}

function Open({ year, canManage }: { year: number; canManage: boolean }) {
  const checking = useYearCheck(year);
  const [sure, setSure] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const { found, warnings } = checking;

  async function close() {
    setBusy(true);
    setError(null);
    try {
      await closeYear(year, warnings.map((w) => w.key));
      window.location.reload(); // every form on the page turns read-only
    } catch (e) {
      setError(message(e, "마감하지 못했습니다."));
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <Step n={1} title="점검">
        <CheckList checking={checking} action="마감할" disabled={busy} />
      </Step>

      <Step n={2} title={`${year} 마감`}>
        <p className="text-[11.5px] font-medium leading-relaxed text-slate-500">
          {year}년 원자료, 판정 결과와 판정 기준을 보관하고 읽기 전용으로 바꿉니다. 비자·상담·민원은 연도와 관계없이 계속 쓸 수 있습니다.
        </p>
        {!canManage ? (
          <p className="mt-2 text-[11.5px] font-semibold text-slate-400">마감은 관리자만 할 수 있습니다.</p>
        ) : (
          found?.ready && (
            <div className="mt-2 space-y-1.5">
              <WarningTicks checking={checking} action="마감합니다." disabled={busy} />
              <Tick checked={sure} disabled={busy} onChange={setSure}>
                점검 결과를 확인했습니다. 마감 뒤에 고치려면 사유를 적고 마감을 해제해야 합니다.
              </Tick>
            </div>
          )
        )}
        {error && <p className="mt-2 text-[11.5px] font-semibold text-red">{error}</p>}
        {canManage && (
          <Button size="sm" className="mt-3" onClick={close} disabled={!checking.passed || !sure || busy}>
            {busy ? "보관하고 마감하는 중…" : `${year} 마감`}
          </Button>
        )}
      </Step>
    </div>
  );
}

function Closed({ year, closing, canManage }: { year: number; closing: YearClosing | undefined; canManage: boolean }) {
  const [asking, setAsking] = React.useState(false);
  const [reason, setReason] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function reopen() {
    setBusy(true);
    setError(null);
    try {
      await reopenYear(year, reason.trim());
      window.location.reload();
    } catch (e) {
      setError(message(e, "마감을 해제하지 못했습니다."));
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-[12px]">
      <p className="font-semibold text-slate-700">
        {year} 평가연도는 마감되어 읽기 전용입니다.
        {closing && ` ${fmtTime(closing.closed_at)}에 ${closing.closed_by ?? "관리자"}님이 ${closing.round}차로 마감했습니다.`}
      </p>
      <p className="mt-1 text-[11.5px] font-medium text-slate-500">
        마감한 때의 판정 기준과 학교 정보로 보여 주므로, 나중에 기준이 바뀌어도 값이 달라지지 않습니다.
      </p>
      {canManage ? (
        <Button size="sm" variant="outline" className="mt-3" onClick={() => setAsking(true)}>
          마감 해제
        </Button>
      ) : (
        <p className="mt-2 text-[11.5px] font-semibold text-slate-400">마감 해제는 관리자만 할 수 있습니다.</p>
      )}
      <Dialog open={asking} onOpenChange={(on) => !busy && setAsking(on)}>
        <DialogContent className="sm:max-w-[460px]">
          <DialogHeader>
            <DialogTitle>{year} 마감을 해제할까요?</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 text-[12px] leading-[1.7] text-slate-700">
            <p>
              해제하면 자료, 소명, 설정을 다시 고칠 수 있습니다. 지금 보관본은 지우지 않으며, 다시 마감하면{" "}
              {(closing?.round ?? 1) + 1}차 보관본을 추가합니다.
            </p>
            <label className="block">
              <span className="mb-1 block font-bold">해제 사유 (감사 로그에 남습니다)</span>
              <textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                rows={3}
                maxLength={1000}
                disabled={busy}
                placeholder="예: 등록금 파일 정정"
                className="w-full rounded-md border border-slate-200 px-2.5 py-2 text-[12.5px] outline-none focus:border-blue"
              />
            </label>
            {error && <p className="font-semibold text-red">{error}</p>}
          </div>
          <DialogFooter>
            <Button variant="outline" size="sm" onClick={() => setAsking(false)} disabled={busy}>
              닫기
            </Button>
            <Button size="sm" onClick={reopen} disabled={!reason.trim() || busy}>
              {busy ? "해제하는 중…" : "마감 해제"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function History({ closings, canManage }: { closings: YearClosing[]; canManage: boolean }) {
  const [error, setError] = React.useState<string | null>(null);
  if (!closings.length) return null;
  return (
    <div className="mt-4">
      <div className="mb-1.5 text-[11.5px] font-bold text-slate-600">마감 이력</div>
      <div className="divide-y divide-slate-100 rounded-md border border-slate-100 text-[11.5px]">
        {closings.map((c) => (
          <div key={c.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 px-3 py-2">
            <div className="min-w-0 text-slate-600">
              <b className="text-slate-800">
                {c.year} · {c.round}차
              </b>{" "}
              · {TRACK_LABEL[c.track]} · {c.label} · {fmtTime(c.closed_at)} {c.closed_by ?? ""}
              {c.reopened_at && (
                <div className="text-amber-ink">
                  해제 {fmtTime(c.reopened_at)} {c.reopened_by ?? ""}: {c.reopen_reason}
                </div>
              )}
            </div>
            {canManage && (
              <button
                type="button"
                onClick={() => downloadClosing(c).catch((e) => setError(message(e, "내려받지 못했습니다.")))}
                className="font-semibold text-blue hover:underline"
              >
                보관본 내려받기 (.json.gz)
              </button>
            )}
          </div>
        ))}
      </div>
      {error && <p className="mt-1 text-[11.5px] font-semibold text-red">{error}</p>}
      {canManage && (
        <div className="mt-1 text-[10.5px] text-slate-400">보관본에는 학생 개인정보가 들어 있습니다. 내려받기도 감사 로그에 기록됩니다.</div>
      )}
    </div>
  );
}
