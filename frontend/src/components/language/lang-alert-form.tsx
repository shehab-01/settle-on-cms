"use client";

import * as React from "react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Notice } from "@/components/common/notice";
import { SectionCard } from "@/components/common/section-card";
import { FormField } from "@/components/common/form-field";
import {
  MessagePreviewModal,
  type PreviewData,
} from "@/components/common/message-preview-modal";
import { fillUniversity } from "@/lib/university-text";
import { useAuthStore } from "@/stores/auth-store";

const SCHEDULE = ["즉시 발송", "예약 발송"];
const TIMES = ["즉시 발송", "09:00", "14:00"];
const LANGS = ["한국어", "영어", "한국어+영어"];

/** ``targets``: labels with live counts (they may arrive after the first render, so the choice is by position). */
export function LangAlertForm({ targets }: { targets: string[] }) {
  const [targetIndex, setTargetIndex] = React.useState(0);
  const target = targets[targetIndex] ?? targets[0] ?? "";
  const [schedule, setSchedule] = React.useState(SCHEDULE[0]);
  const [time, setTime] = React.useState(TIMES[0]);
  const [lang, setLang] = React.useState(LANGS[0]);
  const [subject, setSubject] = React.useState(() =>
    fillUniversity(
      "[{대학명} 국제처] TOPIK 취득 안내 — 인증 기준 충족을 위해 참여해주세요",
      useAuthStore.getState().tenantName,
    ),
  );
  const [content, setContent] = React.useState(() =>
    fillUniversity(
      `안녕하세요. {대학명} 국제처에서 TOPIK 성적이 인증 기준에 미달되고 있음을 안내드립니다.
다음 시행일: 2026.07.19 (접수 마감: 2026.06.30)
www.topik.go.kr / 문의: 국제처`,
      useAuthStore.getState().tenantName,
    ),
  );
  const [previewOpen, setPreviewOpen] = React.useState(false);
  const [preview, setPreview] = React.useState<PreviewData | null>(null);

  // Templates say {대학명}; fill in the university once the session is known.
  const tenantName = useAuthStore((s) => s.tenantName);
  React.useEffect(() => {
    if (!tenantName) return;
    setSubject((s) => fillUniversity(s, tenantName));
    setContent((c) => fillUniversity(c, tenantName));
  }, [tenantName]);

  const count = target.match(/(\d+명)/)?.[1] ?? "";

  function openPreview() {
    setPreview({
      title: subject,
      content,
      target,
      channels: [lang],
      count: count ? `${count} 발송 예정` : "",
      emergency: false,
    });
    setPreviewOpen(true);
  }

  return (
    <>
      <Notice tone="warn" className="mb-3">
        <b>미리보기만 가능.</b> 알림 발송은 아직 연결되지 않았습니다. 대상 인원은 업로드한 데이터로 센 실제 인원입니다.
      </Notice>
      <SectionCard title="TOPIK 취득 촉구 알림" className="mb-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <FormField label="발송 대상">
            <Select value={String(targetIndex)} onValueChange={(v) => setTargetIndex(Number(v))}>
              <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
              <SelectContent>
                {targets.map((t, i) => (
                  <SelectItem key={i} value={String(i)} className="text-xs">{t}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
          <FormField label="발송 예약">
            <Select value={schedule} onValueChange={setSchedule}>
              <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
              <SelectContent>
                {SCHEDULE.map((s) => (
                  <SelectItem key={s} value={s} className="text-xs">{s}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
          <FormField label="발송 시각">
            <Select value={time} onValueChange={setTime}>
              <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
              <SelectContent>
                {TIMES.map((t) => (
                  <SelectItem key={t} value={t} className="text-xs">{t}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
          <FormField label="안내 언어">
            <Select value={lang} onValueChange={setLang}>
              <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
              <SelectContent>
                {LANGS.map((l) => (
                  <SelectItem key={l} value={l} className="text-xs">{l}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
        </div>

        <FormField label="제목" className="mt-3">
          <Input value={subject} onChange={(e) => setSubject(e.target.value)} className="text-xs" />
        </FormField>

        <FormField label="내용" className="mt-3">
          <Textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            className="min-h-[84px] text-xs leading-[1.6]"
          />
        </FormField>

        <div className="mt-[14px] flex justify-end gap-2">
          <button className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 transition hover:bg-slate-200">
            저장
          </button>
          <button
            onClick={openPreview}
            className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 transition hover:bg-slate-200"
          >
            미리보기
          </button>
          <button
            disabled
            title="알림 발송은 아직 연결되지 않았습니다"
            className="cursor-not-allowed rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white opacity-50"
          >
            즉시 발송{count ? ` (${count})` : ""}
          </button>
        </div>
      </SectionCard>

      <MessagePreviewModal open={previewOpen} onOpenChange={setPreviewOpen} data={preview} />
    </>
  );
}
