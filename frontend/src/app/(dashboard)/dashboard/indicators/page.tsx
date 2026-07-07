"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { MeterRow } from "@/components/common/meter-row";
import { Notice } from "@/components/common/notice";
import { Pill } from "@/components/common/pill";
import {
  getCertificationSummary,
  type CertificationSummary,
  type SummaryIndicator,
} from "@/lib/api/indicators";

function GroupLabel({ children, first }: { children: React.ReactNode; first?: boolean }) {
  return (
    <div
      className={
        "mb-[9px] text-[10px] font-bold uppercase tracking-[.07em] text-slate-400" +
        (first ? "" : " mt-4")
      }
    >
      {children}
    </div>
  );
}

const GREEN = "var(--green)";
const AMBER = "var(--amber)";
const AMBER_INK = "var(--amber-ink)";
const EMPTY = "#e2e8f0"; // slate-200 — for "데이터 없음" bars

/** Fuller = better for every indicator: higher-is-better fills by value;
 *  lower-is-better fills by (100 - value). */
function fill(valueStr: string, lowerBetter: boolean): number {
  const v = Number(valueStr);
  if (Number.isNaN(v)) return 0;
  const p = lowerBetter ? 100 - v : v;
  return Math.max(0, Math.min(100, Math.round(p)));
}

function IndicatorMeter({
  label,
  ind,
  lowerBetter,
}: {
  label: string;
  ind: SummaryIndicator;
  lowerBetter: boolean;
}) {
  if (!ind) {
    return <MeterRow label={label} pct={0} value="데이터 없음" color={EMPTY} />;
  }
  return (
    <MeterRow
      label={label}
      pct={fill(ind.value, lowerBetter)}
      value={`${ind.value}%`}
      color={ind.passed ? GREEN : AMBER}
      valueColor={ind.passed ? undefined : AMBER_INK}
    />
  );
}

function LanguageMeter({ lang }: { lang: CertificationSummary["core"]["language"] }) {
  const n = lang.new;
  const e = lang.enrolled;
  if (!n && !e) {
    return <MeterRow label="공인언어능력" pct={0} value="데이터 없음" color={EMPTY} />;
  }
  const nv = n ? Number(n.value) : NaN;
  const ev = e ? Number(e.value) : NaN;
  const lo = Math.min(Number.isNaN(nv) ? 100 : nv, Number.isNaN(ev) ? 100 : ev);
  const pct = Math.max(0, Math.min(100, Math.round(lo)));
  const value = `신입 ${n ? n.value : "-"}% · 재학 ${e ? e.value : "-"}%`;
  return (
    <MeterRow
      label="공인언어능력"
      pct={pct}
      value={value}
      color={lang.passed ? GREEN : AMBER}
      valueColor={lang.passed ? undefined : AMBER_INK}
    />
  );
}

export default function Page() {
  const [data, setData] = React.useState<CertificationSummary | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    let alive = true;
    getCertificationSummary()
      .then((d) => alive && setData(d))
      .catch((e) => alive && setError(e instanceof Error ? e.message : "불러오지 못했습니다."));
    return () => {
      alive = false;
    };
  }, []);

  const coreTotal = data ? Object.keys(data.core.passed_flags).length : 0;
  const total = 1 + coreTotal; // 기본요건 + 핵심지표
  const met = data ? (data.mandatory.passed ? 1 : 0) + data.core.passed_count : 0;

  return (
    <>
      <PageHeader
        title="정량지표 5종 종합 현황"
        subtitle="통합 Rule Engine 기반 자동판정"
        breadcrumb={["정량지표", "5개 지표 종합"]}
      />
      <SectionCard
        title="지표별 달성 현황"
        action={
          data ? (
            <Pill tone={data.certified ? "green" : "amber"}>{met} / {total} 충족</Pill>
          ) : undefined
        }
      >
        {error && (
          <div className="rounded-md border border-red-200 bg-red-50 px-[13px] py-[10px] text-[11.5px] font-semibold text-red-600">
            {error}
          </div>
        )}
        {!data && !error && (
          <div className="py-6 text-center text-xs font-semibold text-slate-400">
            불러오는 중…
          </div>
        )}
        {data && (
          <>
            <GroupLabel first>기본요건</GroupLabel>
            <IndicatorMeter label="불법체류율" ind={data.mandatory.illegal_stay} lowerBetter />

            <GroupLabel>
              핵심지표 ({coreTotal}개 중 {data.core.required}개 이상 충족)
            </GroupLabel>
            <IndicatorMeter label="중도탈락률" ind={data.core.dropout} lowerBetter />
            <IndicatorMeter label="등록금부담률" ind={data.core.tuition} lowerBetter={false} />
            <IndicatorMeter label="한국법령이수율" ind={data.core.law_education} lowerBetter={false} />
            <LanguageMeter lang={data.core.language} />
          </>
        )}
      </SectionCard>
      <Notice tone="info">
        좌측 메뉴에서 각 지표를 클릭하면 중간 사이드바에 대시보드 · 명단조회 · 알림발송 등 세부 메뉴가 펼쳐집니다.
      </Notice>
    </>
  );
}
