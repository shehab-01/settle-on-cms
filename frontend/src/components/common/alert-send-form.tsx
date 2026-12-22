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
import { cn } from "@/lib/utils";
import { fillUniversity } from "@/lib/university-text";
import { useAuthStore } from "@/stores/auth-store";

type Option = { label: string; value: string };

const DEFAULT_SECONDARY: Option[] = [
  { label: "긴급 (SMS 포함)", value: "urgent" },
  { label: "일반 (이메일만)", value: "normal" },
];

export type AlertSendFormProps = {
  cardTitle: string;
  targets: string[];
  /** second select — defaults to a 긴급도 (urgency) field */
  secondaryLabel?: string;
  secondaryOptions?: Option[];
  /** second select's options for the chosen target (by index), e.g. the language of a nationality */
  secondaryOptionsFor?: (targetIndex: number) => Option[];
  /**
   * which secondary value marks an "emergency" send (red button + SMS channel).
   * Pass null to disable emergency entirely (e.g. a 연락 유형 field).
   */
  emergencyValue?: string | null;
  /** may contain {대학명} — replaced with the signed-in university's name */
  defaultSubject: string;
  defaultContent: string;
  sendLabel?: string;
  sendVariant?: "emergency" | "primary";
};

export function AlertSendForm({
  cardTitle,
  targets,
  secondaryLabel = "긴급도",
  secondaryOptions = DEFAULT_SECONDARY,
  secondaryOptionsFor,
  emergencyValue = "urgent",
  defaultSubject,
  defaultContent,
  sendLabel = "발송",
  sendVariant = "primary",
}: AlertSendFormProps) {
  // by position: the labels carry live counts that arrive after the first render
  const [targetIndex, setTargetIndex] = React.useState(0);
  const target = targets[targetIndex] ?? targets[0] ?? "";
  const options = secondaryOptionsFor?.(targetIndex) ?? secondaryOptions;
  // null until the user picks: the first option then follows the target (and the counts arriving)
  const [chosen, setSecondary] = React.useState<string | null>(null);
  const secondary = options.some((o) => o.value === chosen) ? (chosen as string) : options[0].value;
  const [subject, setSubject] = React.useState(() =>
    fillUniversity(defaultSubject, useAuthStore.getState().tenantName),
  );
  const [content, setContent] = React.useState(() =>
    fillUniversity(defaultContent, useAuthStore.getState().tenantName),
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

  function openPreview() {
    const emergency = emergencyValue != null && secondary === emergencyValue;
    const channels = emergency
      ? ["SMS", "이메일"]
      : emergencyValue != null
        ? ["이메일"]
        : ["SMS", "이메일"];
    const countMatch = target.match(/(\d+명)/);
    setPreview({
      title: subject,
      content,
      target,
      channels,
      count: countMatch ? `${countMatch[1]} 발송 예정` : "",
      emergency,
    });
    setPreviewOpen(true);
  }

  return (
    <>
      <Notice tone="warn" className="mb-3">
        <b>미리보기만 가능.</b> 알림 발송은 아직 연결되지 않았습니다. 대상 인원은 업로드한 데이터로 센 실제 인원입니다.
      </Notice>
      <SectionCard title={cardTitle} className="mb-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FormField label="발송 대상">
            <Select value={String(targetIndex)} onValueChange={(v) => setTargetIndex(Number(v))}>
              <SelectTrigger className="w-full text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {targets.map((t, i) => (
                  <SelectItem key={i} value={String(i)} className="text-xs">
                    {t}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
          <FormField label={secondaryLabel}>
            <Select value={secondary} onValueChange={setSecondary}>
              <SelectTrigger className="w-full text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {options.map((o) => (
                  <SelectItem key={o.value} value={o.value} className="text-xs">
                    {o.label}
                  </SelectItem>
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
          <button
            onClick={openPreview}
            className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 transition hover:bg-slate-200"
          >
            미리보기
          </button>
          <button
            disabled
            title="알림 발송은 아직 연결되지 않았습니다"
            className={cn(
              "cursor-not-allowed rounded-lg px-[14px] py-[6px] text-[11.5px] font-bold text-white opacity-50",
              sendVariant === "emergency" ? "bg-red" : "bg-blue",
            )}
          >
            {sendLabel}
          </button>
        </div>
      </SectionCard>

      <MessagePreviewModal open={previewOpen} onOpenChange={setPreviewOpen} data={preview} />
    </>
  );
}
