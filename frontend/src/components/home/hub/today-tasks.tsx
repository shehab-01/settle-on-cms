"use client";

import * as React from "react";

import { useUIStore } from "@/stores/ui-store";
import { DEMO_SCENARIOS } from "@/data/home";
import { useHomeSummary } from "@/lib/api/home";
import { getRiskTop5 } from "@/lib/api/students";
import { ActionButton } from "@/components/common/action-button";
import { cn } from "@/lib/utils";

type TodoKey = "visa" | "lang" | "lawedu" | "docs";
const TONE: Record<string, string> = {
  urgent: "text-red",
  warn: "text-amber-ink",
  info: "text-blue",
};

/**
 * 오늘 해야 할 업무 — 5 task cards from real /home/summary counts (+ 위험학생 count
 * from /students/risk/top5). The mock's 6th "공지 발송" card is dropped (notice is
 * a disabled product feature).
 */
export function TodayTasks() {
  const scenario = useUIStore((s) => s.demoScenario);
  const live = useHomeSummary();
  const [riskCount, setRiskCount] = React.useState<number | null>(null);

  React.useEffect(() => {
    getRiskTop5()
      .then((r) => setRiskCount(r.length))
      .catch(() => setRiskCount(null));
  }, []);

  const todoValue = (k: TodoKey, unit: string): string => {
    if (scenario !== "live") return DEMO_SCENARIOS[scenario].todos[k];
    if (live == null || live.todos[k] == null) return "—";
    return `${live.todos[k]}${unit}`;
  };

  const riskValue =
    scenario === "live"
      ? riskCount == null
        ? "—"
        : `${riskCount}명`
      : DEMO_SCENARIOS[scenario].showRisk
        ? "5명"
        : "0명";

  const cards = [
    { key: "visa", label: "비자 만료 예정", meta: "30일 이내 · 즉시 안내", tone: "urgent", value: todoValue("visa", "명"), href: "/dashboard/visa/expire" },
    { key: "risk", label: "위험학생", meta: "위험점수 상위", tone: "urgent", value: riskValue, href: "/dashboard/students" },
    { key: "lawedu", label: "법령교육 미이수", meta: "조치 필요", tone: "warn", value: todoValue("lawedu", "명"), href: "/dashboard/law-education/list" },
    { key: "lang", label: "TOPIK 미충족", meta: "언어능력 기준 미달", tone: "warn", value: todoValue("lang", "명"), href: "/dashboard/language/list" },
    { key: "docs", label: "교육부 제출자료", meta: "미작성", tone: "info", value: todoValue("docs", "건"), href: "/dashboard/history/docs" },
  ];

  return (
    <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 xl:grid-cols-5">
      {cards.map((c) => (
        <div
          key={c.key}
          className="flex flex-col gap-1.5 rounded-xl border border-slate-100 bg-white p-4 shadow-[0_1px_2px_rgba(16,24,40,.05)]"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[10.5px] font-bold text-slate-400">{c.label}</span>
            <span className={cn("text-[22px] font-black leading-none tracking-tight", TONE[c.tone])}>
              {c.value}
            </span>
          </div>
          <div className="text-[10.5px] font-medium text-slate-400">{c.meta}</div>
          <ActionButton href={c.href} variant="secondary" className="mt-1 self-start">
            바로가기 →
          </ActionButton>
        </div>
      ))}
    </div>
  );
}
