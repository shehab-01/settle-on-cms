"use client";

import * as React from "react";

import { TRACK_LABEL } from "@/components/ieqas/format";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { Track } from "@/lib/api/ieqas";
import { startYear } from "@/lib/api/tenant";
import { basisTexts, openYear } from "@/lib/eval-year";
import { cn } from "@/lib/utils";

type Option = "option1" | "option2";

/** Start a past year (WO-Y3), or with ``students`` the next one as a 초안 (WO-Y6): its track, and for a new year also its
 * 기준일. ``students`` = the 재학생 and 휴학생 the 초안 takes over. */
export function StartYear({ year, students, onClose }: { year: number; students?: number; onClose: () => void }) {
  const draft = students !== undefined;
  const [track, setTrack] = React.useState<Track | null>(null);
  const [tuition, setTuition] = React.useState<Option | null>(null);
  const [law, setLaw] = React.useState<Option | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const basis = basisTexts(year);
  const complete = !!track && (!draft || (!!tuition && !!law));

  async function start() {
    if (!track || !complete) return;
    setBusy(true);
    setError(null);
    try {
      await startYear({
        year,
        track,
        ...(draft && { tuition_basis_option: tuition ?? undefined, law_basis_option: law ?? undefined }),
      });
      openYear(year);
    } catch (e) {
      setError(e instanceof Error ? e.message : "시작하지 못했습니다.");
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent className={draft ? "sm:max-w-[540px]" : "sm:max-w-[460px]"}>
        <DialogHeader>
          <DialogTitle>{draft ? `${year} 평가연도 초안을 만들까요?` : `${year} 평가연도 자료 입력을 시작할까요?`}</DialogTitle>
        </DialogHeader>
        <div className="space-y-3 text-[12px] leading-[1.7] text-slate-700">
          {draft ? (
            <p>
              {year - 1}년 <b>재학생·휴학생 {students.toLocaleString("ko-KR")}명의 명단</b>만 가져옵니다(졸업·수료·자퇴·제적 제외). 학적상태는
              그대로 가져오니 양식 (1)을 올려 최신 상태로 바꾸세요. 등록금, 언어, 법령, 소명은 비어 있습니다. 판정 기준은 {year - 1}년 기준을 복사해 시작합니다. {year - 1}년 자료와 결과는 바뀌지 않습니다.
            </p>
          ) : (
            <p>
              빈 {year}년 자료를 만들고 그 연도로 이동합니다. 업로드·소명·설정은 {year}년에만 저장되고, 지금 연도의 자료와
              결과는 바뀌지 않습니다.
            </p>
          )}
          <Choice
            name="start-year-track"
            legend={draft ? `${year}년 신청 트랙` : `${year}년에 신청한 트랙`}
            options={(Object.keys(TRACK_LABEL) as Track[]).map((t) => [t, TRACK_LABEL[t]])}
            value={track}
            onChange={setTrack}
            disabled={busy}
          />
          {draft ? (
            <>
              <Choice
                name="start-year-tuition"
                legend="등록금 기준일"
                options={[
                  ["option1", `선택1 · ${basis.tuition.option1}`],
                  ["option2", `선택2 · ${basis.tuition.option2}`],
                ]}
                value={tuition}
                onChange={setTuition}
                disabled={busy}
              />
              <Choice
                name="start-year-law"
                legend="법령교육 기준일"
                options={[
                  ["option1", `선택1 · ${basis.law.option1.day} 재학 · ${basis.law.option1.period}`],
                  ["option2", `선택2 · ${basis.law.option2.day} 재학 · ${basis.law.option2.period}`],
                ]}
                value={law}
                onChange={setLaw}
                disabled={busy}
              />
              <p className="text-[11px] text-slate-500">
                초안은 확인용입니다. 언제든 지울 수 있고, 점검을 통과한 뒤에 진행 중으로 올립니다. 선택한 값은 {year}년 대학 기준
                설정에서 바꿀 수 있습니다.
              </p>
            </>
          ) : (
            <p className="text-[11px] text-slate-500">
              기준일 옵션은 지금 설정을 따르고 규모 입력값은 비어 있습니다. {year}년 대학 기준 설정에서 확인하세요.
            </p>
          )}
          {error && <p className="font-semibold text-red">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" size="sm" onClick={onClose} disabled={busy}>
            닫기
          </Button>
          <Button size="sm" onClick={start} disabled={!complete || busy}>
            {busy ? "만드는 중…" : draft ? `${year} 초안 만들기` : `${year}년 입력 시작`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Choice<T extends string>({
  name,
  legend,
  options,
  value,
  onChange,
  disabled,
}: {
  name: string;
  legend: string;
  options: [T, string][];
  value: T | null;
  onChange: (value: T) => void;
  disabled: boolean;
}) {
  return (
    <fieldset>
      <legend className="mb-1 font-bold">{legend}</legend>
      {options.map(([v, label]) => (
        <label key={v} className={cn("flex cursor-pointer items-center gap-2 py-0.5 font-semibold", value === v && "text-blue")}>
          <input type="radio" name={name} checked={value === v} onChange={() => onChange(v)} disabled={disabled} />
          {label}
        </label>
      ))}
    </fieldset>
  );
}
