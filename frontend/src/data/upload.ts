export type UploadTemplate = { title: string; desc: string; highlight?: boolean };

export const UPLOAD_TEMPLATES: UploadTemplate[] = [
  { title: "(1) 학생 기본정보 일괄 등록 양식", desc: "학번·성명·영문명·국적·국적코드(ISO)·학과·학년·학적상태·입학일·비자유형·담당교수·담당자·연락처·이메일" },
  { title: "(2) 공인언어능력 일괄 등록 양식", desc: "학번·구분(신입/재학)·인정유형(TOPIK/KIIP/세종/TOEFL)·인정등급·취득일" },
  { title: "(3) 체류만료일·비자 일괄 등록 양식", desc: "학번·이름·비자유형·체류만료일" },
  { title: "(4) 출석률 일괄 등록 양식", desc: "학번·이름·출석률(%)" },
  { title: "(5) 불법체류 확인 일괄 등록 양식", desc: "학번·이름·확인일·담당자" },
  { title: "(6) 등록금·장학금 내역 일괄 등록 양식", desc: "학번·이름·등록금납입액·장학금수혜액·학기 — 등록금부담률 산정용 · 신규", highlight: true },
  { title: "(7) 한국법령교육 이수 일괄 등록 양식", desc: "학번·이름·교육일·교육시간·이수여부 — 한국법령이수율 산정용 · 신규", highlight: true },
  { title: "(8) 중도탈락 현황 일괄 등록 양식", desc: "학번·이름·탈락일·탈락사유 — 중도탈락률 산정용 · 신규", highlight: true },
  { title: "(9) 한국법령교육 운영현황 일괄 등록 양식", desc: "차수·교육일자·교육시간·교육주제·필수주제포함여부·강사기관 — 이수율 산정 전 필수 · 신규", highlight: true },
];

export const UPLOAD_TYPES = [
  "(1) 학생 기본정보 등록",
  "(2) 공인언어능력 등록",
  "(3) 체류만료일·비자 등록",
  "(4) 출석률 등록",
  "(5) 불법체류 확인 등록",
  "(6) 등록금·장학금 내역 등록",
  "(7) 한국법령교육 이수 등록",
  "(8) 중도탈락 현황 등록",
  "(9) 한국법령교육 운영현황 등록",
];

export type UploadHistory = {
  datetime: string;
  type: string;
  uploader: string;
  total: string;
  success: string;
  error: string;
};

export const UPLOAD_HISTORY: UploadHistory[] = [
  { datetime: "2026.06.20 14:32", type: "TOPIK 성적", uploader: "국제처 김담당", total: "312명", success: "308명", error: "4명" },
  { datetime: "2026.06.15 10:15", type: "체류만료일·비자", uploader: "국제처 이담당", total: "485명", success: "480명", error: "5명" },
  { datetime: "2026.06.12 16:40", type: "등록금·장학금 내역", uploader: "국제처 박담당", total: "847명", success: "847명", error: "0명" },
  { datetime: "2026.06.10 09:22", type: "한국법령교육 이수", uploader: "국제처 박담당", total: "610명", success: "610명", error: "0명" },
  { datetime: "2026.06.08 13:05", type: "중도탈락 현황", uploader: "국제처 김담당", total: "44명", success: "44명", error: "0명" },
];
