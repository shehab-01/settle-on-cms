"use client";

import { useUIStore } from "@/stores/ui-store";
import { DEMO_SCENARIOS, READINESS_BARS } from "@/data/home";
import { useHomeSummary } from "@/lib/api/home";

type Bar = { key: string; value: string; name: string; pct: number; warn: boolean };

type StatusKey = "stable" | "watch" | "warning" | "risk";
const PILL: Record<StatusKey, { icon: string; text: string }> = {
  stable: { icon: "✓", text: "현재 인증 유지 가능" },
  watch: { icon: "✓", text: "현재 인증 유지 가능" },
  warning: { icon: "⚠", text: "인증 보완 필요" },
  risk: { icon: "⚠", text: "즉시 조치 필요" },
};

// 교육부 모니터링 제출 마감 — CEO 디자인 기준값(7/31). 확정 시 tenant 설정/백엔드
// 값으로 대체 예정. Client-side countdown only.
function ddayToSubmission(evalYear?: number | null): { days: number; label: string } {
  const now = new Date();
  const baseYear = evalYear ?? now.getFullYear();
  let target = new Date(baseYear, 6, 31); // 7월 31일 (month index 6)
  if (target.getTime() < now.getTime()) target = new Date(baseYear + 1, 6, 31);
  const days = Math.max(0, Math.ceil((target.getTime() - now.getTime()) / 86_400_000));
  return { days, label: "7월 31일" };
}

/**
 * Hero 인증 준비도 gauge — big /100 score + status pill on the left, 교육부 제출 D-day
 * on the right, and the 5 indicator bars as a full-width row across the bottom.
 * `live` = real /home/summary; the 안정/주의/위험 demo presets keep the mock numbers.
 * The month-over-month delta is demo-only (no snapshot history stored in live data).
 */
export function ReadinessGauge() {
  const scenario = useUIStore((s) => s.demoScenario);
  const live = useHomeSummary();

  let score: string;
  let statusKey: StatusKey | null;
  let delta: string | null;
  let bars: Bar[];

  if (scenario === "live") {
    score = live?.score != null ? String(live.score) : "—";
    statusKey = live ? live.status : null;
    delta = null; // MoM delta needs snapshot history the backend doesn't store yet
    bars = (live?.bars ?? []).map((b) => ({
      key: b.key,
      value: b.has_data ? `${b.score}/${b.max}` : "—",
      name: b.name,
      pct: b.pct,
      warn: b.has_data && b.passed === false,
    }));
  } else {
    const d = DEMO_SCENARIOS[scenario];
    score = String(d.score);
    statusKey = d.status;
    delta = d.delta ?? null;
    bars = READINESS_BARS.map((b) => ({
      key: b.name,
      value: b.value,
      name: b.name,
      pct: b.pct,
      warn: b.pct < 80,
    }));
  }

  const pill = statusKey ? PILL[statusKey] : null;
  const dday = ddayToSubmission(live?.eval_year);

  return (
    <div className="rounded-2xl bg-gradient-to-br from-[#2B4BC0] to-[#2563EB] px-6 py-6 text-white shadow-[0_10px_30px_rgba(37,99,235,.28)] sm:px-8 sm:py-7">
      {/* top row — score + pill (left), 제출 D-day (right) */}
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div>
          <div className="mb-2 text-[12px] font-bold uppercase tracking-[.08em] opacity-70">
            교육국제화 인증 준비도
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-[56px] font-black leading-none tracking-[-3px] sm:text-[64px]">
              {score}
            </span>
            <span className="text-[22px] font-semibold opacity-70">점</span>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            {pill && (
              <span className="rounded-full bg-white/15 px-3.5 py-1 text-[12px] font-bold ring-1 ring-white/25">
                {pill.icon} {pill.text}
              </span>
            )}
            {delta && <span className="text-[12px] font-semibold opacity-85">{delta}</span>}
          </div>
        </div>

        <div className="text-right">
          <div className="mb-1 text-[12px] font-semibold uppercase tracking-[.04em] opacity-70">
            교육부 제출까지
          </div>
          <div className="text-[40px] font-black leading-none tracking-[-1px]">{dday.days}</div>
          <div className="mt-1.5 text-[12px] font-semibold opacity-75">일 남음 · {dday.label}</div>
        </div>
      </div>

      {/* bars row — full-width across the bottom */}
      <div className="mt-7 grid grid-cols-2 gap-x-8 gap-y-4 sm:grid-cols-3 lg:grid-cols-5">
        {bars.map((b) => (
          <div key={b.key}>
            <div className="mb-2 text-[11px] font-semibold opacity-75">{b.name}</div>
            <div className="h-1 overflow-hidden rounded-full bg-white/20">
              <div
                className="h-full rounded-full"
                style={{ width: `${b.pct}%`, background: b.warn ? "#FBBF24" : "#ffffff" }}
              />
            </div>
            <div
              className="mt-2 text-[12px] font-bold"
              style={b.warn ? { color: "#FBBF24" } : undefined}
            >
              {b.value}
              {b.warn && b.value !== "—" ? " ⚠" : ""}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
