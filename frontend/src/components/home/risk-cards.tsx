"use client";

import * as React from "react";

import { getRiskTop5 } from "@/lib/api/students";
import { useUIStore } from "@/stores/ui-store";
import { DEMO_SCENARIOS } from "@/data/home";
import type { RiskStudent } from "@/types/student";
import { ActionButton } from "@/components/common/action-button";
import { EmptyState } from "@/components/common/empty-state";
import { cn } from "@/lib/utils";

function scoreTone(score: number) {
  if (score >= 85) return "bg-red-lt text-red";
  if (score >= 72) return "bg-orange-lt text-orange";
  return "bg-amber-lt text-amber-ink";
}

export function RiskCards() {
  const scenario = useUIStore((s) => s.demoScenario);
  const openStudent = useUIStore((s) => s.openStudent);
  const [students, setStudents] = React.useState<RiskStudent[]>([]);
  // live: show whenever the API actually returns risk students; demo presets
  // keep the scenario flag.
  const showRisk =
    scenario === "live" ? students.length > 0 : DEMO_SCENARIOS[scenario].showRisk;

  React.useEffect(() => {
    getRiskTop5().then(setStudents);
  }, []);

  if (!showRisk) {
    return (
      <EmptyState
        title="현재 위험학생이 없습니다"
        sub="최근 30일간 신규 위험학생이 발생하지 않았습니다."
      />
    );
  }

  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
      {students.map((s) => (
        <div
          key={s.id}
          className="rounded-xl border border-slate-100 bg-white p-[15px] shadow-[0_1px_2px_rgba(16,24,40,.05)]"
        >
          <div className="mb-1 flex items-center justify-between">
            <button
              onClick={() => openStudent(s.id)}
              className="text-[13px] font-extrabold text-slate-900 hover:text-blue"
            >
              {s.name}
            </button>
            <span
              className={cn(
                "rounded-full px-2 py-0.5 text-[11px] font-extrabold",
                scoreTone(s.score),
              )}
            >
              {s.score}점
            </span>
          </div>
          <div className="text-[10.5px] font-semibold text-slate-400">
            {s.id} · {s.nation}
          </div>
          <div className="my-[9px] flex flex-col gap-1">
            {s.reasons.map((r, i) => (
              <div
                key={i}
                className="flex gap-[5px] text-[10.5px] font-semibold text-slate-500 before:text-slate-300 before:content-['·']"
              >
                {r.label}
              </div>
            ))}
          </div>
          <div className="flex flex-wrap gap-1.5">
            <ActionButton onClick={() => openStudent(s.id)}>프로필</ActionButton>
            <ActionButton href="/dashboard/operations/counsel" variant="secondary">
              상담기록
            </ActionButton>
            <ActionButton href="/dashboard/illegal-stay/alert" variant="secondary">
              메시지 발송
            </ActionButton>
          </div>
        </div>
      ))}
    </div>
  );
}
