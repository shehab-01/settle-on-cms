"use client";

import { HelpPopup } from "@/components/common/help-popup";
import texts from "@/data/upload-help.json";
import type { OfficialForm } from "@/lib/api/upload";

type Help = { summary: string; rows: [string, string][] };

/** Form (3) keeps the old visa upload and its static template in /public/templates. */
export const VISA_FORM = {
  code: "3",
  title: "체류만료일·비자",
  description: "학번·이름·비자유형·체류만료일 (학생관리용)",
  after: ["1"],
};
export const DISCLOSURE_FORM = {
  code: "10",
  title: "대학알리미 공시값",
  description: "대학알리미에 낸 4-바-1·4-바-2 파일을 그대로 올립니다. 올리면 명단 값과 자동 대조합니다",
  after: [] as string[],
};

export type FormInfo = Pick<OfficialForm, "code" | "title" | "description" | "after"> &
  Partial<Pick<OfficialForm, "slug" | "columns">>;

/** The columns that must be filled, and when (WO-H11): "학번·성명 · 학적상태가 재학이 아니면 …". */
export function requiredText(form: FormInfo): string {
  const required = (form.columns ?? []).filter((c) => c.required).map((c) => c.header);
  const notes = (form.columns ?? []).map((c) => c.note).filter(Boolean);
  return [required.join("·"), ...notes].filter(Boolean).join(" · ");
}

/** ? of a form (WO-H7). The texts are in data/upload-help.json; a form without one shows what its definition says. */
export function FormHelp({ form, forms }: { form: FormInfo; forms: FormInfo[] }) {
  const own = (texts as unknown as Record<string, Help>)[form.code];
  const name = (code: string) => `(${code}) ${forms.find((f) => f.code === code)?.title ?? ""}`.trim();
  const required = requiredText(form);
  const help: Help = own ?? {
    summary: form.description,
    rows: [
      ...(required ? [["필수 항목", required] as [string, string]] : []),
      ["먼저 올려야 하는 양식", form.after.length ? form.after.map(name).join(", ") : "없음"],
    ],
  };
  return <HelpPopup title={`(${form.code}) ${form.title}`} summary={help.summary} rows={help.rows} />;
}

/** "먼저 (9)" (WO-H13) */
export function FirstBadges({ form }: { form: FormInfo }) {
  return form.after.map((code) => (
    <span key={code} className="whitespace-nowrap rounded bg-orange-lt px-1.5 py-[1px] text-[10px] font-bold text-orange">
      먼저 ({code})
    </span>
  ));
}
