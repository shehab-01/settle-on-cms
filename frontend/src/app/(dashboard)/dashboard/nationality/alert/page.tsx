"use client";

import { PageHeader } from "@/components/common/page-header";
import { AlertSendForm } from "@/components/common/alert-send-form";
import { SendHistory } from "@/components/common/send-history";
import { useAlertTargets } from "@/lib/api/targets";

const NATION_TARGETS = 6;

/** The language a notice is translated into for a nationality (영어 when the country uses it). */
const LANGUAGE: Record<string, string> = {
  중국: "중국어",
  대만: "중국어",
  홍콩: "중국어",
  베트남: "베트남어",
  우즈베키스탄: "우즈베크어",
  몽골: "몽골어",
  네팔: "네팔어",
  인도네시아: "인도네시아어",
  일본: "일본어",
  카자흐스탄: "카자흐어",
  키르기스스탄: "키르기스어",
  러시아: "러시아어",
  미얀마: "미얀마어",
  태국: "태국어",
  캄보디아: "크메르어",
  방글라데시: "벵골어",
  말레이시아: "말레이어",
  프랑스: "프랑스어",
  독일: "독일어",
  스페인: "스페인어",
  미국: "영어",
  영국: "영어",
  캐나다: "영어",
  호주: "영어",
  필리핀: "영어",
  인도: "영어",
  파키스탄: "영어",
};

const KO_ONLY = { label: "한국어만", value: "ko" };
const KO_EN = { label: "한국어 + 영어 (자동 번역)", value: "ko_en" };

function languageOptions(nation: string | undefined) {
  const lang = nation ? LANGUAGE[nation] : undefined;
  if (lang === "영어") return [KO_EN, KO_ONLY];
  if (!lang) return [KO_ONLY, KO_EN];
  return [{ label: `한국어 + ${lang} (자동 번역)`, value: "ko_native" }, KO_ONLY, KO_EN];
}

export default function Page() {
  const nations = useAlertTargets()?.nations.slice(0, NATION_TARGETS);
  const targets = nations
    ? nations.map((n) => `${n.nation} (${n.count}명)`)
    : ["(…)"];
  return (
    <>
      <PageHeader
        title="국적별 맞춤 알림 발송"
        subtitle="재적 학생 수가 많은 국적 순 · 발송 언어는 고른 국적에 맞춰 바뀝니다"
        breadcrumb={["국적별 현황", "국적별 알림"]}
      />

      <AlertSendForm
        cardTitle="국적별 다국어 알림"
        targets={targets.length ? targets : ["재적 학생 없음"]}
        secondaryLabel="발송 언어"
        secondaryOptionsFor={(i) => languageOptions(nations?.[i]?.nation)}
        emergencyValue={null}
        defaultSubject=""
        defaultContent=""
        sendLabel="발송하기"
      />

      <SendHistory />
    </>
  );
}
