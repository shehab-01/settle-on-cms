import type { DemoScenario } from "@/stores/ui-store";

/** Per-indicator readiness bars (fixed across scenarios in the original). */
export type ReadinessBar = { value: string; name: string; pct: number };

export const READINESS_BARS: ReadinessBar[] = [
  { value: "18/20", name: "불법체류율", pct: 90 },
  { value: "17/20", name: "중도탈락률", pct: 85 },
  { value: "18/20", name: "등록금부담률", pct: 90 },
  { value: "19/20", name: "법령이수율", pct: 95 },
  { value: "15/20", name: "언어능력", pct: 75 },
];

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
  score: number;
  statusLabel: string;
  /** which of the 4 status segments is "current" */
  status: "stable" | "watch" | "warning" | "risk";
  /** month-over-month delta badge (demo only — no snapshot history in live data) */
  delta?: string;
  todos: Record<TodoCard["key"], string>;
  showRisk: boolean;
};

export const DEMO_SCENARIOS: Record<DemoPreset, ScenarioData> = {
  stable: {
    score: 96,
    statusLabel: "인증 유지 가능성 : 매우 높음",
    status: "stable",
    delta: "▲ 지난달 대비 +5점",
    todos: { visa: "0명", lang: "12명", lawedu: "4명", docs: "0건" },
    showRisk: false,
  },
  watch: {
    score: 87,
    statusLabel: "인증 유지 가능성 : 높음",
    status: "watch",
    delta: "▲ 지난달 대비 +3점",
    todos: { visa: "7명", lang: "249명", lawedu: "237명", docs: "2건" },
    showRisk: true,
  },
  risk: {
    score: 54,
    statusLabel: "인증 유지 가능성 : 낮음 — 즉시 조치 필요",
    status: "risk",
    delta: "▼ 지난달 대비 -8점",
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
  { key: "stable", label: "안정", sub: "전 지표 충분한 여유", color: "var(--c-safe)" },
  { key: "watch", label: "주의", sub: "근접관리 필요", color: "var(--c-watch)" },
  { key: "warning", label: "경고", sub: "기준 임박 초과", color: "var(--c-warning)" },
  { key: "risk", label: "위험", sub: "실태조사 대상", color: "var(--c-risk)" },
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
