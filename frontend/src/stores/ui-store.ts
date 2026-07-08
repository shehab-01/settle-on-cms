import { create } from "zustand";

/**
 * Cross-cutting UI state only — NOT server data (that's `lib/api/*`) and NOT
 * navigation (that's the URL). Lives here because these are triggered from
 * many unrelated components:
 *
 *  - student drawer: opened from home cards, every 명단 table, and search
 *  - risk-score modal: opened from the 학생 명단 위험점수 chips
 *  - demo scenario: "live" (default) renders real /home/summary data; the
 *    안정/주의/위험 presets rewrite the home dashboard for demos
 *
 * Anything owned by a single screen (a form's preview modal, a collapsible
 * section) should stay in local useState, not here.
 */

export type DemoScenario = "live" | "stable" | "watch" | "risk";

type UIState = {
  // student profile drawer
  drawerStudentId: string | null;
  openStudent: (id: string) => void;
  closeStudent: () => void;

  // risk-score modal
  riskStudentId: string | null;
  openRisk: (id: string) => void;
  closeRisk: () => void;

  // home demo scenario
  demoScenario: DemoScenario;
  setDemoScenario: (s: DemoScenario) => void;
};

export const useUIStore = create<UIState>((set) => ({
  drawerStudentId: null,
  openStudent: (id) => set({ drawerStudentId: id }),
  closeStudent: () => set({ drawerStudentId: null }),

  riskStudentId: null,
  openRisk: (id) => set({ riskStudentId: id }),
  closeRisk: () => set({ riskStudentId: null }),

  demoScenario: "live",
  setDemoScenario: (s) => set({ demoScenario: s }),
}));
