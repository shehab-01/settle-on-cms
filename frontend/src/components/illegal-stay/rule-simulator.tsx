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
import { FormField } from "@/components/common/form-field";
import { SectionCard } from "@/components/common/section-card";
import { Pill } from "@/components/common/pill";
import {
  runSimulation,
  type CertStatus,
  type SchoolType,
  type SimInput,
} from "@/lib/rule-engine";

// Color system: red = 실태조사(RISK) 단계, orange = 인증위험(WARNING) 단계.
const RISK_META = {
  NORMAL: { label: "NORMAL", tone: "green" as const },
  CERTIFICATION_RISK: { label: "CERTIFICATION_RISK", tone: "orange" as const },
  INVESTIGATION_RISK: { label: "INVESTIGATION_RISK", tone: "red" as const },
};

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between border-b border-slate-100 py-[5px] text-xs font-medium text-slate-500 last:border-none">
      {label}
      <b className="font-bold text-slate-800">{children}</b>
    </div>
  );
}

export function RuleSimulator() {
  const [cert, setCert] = React.useState<CertStatus>("CERTIFIED");
  const [school, setSchool] = React.useState<SchoolType>("4YEAR");
  const [count, setCount] = React.useState("847");
  const [illegal, setIllegal] = React.useState("15");

  const [committed, setCommitted] = React.useState<SimInput>({
    cert: "CERTIFIED",
    school: "4YEAR",
    count: 847,
    illegal: 15,
  });

  const result = runSimulation(committed);

  function run() {
    setCommitted({
      cert,
      school,
      count: parseInt(count) || 0,
      illegal: parseInt(illegal) || 0,
    });
  }

  return (
    <SectionCard
      title="Rule Engine 시뮬레이터"
      action={<Pill tone="blue">v2.2</Pill>}
      className="mb-4"
    >
      <div className="mb-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <FormField label="인증상태">
          <Select value={cert} onValueChange={(v) => setCert(v as CertStatus)}>
            <SelectTrigger className="w-full text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="CERTIFIED" className="text-xs">인증유지대학</SelectItem>
              <SelectItem value="NOT_CERTIFIED" className="text-xs">미인증대학</SelectItem>
            </SelectContent>
          </Select>
        </FormField>
        <FormField label="학교유형">
          <Select value={school} onValueChange={(v) => setSchool(v as SchoolType)}>
            <SelectTrigger className="w-full text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="4YEAR" className="text-xs">4년제</SelectItem>
              <SelectItem value="COLLEGE" className="text-xs">전문대</SelectItem>
              <SelectItem value="GRAD_SCHOOL" className="text-xs">대학원대학</SelectItem>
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
        <FormField label="불법체류 확정 인원">
          <Input
            type="number"
            value={illegal}
            onChange={(e) => setIllegal(e.target.value)}
            className="text-xs"
          />
        </FormField>
      </div>

      <button
        onClick={run}
        className="rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white transition hover:opacity-90"
      >
        판정 실행
      </button>

      <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-[14px]">
        <div className="mb-[9px] text-[10.5px] font-bold uppercase tracking-[.05em] text-slate-500">
          판정 결과
        </div>
        {!result.matched ? (
          <div className="text-xs font-medium text-slate-500">
            매칭되는 기준을 찾을 수 없습니다.
          </div>
        ) : (
          <>
            <Row label="매칭 구간">{result.range}</Row>
            <Row label="판정 방식">{result.judge}</Row>
            <Row label="임계값">{result.threshold}</Row>
            <Row label="산출값">{result.value}</Row>
            <Row label="통과 여부">
              <span className={result.passed ? "text-green" : "text-red"}>
                {result.passed ? "통과" : "미통과"}
              </span>
            </Row>
            <Row label="위험상태">
              <Pill tone={RISK_META[result.risk].tone}>{RISK_META[result.risk].label}</Pill>
            </Row>
          </>
        )}
      </div>
    </SectionCard>
  );
}
