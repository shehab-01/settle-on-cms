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

export type PrimaryItem =
  | { type: "link"; label: string; href: string }
  | { type: "cert"; label: string; href: string; badge: string }
  | { type: "group"; id: CertGroupId; label: string; basePath: string }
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
      { type: "link", label: "트랙별 종합 판정", href: "/dashboard/indicators" },
      { type: "group", id: "tuition", label: "등록금부담률", basePath: "/dashboard/tuition" },
      { type: "group", id: "language", label: "공인언어능력", basePath: "/dashboard/language" },
      { type: "group", id: "law-education", label: "한국법령이수율", basePath: "/dashboard/law-education" },
      { type: "group", id: "dropout", label: "중도탈락률", basePath: "/dashboard/dropout" },
      { type: "group", id: "illegal-stay", label: "불법체류율 (참고용)", basePath: "/dashboard/illegal-stay" },
      { type: "link", label: "소명 입력", href: "/dashboard/claims" },
      { type: "link", label: "공시 대조", href: "/dashboard/disclosures" },
      { type: "group", id: "history", label: "인증이력", basePath: "/dashboard/history" },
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
      { type: "link", label: "정성 실적 자료", href: "/dashboard/qualitative" },
      { type: "link", label: "보고서 생성", href: "/dashboard/report" },
    ],
  },
  {
    label: "데이터관리",
    group: { id: "data", open: false },
    items: [
      { type: "link", label: "엑셀 업로드", href: "/dashboard/upload" },
      { type: "link", label: "보완 입력", href: "/dashboard/supplement" },
      { type: "link", label: "서식 검증", href: "/dashboard/form-check" },
    ],
  },
  {
    label: "설정",
    group: { id: "settings", open: false },
    items: [
      { type: "link", label: "대학 기준 설정", href: "/dashboard/settings" },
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
