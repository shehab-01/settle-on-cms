"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { putReview, type IndicatorDetail, type IndicatorKey, type Stage } from "@/lib/api/ieqas";
import { cn } from "@/lib/utils";
import { useClosedYear } from "@/stores/year-store";

import { fmtRatio, judgmentLook, marginText } from "./format";
import { HelpTip, type HelpKey } from "./help-tip";

export type FormCell = {
  label: string;
  value: React.ReactNode;
  /** a value the school enters or checks (the form's yellow cell) */
  input?: boolean;
  /** the form's own explanation of the column (WO-V7) */
  help?: HelpKey;
};

type FormStageProps = {
  indicator: IndicatorKey;
  stage: Stage;
  /** e.g. "1. 외국인 유학생 등록금 부담률 (단위 %)" */
  title: string;
  /** the form's 산식 or note about this block, opened from the title (WO-V7) */
  help?: HelpKey;
  /** e.g. "★소명자 반영 전" */
  badge: string;
  cells: FormCell[];
  /** a form table of several rows (e.g. B-1's program list), shown in place of ``cells`` */
  table?: React.ReactNode;
  note?: React.ReactNode;
  /** hide 대학 검토 값 (e.g. a stage the form has no review cell for) */
  noReview?: boolean;
  onSaved?: (detail: IndicatorDetail) => void;
};

/**
 * One block of the official form (WO-20): 재단 양식 값 (calculated) · 대학 검토 값 (typed by the school) ·
 * TRUE 여부, then the form's input cells as one row, and the formula note.
 */
export function FormStage({ indicator, stage, title, help, badge, cells, table, note, noReview, onSaved }: FormStageProps) {
  const look = judgmentLook(stage.judgment, stage.status);
  const margin = marginText(stage);
  const provisional = stage.status === "missing_input" && stage.ratio !== null;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-2">
          <span className="text-[13.5px] font-bold text-slate-800">
            <HelpTip k={help}>{title}</HelpTip>
          </span>
          <span className="text-[11px] font-bold text-purple">{badge}</span>
        </div>
        <div className="flex items-center gap-2">
          {stage.threshold && (
            <span className="text-[11px] font-semibold text-slate-400">기준 {stage.threshold}</span>
          )}
          <Pill tone={look.tone}>{look.text}</Pill>
          {margin && stage.status !== "missing_input" && (
            <span className="text-[11px] font-semibold text-slate-500">{margin}</span>
          )}
        </div>
      </div>

      <div className={cn("grid gap-2", noReview ? "grid-cols-1" : "grid-cols-1 sm:grid-cols-3")}>
        <ValueBox label="재단 양식 값 (입력 시 자동 계산)">
          <span className="text-[22px] font-extrabold tabular-nums text-slate-900">{fmtRatio(stage.ratio)}</span>
          {provisional && <span className="ml-2 text-[11px] font-bold text-orange">잠정</span>}
        </ValueBox>
        {!noReview && (
          <>
            <ReviewBox indicator={indicator} stage={stage} onSaved={onSaved} />
            <ValueBox label="TRUE 여부 확인">
              <MatchText match={stage.review?.match ?? null} hasReview={!!stage.review} />
            </ValueBox>
          </>
        )}
      </div>

      {table && <div className="mt-3 overflow-x-auto">{table}</div>}
      {!table && cells.length > 0 && (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-max border-collapse text-[11.5px]">
            <thead>
              <tr>
                {cells.map((c) => (
                  <th
                    key={c.label}
                    className="border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left font-bold text-slate-500"
                  >
                    <HelpTip k={c.help}>{c.label}</HelpTip>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr>
                {cells.map((c) => (
                  <td
                    key={c.label}
                    className={cn(
                      "border border-slate-200 px-2.5 py-1.5 text-right font-bold tabular-nums text-slate-800",
                      c.input && "bg-amber-lt",
                    )}
                  >
                    {c.value}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      )}
      {note && <div className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">{note}</div>}
    </div>
  );
}

function ValueBox({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2.5">
      <div className="mb-1 text-[10.5px] font-bold text-slate-400">{label}</div>
      <div className="flex min-h-[30px] items-center">{children}</div>
    </div>
  );
}

function MatchText({ match, hasReview }: { match: boolean | null; hasReview: boolean }) {
  if (!hasReview) return <span className="text-[13px] font-bold text-slate-300">입력 대기</span>;
  if (match === null) return <span className="text-[13px] font-bold text-slate-400">비교 불가</span>;
  return (
    <span className={cn("text-[18px] font-extrabold", match ? "text-green" : "text-red")}>
      {match ? "TRUE" : "FALSE"}
    </span>
  );
}

function ReviewBox({
  indicator,
  stage,
  onSaved,
}: {
  indicator: IndicatorKey;
  stage: Stage;
  onSaved?: (detail: IndicatorDetail) => void;
}) {
  const stored = stage.review?.value ?? "";
  const closed = useClosedYear() !== null;
  const [value, setValue] = React.useState(stored);
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => setValue(stored), [stored]);

  async function save() {
    if (value.trim() === stored) return;
    setSaving(true);
    setError(null);
    try {
      onSaved?.(await putReview(indicator, stage.stage, value));
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장하지 못했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="rounded-lg border border-amber/50 bg-amber-lt px-3 py-2.5">
      <div className="mb-1 text-[10.5px] font-bold text-amber-ink">대학 검토 값 (직접 기입)</div>
      <div className="flex items-center gap-1.5">
        <input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onBlur={save}
          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
          inputMode="decimal"
          placeholder="예: 84.66"
          aria-label={`대학 검토 값 (${stage.stage === "before" ? "소명 전" : "소명 후"})`}
          className="h-[30px] w-full min-w-0 rounded border border-amber/40 bg-white px-2 text-[15px] font-bold tabular-nums text-slate-900 outline-none focus:border-blue"
          disabled={saving || closed}
        />
      </div>
      {error && <div className="mt-1 text-[10.5px] font-semibold text-red">{error}</div>}
    </div>
  );
}
