"use client";

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

export type PreviewData = {
  title: string;
  content: string;
  target: string;
  channels: string[];
  count: string;
  emergency: boolean;
};

export function MessagePreviewModal({
  open,
  onOpenChange,
  data,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  data: PreviewData | null;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="w-[380px] max-w-[92vw] gap-0 p-0">
        <DialogHeader className="border-b border-slate-100 px-[18px] py-[14px]">
          <DialogTitle className="flex items-center gap-[7px] text-[12.5px] font-bold text-slate-500">
            <span
              className="size-[7px] rounded-full"
              style={{ background: data?.emergency ? "var(--red)" : "var(--green)" }}
            />
            {data?.emergency ? "긴급 발송 미리보기" : "발송 미리보기"}
          </DialogTitle>
        </DialogHeader>

        {data && (
          <div className="p-[18px]">
            <div className="mb-[14px] flex gap-1.5">
              {data.channels.map((c) => (
                <span
                  key={c}
                  className={cn(
                    "rounded-full px-[10px] py-[3px] text-[10.5px] font-bold",
                    data.emergency ? "bg-red-lt text-red" : "bg-blue-lt text-blue",
                  )}
                >
                  {c}
                </span>
              ))}
            </div>

            <div className="rounded-[14px] rounded-tl-[4px] border border-slate-200 bg-slate-50 px-4 py-[14px]">
              <div className="mb-2 text-[13px] font-extrabold leading-[1.5] tracking-tight text-slate-900">
                {data.title || "제목 없음"}
              </div>
              <div className="whitespace-pre-line text-xs font-medium leading-[1.75] text-slate-600">
                {data.content || "내용 없음"}
              </div>
            </div>

            <div className="mt-[14px] flex items-center justify-between text-[11px] font-semibold text-slate-400">
              <span>발송 대상 · {data.target}</span>
              <span>{data.count}</span>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
