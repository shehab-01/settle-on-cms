"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { YearEditable } from "@/components/common/year-editable";
import { useIndicatorTrends } from "@/components/common/indicator-dashboard";
import { TrendChartOrEmpty } from "@/components/common/trend-chart";
import { SettleOnChecks } from "@/components/ieqas/checks";
import { fmtInt, fmtRatio, judgmentLook, marginText, warningChecks } from "@/components/ieqas/format";
import { IndicatorHeader, LoadState, useIndicator, useSchool } from "@/components/ieqas/indicator-shell";
import { updateTenantConfig, type TenantConfig } from "@/lib/api/tenant";

/**
 * 불법체류율 (참고용, WO-07): 법무부 computes the official value and schools do not submit it, so this page
 * shows SettleOn's reference value — the school's 법무부 count when entered, else an estimate from form (5).
 * Changing the count re-runs the rule engine (it replaces the old v2.2 threshold simulator).
 */
export default function Page() {
  const [config, reloadConfig] = useSchool();
  const { detail, error, reload } = useIndicator("illegal_stay");
  const trends = useIndicatorTrends();

  function saved() {
    reloadConfig();
    reload();
  }

  const stage = detail?.after;
  const d = (stage?.detail ?? {}) as {
    source?: string;
    basis_date?: string;
    window?: [string, string];
    rule?: string;
    primary_threshold?: string;
    alt_threshold?: string | null;
  };
  const look = stage ? judgmentLook(stage.judgment, stage.status) : null;

  return (
    <>
      <IndicatorHeader
        title="불법체류율 (참고용)"
        config={config}
        breadcrumb={["인증관리", "불법체류율", "모니터링 현황"]}
        intro="공식 불법체류율은 법무부가 산정하며 대학에 공개되지 않고, 대학은 이 값을 제출하지 않습니다. 기본요건 확인용 참고 값입니다."
      />
      <LoadState error={error} loading={!detail && !error} />
      {detail && stage && (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-[1fr_1fr]">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-[13px] font-bold text-slate-800">불법체류율</span>
                <Pill tone="slate">참고용</Pill>
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-[28px] font-extrabold tabular-nums text-slate-900">
                  {stage.ratio !== null ? `${fmtRatio(stage.ratio)}%` : "—"}
                </span>
                <span className="text-[12px] font-semibold text-slate-500">
                  {fmtInt(stage.numerator)}명 / 재적 {fmtInt(stage.denominator)}명
                </span>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-[11.5px] font-semibold text-slate-500">
                기준 {stage.threshold ?? "—"}
                {look && <Pill tone={look.tone}>{look.text}</Pill>}
                {marginText(stage) && <span>{marginText(stage)}</span>}
              </div>
              <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[11.5px]">
                <dt className="font-bold text-slate-400">산정 근거</dt>
                <dd className="font-semibold text-slate-700">
                  {d.source === "official" ? "법무부 통보 인원 (대학 입력)" : "체류 기록(양식 5)으로 추정"}
                </dd>
                {d.window && (
                  <>
                    <dt className="font-bold text-slate-400">기간</dt>
                    <dd className="font-semibold text-slate-700">
                      {d.window[0]} ~ {d.window[1]} (재적 기준일 {d.basis_date})
                    </dd>
                  </>
                )}
                {d.rule === "alt" && d.alt_threshold && (
                  <>
                    <dt className="font-bold text-slate-400">완화 기준</dt>
                    <dd className="font-semibold text-slate-700">중도탈락률 충족 → {d.alt_threshold}</dd>
                  </>
                )}
              </dl>
            </div>
            <YearEditable>
              <OfficialCount config={config} onSaved={saved} />
            </YearEditable>
          </div>
          <SettleOnChecks checks={warningChecks(stage)} />
          <SectionCard title="연도별 추이">
            <TrendChartOrEmpty points={trends?.["ILLEGAL_STAY"]} color="var(--red)" />
          </SectionCard>
        </div>
      )}
    </>
  );
}

function OfficialCount({ config, onSaved }: { config: TenantConfig | null; onSaved: () => void }) {
  const [count, setCount] = React.useState("");
  const [enrolled, setEnrolled] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [message, setMessage] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!config) return;
    setCount(config.illegal_stay_count_official?.toString() ?? "");
    setEnrolled(config.enrolled_foreign_count?.toString() ?? "");
  }, [config]);

  const num = (v: string) => (v.trim() === "" ? null : Number(v));

  async function save() {
    const c = num(count);
    const e = num(enrolled);
    if ((c !== null && (!Number.isInteger(c) || c < 0)) || (e !== null && (!Number.isInteger(e) || e < 0))) {
      setMessage("0 이상의 정수를 입력하세요.");
      return;
    }
    setSaving(true);
    setMessage(null);
    try {
      await updateTenantConfig({ illegal_stay_count_official: c, enrolled_foreign_count: e });
      setMessage("저장했습니다. 다시 계산했습니다.");
      onSaved();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "저장하지 못했습니다.");
    } finally {
      setSaving(false);
    }
  }

  const input =
    "h-9 w-full rounded-md border border-slate-200 bg-amber-lt px-2 text-[13px] font-semibold tabular-nums text-slate-800";
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-3 text-[13px] font-bold text-slate-800">법무부 통보 인원 입력</div>
      <div className="grid grid-cols-2 gap-3">
        <label className="flex flex-col gap-1 text-[11.5px] font-bold text-slate-500">
          불법체류자 수 (명)
          <input value={count} onChange={(e) => setCount(e.target.value)} inputMode="numeric" placeholder="비우면 추정" className={input} />
        </label>
        <label className="flex flex-col gap-1 text-[11.5px] font-bold text-slate-500">
          재적 외국인학생 수 (4.1 기준)
          <input value={enrolled} onChange={(e) => setEnrolled(e.target.value)} inputMode="numeric" placeholder="비우면 명단 인원" className={input} />
        </label>
      </div>
      <div className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">
        법무부에서 통보받은 인원이 있으면 입력합니다. 비워 두면 체류 기록(양식 5)으로 추정합니다. 저장하면 규정
        기준(규모별 인원·비율)으로 다시 판정합니다. 불법체류자는 소명으로 제외할 수 없습니다.
      </div>
      <div className="mt-3 flex items-center gap-3">
        <button
          type="button"
          onClick={save}
          disabled={saving || !config}
          className="rounded-md bg-blue px-3.5 py-1.5 text-[12px] font-bold text-white hover:brightness-110 disabled:opacity-50"
        >
          저장 후 다시 계산
        </button>
        {message && <span className="text-[11.5px] font-semibold text-slate-600">{message}</span>}
      </div>
    </div>
  );
}
