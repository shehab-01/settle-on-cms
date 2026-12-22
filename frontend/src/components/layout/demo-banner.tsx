"use client";

import { DEMO_BUTTONS } from "@/data/home";
import { useUIStore } from "@/stores/ui-store";

/**
 * 데모 시나리오 banner (WO-13, WO §7 홈): while a home demo preset (안정·위험 대학) is chosen, every dashboard
 * page says so, so example numbers are never read as the school's real data. Not persisted: a reload goes back
 * to 실데이터.
 */
export function DemoBanner() {
  const scenario = useUIStore((s) => s.demoScenario);
  const setScenario = useUIStore((s) => s.setDemoScenario);
  if (scenario === "live") return null;
  const name = DEMO_BUTTONS.find((b) => b.id === scenario)?.label ?? scenario;
  return (
    <div
      role="status"
      className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 border-b border-amber-200 bg-amber-lt px-4 py-2 text-[12px] font-semibold text-amber-ink"
    >
      <span>
        <b>데모 시나리오 · {name}</b> — 예시 화면입니다. 숫자는 설명용이며 실제 데이터가 아닙니다.
      </span>
      <button
        type="button"
        onClick={() => setScenario("live")}
        className="rounded-md border border-amber-300 bg-white px-2.5 py-0.5 text-[11.5px] font-bold text-amber-ink hover:bg-amber-50"
      >
        실데이터로 돌아가기
      </button>
    </div>
  );
}
