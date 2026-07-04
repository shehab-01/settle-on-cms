"use client";

import * as React from "react";

import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

const STEPS = [
  {
    title: "1단계 — 데이터 업로드",
    desc: "엑셀 업로드 메뉴에서 학생 기본정보, TOPIK 성적, 체류만료일 등 8종 데이터를 일괄 등록합니다. 모든 지표 산정의 출발점입니다.",
  },
  {
    title: "2단계 — 기준 설정",
    desc: "대학 기준 설정 메뉴에서 학교유형·인증상태·소재지·재적인원을 입력하면 Rule Engine이 우리 대학에 맞는 임계값을 자동으로 매칭합니다.",
  },
  {
    title: "3단계 — 위험학생 확인",
    desc: "홈 화면의 오늘의 위험학생 카드와 각 지표의 위험군 명단에서 조치가 필요한 학생을 확인하고, 액션 버튼으로 바로 메시지를 발송하거나 상담을 등록하세요.",
  },
];

const SEEN_KEY = "settleon-onboarding-seen";

type OnboardingProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

export function OnboardingDialog({ open, onOpenChange }: OnboardingProps) {
  const [step, setStep] = React.useState(0);

  React.useEffect(() => {
    if (open) setStep(0);
  }, [open]);

  const isLast = step === STEPS.length - 1;
  const current = STEPS[step];

  function next() {
    if (isLast) onOpenChange(false);
    else setStep((s) => s + 1);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="w-[420px] max-w-[92vw] gap-0 overflow-hidden p-0">
        <DialogTitle className="sr-only">시작 가이드</DialogTitle>

        {/* progress track */}
        <div className="flex gap-1.5 px-6 pt-[18px]">
          {STEPS.map((_, i) => (
            <div
              key={i}
              className={cn("h-1 flex-1 rounded-[3px]", i <= step ? "bg-blue" : "bg-slate-100")}
            />
          ))}
        </div>

        <div className="px-[26px] pb-2.5 pt-[26px] text-center">
          <div className="mx-auto mb-4 flex size-12 items-center justify-center rounded-full bg-blue-lt text-[19px] font-extrabold text-blue">
            {step + 1}
          </div>
          <div className="text-base font-extrabold tracking-[-.2px] text-slate-900">
            {current.title}
          </div>
          <p className="mt-2 text-[12.5px] font-medium leading-[1.7] text-slate-500">
            {current.desc}
          </p>
        </div>

        <div className="flex items-center justify-between px-6 pb-6 pt-[18px]">
          <button
            onClick={() => onOpenChange(false)}
            className="text-xs font-bold text-slate-400 transition hover:text-slate-600"
          >
            건너뛰기
          </button>
          <button
            onClick={next}
            className="rounded-lg bg-blue px-4 py-2 text-[12.5px] font-bold text-white transition hover:opacity-90"
          >
            {isLast ? "시작하기" : "다음"}
          </button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** true only the first time (per browser). Records that onboarding was seen. */
export function shouldAutoShowOnboarding(): boolean {
  try {
    if (typeof window === "undefined") return false;
    if (window.localStorage.getItem(SEEN_KEY)) return false;
    window.localStorage.setItem(SEEN_KEY, "1");
    return true;
  } catch {
    return false;
  }
}
