/**
 * Single source of truth for the two-tier sidebar + routing.
 *
 * Primary rail  = `primaryNav`   (the 208px white rail on the left)
 * Secondary rail = `secondaryNav` (the 184px contextual rail that swaps
 *                  contents based on which "group" you're inside)
 *
 * A group's `basePath` is both its landing route AND the prefix used to
 * decide when the secondary rail is visible / which group is active.
 */

export type CertGroupId =
  | "illegal-stay"
  | "dropout"
  | "tuition"
  | "law-education"
  | "language"
  | "history"
  | "visa"
  | "nationality"
  | "operations";

export type PhaseBadge = { text: string; tone: "phase-b" | "phase-c" };

/** `tip` = what the page is for, shown after 0.5 s on the name (WO-34, 2); the words are the CEO's. */
export type PrimaryItem =
  | { type: "link"; label: string; href: string; tip?: string }
  | { type: "cert"; label: string; href: string; badge: string }
  | { type: "group"; id: CertGroupId; label: string; basePath: string; tip?: string }
  | { type: "locked"; label: string; badge?: string };

export type NavGroupId = "cert" | "students" | "reports" | "data" | "settings";

export type PrimarySection = {
  label: string;
  /** a group that opens and closes (WO-34, 1), and how it is on the first visit; without it the label is a plain heading */
  group?: { id: NavGroupId; open: boolean };
  badge?: PhaseBadge;
  /** render a hairline divider above this section (the `.ndiv` in the HTML) */
  divider?: boolean;
  items: PrimaryItem[];
};

export type SecondaryItem = { label: string; href: string; disabled?: boolean };
export type SecondaryGroup = { id: CertGroupId; title: string; items: SecondaryItem[] };

export const DASHBOARD_ROOT = "/dashboard";

export const primaryNav: PrimarySection[] = [
  {
    label: "교육국제화",
    items: [
      { type: "cert", label: "교육국제화 인증관리", href: "/dashboard", badge: "IEQAS" },
    ],
  },
  {
    label: "오늘 업무",
    items: [
      { type: "link", label: "홈", href: "/dashboard/home" },
      { type: "link", label: "업무 캘린더", href: "/dashboard/calendar" },
    ],
  },
  {
    label: "인증관리",
    group: { id: "cert", open: true },
    items: [
      // wireframe v2 order (WO v2.3): track verdict, then the 핵심 indicators, illegal stay last (참고용)
      {
        type: "link", label: "트랙별 종합 판정", href: "/dashboard/indicators",
        tip: "신규인증, 모니터링, 실태조사 중 우리 대학 트랙의 판정을 한눈에 봅니다.",
      },
      { type: "group", id: "tuition", label: "등록금부담률", basePath: "/dashboard/tuition" },
      { type: "group", id: "language", label: "공인언어능력", basePath: "/dashboard/language" },
      { type: "group", id: "law-education", label: "한국법령이수율", basePath: "/dashboard/law-education" },
      { type: "group", id: "dropout", label: "중도탈락률", basePath: "/dashboard/dropout" },
      {
        type: "group", id: "illegal-stay", label: "불법체류율 (참고용)", basePath: "/dashboard/illegal-stay",
        tip: "재단 제출값이 아니라 참고로 계산한 값입니다.",
      },
      {
        type: "link", label: "소명 입력", href: "/dashboard/claims",
        tip: "학생별 사유(소명)를 입력합니다. 입력하면 '소명 후 값'에만 반영됩니다.",
      },
      {
        type: "link", label: "공시 대조", href: "/dashboard/disclosures",
        tip: "대학알리미 공시값과 SettleOn 계산값을 비교하고, 다르면 사유를 입력합니다.",
      },
      {
        type: "group", id: "history", label: "인증이력", basePath: "/dashboard/history",
        tip: "연도별 인증 결과와 상태 변화를 모아 봅니다.",
      },
    ],
  },
  {
    label: "학생관리",
    group: { id: "students", open: false },
    items: [
      { type: "link", label: "학생 명단", href: "/dashboard/students" },
      { type: "group", id: "visa", label: "비자 관리", basePath: "/dashboard/visa" },
      { type: "group", id: "nationality", label: "국적별 현황", basePath: "/dashboard/nationality" },
    ],
  },
  {
    label: "보고서", // WO-33, 7-1
    group: { id: "reports", open: true },
    items: [
      {
        type: "link", label: "정성 실적 자료", href: "/dashboard/qualitative",
        tip: "보고서에 들어갈 정성 서술 6개와 첨부 파일을 입력합니다. 별첨2 증빙으로 자동 묶입니다.",
      },
      {
        type: "link", label: "보고서 생성", href: "/dashboard/report",
        tip: "정량 표와 정성 서술을 합쳐 한글 보고서(.hwpx)를 만들고, 별첨 제출 파일을 준비합니다.",
      },
    ],
  },
  {
    label: "데이터관리",
    group: { id: "data", open: false },
    items: [
      {
        type: "link", label: "엑셀 업로드", href: "/dashboard/upload",
        tip: "학생, 등록금, 언어성적 등 양식 파일을 올리는 곳입니다. 처음에는 여기서 시작합니다.",
      },
      {
        type: "link", label: "보완 입력", href: "/dashboard/supplement",
        tip: "엑셀에 비어 있던 값(납부방식, 복학일)을 화면에서 채웁니다. 비워 두어도 지표는 확정됩니다.",
      },
      {
        type: "link", label: "서식 검증", href: "/dashboard/form-check",
        tip: "재단 서식에 맞게 값이 채워졌는지 확인합니다.",
      },
    ],
  },
  {
    label: "설정",
    group: { id: "settings", open: false },
    items: [
      {
        type: "link", label: "대학 기준 설정", href: "/dashboard/settings",
        tip: "신청 트랙, 평가연도, 기준값을 정합니다. 바꾸면 판정 결과가 달라질 수 있습니다.",
      },
      { type: "link", label: "사용자 관리", href: "/dashboard/users" },
      { type: "group", id: "operations", label: "운영센터", basePath: "/dashboard/operations" },
    ],
  },
  {
    label: "향후 단계",
    badge: { text: "Phase 1-C", tone: "phase-c" },
    divider: true,
    items: [
      { type: "locked", label: "대학 API 연계", badge: "예정" },
    ],
  },
];

