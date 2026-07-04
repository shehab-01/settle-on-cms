export type EvidenceDoc = {
  name: string;
  ver: string;
  status: "제출완료" | "미제출";
  owner: string;
};

/** Ported from the HTML EVIDENCE_DATA, keyed by indicator name. */
export const EVIDENCE_DATA: Record<string, EvidenceDoc[]> = {
  불법체류율: [
    { name: "불법체류율 산정 근거자료", ver: "v3", status: "제출완료", owner: "국제처 김담당" },
    { name: "법무부 불법체류 확인 공문", ver: "v1", status: "제출완료", owner: "국제처 김담당" },
  ],
  중도탈락률: [
    { name: "중도탈락 현황 보고서", ver: "v2", status: "제출완료", owner: "국제처 이담당" },
    { name: "중도탈락 사유 소명자료", ver: "v1", status: "미제출", owner: "국제처 이담당" },
  ],
  등록금부담률: [
    { name: "등록금부담률 산출 엑셀", ver: "v2", status: "제출완료", owner: "국제처 박담당" },
    { name: "장학금 지급 근거자료", ver: "v3", status: "제출완료", owner: "국제처 박담당" },
  ],
  한국법령이수율: [
    { name: "한국법령교육 운영계획서", ver: "v2", status: "제출완료", owner: "국제처 박담당" },
    { name: "법령교육 결과보고서", ver: "v1", status: "제출완료", owner: "국제처 박담당" },
    { name: "법령교육 출석부", ver: "v1", status: "미제출", owner: "국제처 박담당" },
  ],
  공인언어능력: [
    { name: "공인언어능력 산출 엑셀", ver: "v2", status: "제출완료", owner: "국제처 이담당" },
    { name: "TOPIK 성적 증빙자료", ver: "v1", status: "제출완료", owner: "국제처 이담당" },
  ],
};
