"use client";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { SectionCard } from "@/components/common/section-card";
import { FormField } from "@/components/common/form-field";
import { UPLOAD_TYPES } from "@/data/upload";

export function UploadPanel() {
  return (
    <SectionCard title="파일 업로드">
      <FormField label="업로드 유형" className="mb-3">
        <Select defaultValue={UPLOAD_TYPES[0]}>
          <SelectTrigger className="w-full text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {UPLOAD_TYPES.map((t) => (
              <SelectItem key={t} value={t} className="text-xs">{t}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </FormField>

      <div className="cursor-pointer rounded-xl border-[1.5px] border-dashed border-slate-300 bg-slate-50 px-4 py-[30px] text-center text-xs font-semibold text-slate-400 transition hover:border-blue hover:bg-blue-lt hover:text-blue">
        엑셀 파일을 드래그하거나 클릭하여 업로드
        <div className="mt-1.5 text-[10.5px] font-medium text-slate-400">
          지원 형식 .xlsx, .xls, .csv (최대 10,000행)
        </div>
      </div>

      <div className="mt-3 rounded-md border border-blue-md bg-blue-lt px-[13px] py-[10px] text-[11.5px] font-medium leading-[1.6] text-blue">
        업로드 전 반드시 템플릿 양식을 사용하세요. 학번 기준으로 자동 매칭됩니다.
      </div>

      <div className="mt-[14px] flex justify-end gap-2">
        <button className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 transition hover:bg-slate-200">
          파일 검증
        </button>
        <button className="rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white transition hover:opacity-90">
          업로드 확정
        </button>
      </div>
    </SectionCard>
  );
}