export const secondaryNav: Record<CertGroupId, SecondaryGroup> = {
  "illegal-stay": {
    id: "illegal-stay",
    title: "불법체류율 (참고용)",
    items: [
      { label: "지표 현황", href: "/dashboard/illegal-stay" },
      { label: "위험군 명단", href: "/dashboard/illegal-stay/risk" },
      { label: "알림 발송", href: "/dashboard/illegal-stay/alert" },
      { label: "신고 처리", href: "/dashboard/illegal-stay/report" },
    ],
  },
  dropout: {
    id: "dropout",
    title: "중도탈락률",
    items: [
      { label: "지표 현황", href: "/dashboard/dropout" },
      { label: "탈락 학생 명단", href: "/dashboard/dropout/list" },
      { label: "위험 예측 명단", href: "/dashboard/dropout/risk" },
      { label: "알림 발송", href: "/dashboard/dropout/alert" },
    ],
  },
  tuition: {
    id: "tuition",
    title: "등록금부담률",
    items: [
      { label: "지표 현황", href: "/dashboard/tuition" },
      { label: "명단 조회", href: "/dashboard/tuition/list" },
      { label: "알림 발송", href: "/dashboard/tuition/alert" },
    ],
  },
  "law-education": {
    id: "law-education",
    title: "한국법령이수율",
    items: [
      { label: "지표 현황", href: "/dashboard/law-education" },
      { label: "명단 조회", href: "/dashboard/law-education/list" },
      { label: "알림 발송", href: "/dashboard/law-education/alert" },
    ],
  },
  language: {
    id: "language",
    title: "공인언어능력",
    items: [
      { label: "지표 현황", href: "/dashboard/language" },
      { label: "명단 조회", href: "/dashboard/language/list" },
      { label: "알림 발송", href: "/dashboard/language/alert" },
    ],
  },
  history: {
    id: "history",
    title: "인증이력",
    items: [
      { label: "연도별 결과", href: "/dashboard/history" },
      { label: "제출자료", href: "/dashboard/history/docs" },
      { label: "보완요청", href: "/dashboard/history/request" },
      { label: "조치내역", href: "/dashboard/history/action" },
    ],
  },
  visa: {
    id: "visa",
    title: "비자 관리",
    items: [
      { label: "대시보드", href: "/dashboard/visa" },
      { label: "명단 조회", href: "/dashboard/visa/list" },
      { label: "만료 임박", href: "/dashboard/visa/expire" },
      { label: "비자 변경 예정", href: "/dashboard/visa/change" },
      { label: "체류연장 신청현황", href: "/dashboard/visa/extension" },
      { label: "출입국 예약현황", href: "/dashboard/visa/appointment" },
      { label: "알림 발송", href: "/dashboard/visa/alert" },
    ],
  },
  nationality: {
    id: "nationality",
    title: "국적별 현황",
    items: [
      { label: "분포 대시보드", href: "/dashboard/nationality" },
      { label: "명단 조회", href: "/dashboard/nationality/list" },
      { label: "국적별 알림", href: "/dashboard/nationality/alert" },
      { label: "심층 분석", href: "/dashboard/nationality/analysis" },
    ],
  },
  operations: {
    id: "operations",
    title: "운영센터",
    items: [
      { label: "증빙자료", href: "/dashboard/operations" },
      { label: "알림발송 이력", href: "/dashboard/operations/alertlog" },
      { label: "상담 이력", href: "/dashboard/operations/counsel" },
      { label: "민원 이력", href: "/dashboard/operations/complaint" },
      { label: "공지사항", href: "/dashboard/operations/notice", disabled: true },
      { label: "감사로그", href: "/dashboard/operations/audit" },
    ],
  },
};

/** Ordered basePaths, longest-first, so prefix matching is unambiguous. */
const groupBasePaths = Object.values(secondaryNav)
  .map((g) => ({ id: g.id, base: g.items[0].href }))
  .sort((a, b) => b.base.length - a.base.length);

/** Which secondary group (if any) the current pathname belongs to. */
export function activeGroupFromPath(pathname: string): CertGroupId | null {
  const hit = groupBasePaths.find(
    (g) => pathname === g.base || pathname.startsWith(g.base + "/"),
  );
  return hit ? hit.id : null;
}
