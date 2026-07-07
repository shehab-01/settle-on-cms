"use client";

import * as React from "react";

import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { Pill } from "@/components/common/pill";
import {
  getCertificationSummary,
  getIndicatorTrends,
  type CertificationSummary,
  type IndicatorTrends,
  type SummaryIndicator,
} from "@/lib/api/indicators";

/** Fetch indicator trend series once (across eval years). */
export function useIndicatorTrends() {
  const [trends, setTrends] = React.useState<IndicatorTrends | null>(null);
  React.useEffect(() => {
    let alive = true;
    getIndicatorTrends()
      .then((t) => alive && setTrends(t))
      .catch(() => alive && setTrends({}));
    return () => {
      alive = false;
    };
  }, []);
  return trends;
}

/** Fetch the certification summary once for a dashboard page. */
export function useCertificationSummary() {
  const [summary, setSummary] = React.useState<CertificationSummary | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  React.useEffect(() => {
    let alive = true;
    getCertificationSummary()
      .then((s) => alive && setSummary(s))
      .catch((e) =>
        alive && setError(e instanceof Error ? e.message : "지표를 불러오지 못했습니다."),
      );
    return () => {
      alive = false;
    };
  }, []);
  return { summary, error };
}

type Tone = "default" | "good" | "bad" | "warn";

function toneFor(ind: SummaryIndicator): Tone {
  if (!ind) return "default";
  if (ind.risk_status && ind.risk_status !== "NORMAL") return "bad";
  return ind.passed ? "good" : "bad";
}

function numDenom(ind: SummaryIndicator): string | undefined {
  if (!ind || ind.numerator == null || ind.denominator == null) return undefined;
  return `${ind.numerator}명 / ${ind.denominator}명`;
}

/** Live status badge for the PageHeader `right` slot. */
export function IndicatorBadge({ ind }: { ind: SummaryIndicator }) {
  if (!ind) return <Pill tone="slate">데이터 없음</Pill>;
  if (ind.risk_status && ind.risk_status !== "NORMAL") {
    return (
      <Pill tone={ind.risk_status === "INVESTIGATION_RISK" ? "red" : "orange"}>
        {ind.risk_status}
      </Pill>
    );
  }
  return ind.passed ? <Pill tone="green">충족</Pill> : <Pill tone="red">미달</Pill>;
}

/** Standard 3-card KPI row for a single-value indicator. `valueLabel` names the
 *  산출값 card; `third` overrides the default 판정 card (illegal-stay uses this). */
export function IndicatorKpis({
  ind,
  valueLabel = "산출값",
  valueSub,
  third,
}: {
  ind: SummaryIndicator;
  valueLabel?: string;
  /** override the 산출값 sub (default: "{num}명 / {denom}명") — e.g. tuition,
   *  whose numerator/denominator are money averages, not people. */
  valueSub?: React.ReactNode;
  third?: React.ReactNode;
}) {
  return (
    <KpiGrid cols={3}>
      <KpiCard
        label={valueLabel}
        value={ind?.value_label ?? "–"}
        valueTone={toneFor(ind)}
        sub={valueSub ?? numDenom(ind)}
      />
      <KpiCard
        label="적용 기준"
        value={ind?.threshold_label ?? "–"}
        valueClassName="text-[19px]"
        sub={ind?.basis_label ?? undefined}
      />
      {third ?? (
        <KpiCard
          label="판정"
          value={ind ? (ind.passed ? "충족" : "미달") : "–"}
          valueTone={toneFor(ind)}
          valueClassName="text-[19px]"
        />
      )}
    </KpiGrid>
  );
}

/** Language dashboard: two sub-rates (신입생 / 재학생). */
export function LanguageKpis({
  langNew,
  langEnrolled,
}: {
  langNew: SummaryIndicator;
  langEnrolled: SummaryIndicator;
}) {
  const card = (label: string, ind: SummaryIndicator) => (
    <KpiCard
      label={label}
      value={ind?.value_label ?? "–"}
      valueTone={toneFor(ind)}
      sub={
        ind
          ? `기준 ${ind.threshold_label ?? "–"}${
              numDenom(ind) ? ` · ${numDenom(ind)}` : ""
            }`
          : undefined
      }
      tag={
        ind
          ? ind.passed
            ? { label: "기준 충족", tone: "pass" }
            : { label: "기준 미달", tone: "caution" }
          : undefined
      }
    />
  );
  return (
    <KpiGrid cols={2}>
      {card("신입생 충족률", langNew)}
      {card("재학생 충족률", langEnrolled)}
    </KpiGrid>
  );
}
