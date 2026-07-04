import type { PillTone } from "@/components/common/pill";

export type HistYear = {
  year: string;
  title: string;
  sub: string;
  badge: { label: string; tone: PillTone };
  dim?: boolean;
};

export const HIST_YEARS: HistYear[] = [
  {
    year: "2025",
    title: "신규 인증 — 인증대학 선정",
    sub: "학위과정 인증제 10개 지표 중 9개 충족 · 인증 유효기간 2025.03 ~ 2028.02",
    badge: { label: "인증 완료", tone: "green" },
  },
  {
    year: "2026",
    title: "1차 모니터링 — 진행 중",
    sub: "정량지표 5종 중 4종 충족 · 불법체류율 근접관리 대상",
    badge: { label: "진행 중", tone: "amber" },
  },
  {
    year: "2027",
    title: "2차 모니터링 — 예정",
    sub: "현황 데이터 제출 마감 2027.11.30 예정",
    badge: { label: "예정", tone: "slate" },
    dim: true,
  },
];

export type HistDoc = {
  name: string;
  indicator: string;
  owner: string;
  date: string;
  status: "작성 완료" | "미작성";
};

export const HIST_DOCS: HistDoc[] = [
  { name: "불법체류율 산정 근거자료", indicator: "불법체류율", owner: "국제처 김담당", date: "2026.06.20", status: "작성 완료" },
  { name: "중도탈락 현황 보고서", indicator: "중도탈락률", owner: "국제처 이담당", date: "2026.06.18", status: "작성 완료" },
  { name: "등록금부담률 산출 엑셀", indicator: "등록금부담률", owner: "국제처 박담당", date: "2026.06.15", status: "작성 완료" },
  { name: "한국법령교육 운영계획서", indicator: "한국법령이수율", owner: "국제처 박담당", date: "2026.05.30", status: "작성 완료" },
  { name: "공인언어능력 산출 엑셀", indicator: "공인언어능력", owner: "국제처 이담당", date: "2026.06.22", status: "작성 완료" },
  { name: "만족도조사 결과보고서", indicator: "정성지표", owner: "국제처 김담당", date: "-", status: "미작성" },
  { name: "생활지원 프로그램 운영결과", indicator: "정성지표", owner: "미배정", date: "-", status: "미작성" },
  { name: "장학금 지급 근거자료", indicator: "등록금부담률", owner: "국제처 박담당", date: "2026.06.10", status: "작성 완료" },
];

export type HistRequest = {
  date: string;
  content: string;
  indicator: string;
  deadline: string;
  status: { label: string; tone: PillTone };
};

export const HIST_REQUESTS: HistRequest[] = [
  {
    date: "2026.06.05",
    content: "불법체류율 산정 근거자료 세부내역 보완 요청",
    indicator: "불법체류율",
    deadline: "2026.07.05",
    status: { label: "처리 중", tone: "amber" },
  },
  {
    date: "2026.05.20",
    content: "공인언어능력 신입생 명단 증빙 추가 제출",
    indicator: "공인언어능력",
    deadline: "2026.06.10",
    status: { label: "처리 완료", tone: "green" },
  },
];

export type HistAction = { title: string; meta: string; color: string };

export const HIST_ACTIONS: HistAction[] = [
  { title: "공인언어능력 보완자료 제출 완료", meta: "2026.06.10 · 국제처 이담당", color: "var(--green)" },
  { title: "불법체류율 근접관리 알림 발송", meta: "2026.06.25 · 시스템 자동발송", color: "var(--amber)" },
  { title: "2026년 1차 모니터링 데이터 제출 시작", meta: "2026.04.01 · 국제처 김담당", color: "var(--blue)" },
];
