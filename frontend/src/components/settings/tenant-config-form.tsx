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
import { SectionCard } from "@/components/common/section-card";
import { FormField } from "@/components/common/form-field";

const SCHOOL = ["4년제", "전문대", "대학원대학"];
const CERT = ["인증유지대학", "미인증대학"];
const REGION = ["수도권", "비수도권"];

export function TenantConfigForm() {
  const [school, setSchool] = React.useState(SCHOOL[0]);
  const [cert, setCert] = React.useState(CERT[0]);
  const [region, setRegion] = React.useState(REGION[1]); // 비수도권 selected in HTML
  const [count, setCount] = React.useState("847");

  return (
    <SectionCard>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <FormField label="학교유형">
          <Select value={school} onValueChange={setSchool}>
            <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
            <SelectContent>
              {SCHOOL.map((s) => <SelectItem key={s} value={s} className="text-xs">{s}</SelectItem>)}
            </SelectContent>
          </Select>
        </FormField>
        <FormField label="인증상태">
          <Select value={cert} onValueChange={setCert}>
            <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
            <SelectContent>
              {CERT.map((c) => <SelectItem key={c} value={c} className="text-xs">{c}</SelectItem>)}
            </SelectContent>
          </Select>
        </FormField>
        <FormField label="대학 소재지">
          <Select value={region} onValueChange={setRegion}>
            <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
            <SelectContent>
              {REGION.map((r) => <SelectItem key={r} value={r} className="text-xs">{r}</SelectItem>)}
            </SelectContent>
          </Select>
        </FormField>
        <FormField label="재적 외국인학생 수">
          <Input
            type="number"
            value={count}
            onChange={(e) => setCount(e.target.value)}
            className="text-xs"
          />
        </FormField>
      </div>

      <button className="mt-4 rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white transition hover:opacity-90">
        저장
      </button>
    </SectionCard>
  );
}
