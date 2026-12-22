import type { DemoScenario } from "@/stores/ui-store";

export type NextAction = { label: string; cta: string; href: string };

export const NEXT_ACTIONS: NextAction[] = [
  { label: "TOPIK 미충족 18명 개선 필요", cta: "대상자 조회", href: "/dashboard/language/list" },
  { label: "법령교육 미이수 25명 조치 필요", cta: "명단 보기", href: "/dashboard/law-education/list" },
  { label: "체류만료 예정자 7명 확인 필요", cta: "명단 보기", href: "/dashboard/illegal-stay/risk" },
];

export type TodoAction = { label: string; href?: string; report?: boolean };
export type TodoCard = {
  key: "visa" | "lang" | "lawedu" | "docs";
  label: string;
  tone: "urgent" | "warn" | "info";
  actions: TodoAction[];
};

export const TODO_CARDS: TodoCard[] = [
  {
    key: "visa",
    label: "체류만료 30일 이내",
    tone: "urgent",
    actions: [
      { label: "학생명단 보기", href: "/dashboard/illegal-stay/risk" },
      { label: "안내 메시지 발송", href: "/dashboard/illegal-stay/alert" },
      { label: "체류연장 안내", href: "/dashboard/visa/extension" },
    ],
  },
  {
    key: "lang",
    label: "TOPIK 기준 미달",
    tone: "warn",
    actions: [
      { label: "대상자 조회", href: "/dashboard/language/list" },
      { label: "안내 메일 발송", href: "/dashboard/language/alert" },
      { label: "보고서 생성", report: true },
    ],
  },
  {
    key: "lawedu",
    label: "법령교육 미이수",
    tone: "warn",
    actions: [
      { label: "대상자 조회", href: "/dashboard/law-education/list" },
      { label: "안내 메일 발송", href: "/dashboard/law-education/alert" },
    ],
  },
  {
    key: "docs",
    label: "교육부 제출자료 미작성",
    tone: "info",
    actions: [
      { label: "제출자료 보기", href: "/dashboard/history/docs" },
      { label: "보고서 생성", report: true },
    ],
  },
];

/** The three demo presets ("live" renders real /home/summary data instead). */
export type DemoPreset = Exclude<DemoScenario, "live">;

export type ScenarioData = {
  /** which of the 4 status segments is "current" */
  status: "stable" | "watch" | "warning" | "risk";
  todos: Record<TodoCard["key"], string>;
  showRisk: boolean;
};

export const DEMO_SCENARIOS: Record<DemoPreset, ScenarioData> = {
  stable: {
    status: "stable",
    todos: { visa: "0명", lang: "12명", lawedu: "4명", docs: "0건" },
    showRisk: false,
  },
  watch: {
    status: "watch",
    todos: { visa: "7명", lang: "249명", lawedu: "237명", docs: "2건" },
    showRisk: true,
  },
  risk: {
    status: "risk",
    todos: { visa: "23명", lang: "401명", lawedu: "412명", docs: "5건" },
    showRisk: true,
  },
};

export const DEMO_BUTTONS: { id: DemoScenario; label: string }[] = [
  { id: "live", label: "실데이터 (업로드 기반)" },
  { id: "stable", label: "안정 대학" },
  { id: "watch", label: "인증 위험 대학" },
  { id: "risk", label: "실태조사 위험 대학" },
];

/** 4-tier status row definition. */
export const STATUS_SEGMENTS = [
  // v2.3 track verdict tiers (components/home/status-row.tsx)
  { key: "stable", label: "안정", sub: "요건 충족 · 미해당 (예상)", color: "var(--c-safe)" },
  { key: "watch", label: "주의", sub: "판정 보류 · 확정 불가", color: "var(--c-watch)" },
  { key: "warning", label: "경고", sub: "불합격 후보", color: "var(--c-warning)" },
  { key: "risk", label: "위험", sub: "요건 미충족 · 지정 대상", color: "var(--c-risk)" },
] as const;

/** Home charts (ported from the Chart.js calls). */
export const VISA_DIST = [
  { label: "D-2", value: 793 },
  { label: "D-10", value: 31 },
  { label: "E-7", value: 14 },
  { label: "F-2", value: 9 },
];

export const NATION_DIST = [
  { label: "중국", value: 356 },
  { label: "베트남", value: 237 },
  { label: "우즈벡", value: 76 },
  { label: "몽골", value: 59 },
  { label: "기타", value: 119 },
];
