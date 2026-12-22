"use client";

import { useUIStore } from "@/stores/ui-store";
import { DEMO_SCENARIOS, TODO_CARDS } from "@/data/home";
import { useHomeSummary } from "@/lib/api/home";
import { ActionButton } from "@/components/common/action-button";
import { cn } from "@/lib/utils";

const TONE: Record<string, string> = {
  urgent: "text-red",
  warn: "text-amber-ink",
  info: "text-blue",
};

const UNIT: Record<string, string> = { visa: "명", lang: "명", lawedu: "명", docs: "건" };

export function TodoGrid() {
  const scenario = useUIStore((s) => s.demoScenario);
  const live = useHomeSummary();

  // live = real counts from /home/summary (visa expiry ≤30d, 언어능력/법령 shortfalls after 소명,
  // 미작성 evidence); demo presets keep the hardcoded scenario numbers.
  const todos: Record<string, string> =
    scenario === "live"
      ? Object.fromEntries(
          (["visa", "lang", "lawedu", "docs"] as const).map((k) => [
            k,
            live == null || live.todos[k] == null ? "—" : `${live.todos[k]}${UNIT[k]}`,
          ]),
        )
      : DEMO_SCENARIOS[scenario].todos;

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {TODO_CARDS.map((card) => (
        <div
          key={card.key}
          className="rounded-xl border border-slate-100 bg-white p-4 shadow-[0_1px_2px_rgba(16,24,40,.05)] transition hover:-translate-y-px hover:shadow-[0_2px_6px_rgba(16,24,40,.06)]"
        >
          <div className="mb-[7px] text-[11px] font-bold text-slate-400">{card.label}</div>
          <div className={cn("text-[23px] font-extrabold tracking-tight", TONE[card.tone])}>
            {todos[card.key]}
          </div>
          <div className="mt-[11px] flex flex-wrap gap-1.5">
            {card.actions.map((a, i) => (
              <ActionButton
                key={a.label}
                href={a.href}
                variant={i === 0 ? "primary" : "secondary"}
              >
                {a.label}
              </ActionButton>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
