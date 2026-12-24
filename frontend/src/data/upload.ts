/** The upload wizard's form dropdown, in the order of UPLOAD_SLUGS (lib/api/upload.ts). The template list
 * comes from GET /uploads/forms. */
export const UPLOAD_TYPES = [
  "(1) 학생 기본정보 등록",
  "(2) 공인언어능력 등록",
  "(3) 체류만료일·비자 등록",
  "(4) 출석률 등록",
  "(5) 불법체류 확인 등록",
  "(6) 등록금·장학금 내역 등록",
  "(9) 한국법령교육 운영현황 등록",
  "(7) 한국법령교육 이수 등록",
  "(8) 중도탈락 소명자 등록",
];

/** Form (10): the 대학알리미 files go through /ieqas/disclosures, not the form wizard (WO-R9). */
export const DISCLOSURE_TYPE = "(10) 대학알리미 공시값 (4-바-1·4-바-2)";
/** /dashboard/upload?type=disclosure opens the page with form (10) chosen */
export const DISCLOSURE_PARAM = "disclosure";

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
