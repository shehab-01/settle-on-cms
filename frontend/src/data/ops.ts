import type { PillTone } from "@/components/common/pill";

type Status = { label: string; tone: PillTone };

export const OPS_KPIS = [
  { label: "미처리 민원 건", value: 3, tone: "text-red", sub: "민원 이력 바로가기 →", href: "/dashboard/operations/complaint" },
  { label: "미완료 상담 건", value: 5, tone: "text-amber-ink", sub: "상담 이력 바로가기 →", href: "/dashboard/operations/counsel" },
  { label: "증빙 누락 건", value: 2, tone: "text-amber-ink", sub: "아래 목록에서 확인 →", href: "/dashboard/operations" },
  { label: "미확인 알림 건", value: 4, tone: "text-blue", sub: "알림발송 이력 바로가기 →", href: "/dashboard/operations/alertlog" },
];

export const OPS_EVIDENCE: { name: string; indicator: string; ver: string; status: Status; owner: string }[] = [
  { name: "한국법령교육 운영계획서", indicator: "한국법령이수율", ver: "v2", status: { label: "제출완료", tone: "green" }, owner: "박담당" },
  { name: "만족도조사 결과보고서", indicator: "정성지표", ver: "v1", status: { label: "미제출", tone: "red" }, owner: "김담당" },
  { name: "장학금 지급 근거", indicator: "등록금부담률", ver: "v3", status: { label: "제출완료", tone: "green" }, owner: "박담당" },
  { name: "생활지원 프로그램 운영결과", indicator: "정성지표", ver: "v1", status: { label: "미제출", tone: "red" }, owner: "미배정" },
];

export const OPS_ALERTLOG: { datetime: string; indicator: string; target: string; count: string; status: Status }[] = [
  { datetime: "2026.06.25 09:00", indicator: "불법체류율", target: "체류만료 60일 이내", count: "21명", status: { label: "완료", tone: "green" } },
  { datetime: "2026.06.18 11:00", indicator: "중도탈락률", target: "고위험군", count: "7명", status: { label: "완료", tone: "green" } },
  { datetime: "2026.06.10 09:00", indicator: "공인언어능력", target: "미응시", count: "193명", status: { label: "완료", tone: "green" } },
  { datetime: "2026.06.05 10:00", indicator: "국적별", target: "중국", count: "356명", status: { label: "완료", tone: "green" } },
];

export const OPS_COUNSEL = [
  { date: "2026.06.20", id: "20231087", name: "Tran M.", type: "학적 상담", staff: "국제처 김담당" },
  { date: "2026.06.15", id: "20241102", name: "Zhang W.", type: "비자 상담", staff: "국제처 이담당" },
];

export const OPS_COMPLAINT: { date: string; id: string; type: string; status: Status }[] = [
  { date: "2026.06.12", id: "20221045", type: "장학금 관련 문의", status: { label: "처리완료", tone: "green" } },
];

export const OPS_NOTICE: { date: string; title: string; target: string; status: Status }[] = [
  { date: "2026.06.01", title: "2026년 한국법령 이해교육 일정 안내", target: "전체 재학생", status: { label: "게시중", tone: "green" } },
];

export const OPS_AUDIT = [
  { datetime: "2026.06.20 14:32", actor: "국제처 김담당", action: "TOPIK 성적 일괄 업로드", target: "312건" },
  { datetime: "2026.06.20 09:10", actor: "SUPER_ADMIN", action: "불법체류 확정 처리", target: "학번 20221045" },
];
