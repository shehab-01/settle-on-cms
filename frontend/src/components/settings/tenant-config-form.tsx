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
import {
  getTenantConfig,
  updateTenantConfig,
  SCHOOL_LABELS,
  CERT_LABELS,
  REGION_LABELS,
  SCHOOL_ENUM,
  CERT_ENUM,
  REGION_ENUM,
  type SchoolType,
  type CertStatus,
  type Region,
} from "@/lib/api/tenant";

const SCHOOL = Object.values(SCHOOL_LABELS);
const CERT = Object.values(CERT_LABELS);
const REGION = Object.values(REGION_LABELS);

export function TenantConfigForm() {
  const [school, setSchool] = React.useState(SCHOOL_LABELS["4YEAR"]);
  const [cert, setCert] = React.useState(CERT_LABELS.CERTIFIED);
  const [region, setRegion] = React.useState(REGION_LABELS.NON_METRO);
  const [count, setCount] = React.useState("0");
  const [newCount, setNewCount] = React.useState("");
  const [evalYear, setEvalYear] = React.useState("");
  const [tuition, setTuition] = React.useState("");
  const [studentCount, setStudentCount] = React.useState<number | null>(null);

  const [loading, setLoading] = React.useState(true);
  const [saving, setSaving] = React.useState(false);
  const [message, setMessage] = React.useState<
    { tone: "ok" | "err"; text: string } | null
  >(null);

  React.useEffect(() => {
    let alive = true;
    getTenantConfig()
      .then((c) => {
        if (!alive) return;
        setSchool(SCHOOL_LABELS[c.school_type]);
        setCert(CERT_LABELS[c.certification_status]);
        setRegion(REGION_LABELS[c.region]);
        setCount(String(c.enrollment_count));
        setNewCount(c.new_student_count != null ? String(c.new_student_count) : "");
        setEvalYear(c.eval_year != null ? String(c.eval_year) : "");
        setStudentCount(c.student_count);
        setTuition(
          c.domestic_avg_net_tuition != null
            ? String(c.domestic_avg_net_tuition)
            : "",
        );
      })
      .catch((e) =>
        alive &&
        setMessage({
          tone: "err",
          text: e instanceof Error ? e.message : "설정을 불러오지 못했습니다.",
        }),
      )
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, []);

  async function onSave() {
    setSaving(true);
    setMessage(null);
    try {
      const res = await updateTenantConfig({
        school_type: SCHOOL_ENUM[school] as SchoolType,
        certification_status: CERT_ENUM[cert] as CertStatus,
        region: REGION_ENUM[region] as Region,
        enrollment_count: Number(count) || 0,
        domestic_avg_net_tuition: tuition === "" ? null : Number(tuition),
        ...(newCount !== "" ? { new_student_count: Number(newCount) } : {}),
        ...(evalYear !== "" ? { eval_year: Number(evalYear) } : {}),
      });
      const failed = res.recalculated.filter((r) => !r.ok).length;
      setMessage({
        tone: "ok",
        text:
          failed === 0
            ? "저장되었습니다. 모든 지표를 재계산했습니다."
            : `저장되었습니다. ${res.recalculated.length - failed}개 지표 재계산 완료 (${failed}개는 데이터 없음).`,
      });
    } catch (e) {
      setMessage({
        tone: "err",
        text: e instanceof Error ? e.message : "저장 중 오류가 발생했습니다.",
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <SectionCard>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <FormField label="학교유형">
          <Select value={school} onValueChange={setSchool} disabled={loading}>
            <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
            <SelectContent>
              {SCHOOL.map((s) => <SelectItem key={s} value={s} className="text-xs">{s}</SelectItem>)}
            </SelectContent>
          </Select>
        </FormField>
        <FormField label="인증상태">
          <Select value={cert} onValueChange={setCert} disabled={loading}>
            <SelectTrigger className="w-full text-xs"><SelectValue /></SelectTrigger>
            <SelectContent>
              {CERT.map((c) => <SelectItem key={c} value={c} className="text-xs">{c}</SelectItem>)}
            </SelectContent>
          </Select>
        </FormField>
        <FormField label="대학 소재지">
          <Select value={region} onValueChange={setRegion} disabled={loading}>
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
            disabled={loading}
          />
          {studentCount != null && (
            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10.5px] text-slate-400">
              업로드된 학생 {studentCount}명
              {String(studentCount) !== count && (
                <button
                  type="button"
                  onClick={() => setCount(String(studentCount))}
                  className="font-semibold text-blue hover:underline"
                >
                  명단 기준으로 채우기
                </button>
              )}
            </div>
          )}
        </FormField>
        <FormField label="신입 유학생 수">
          <Input
            type="number"
            value={newCount}
            onChange={(e) => setNewCount(e.target.value)}
            className="text-xs"
            placeholder="직전 2학기+당해 1학기 신·편입"
            disabled={loading}
          />
          <div className="mt-1 text-[10.5px] text-slate-400">
            공인언어능력(신입) 분모 — 비워두면 업로드된 신입 명단 수를 사용
          </div>
        </FormField>
        <FormField label="평가연도">
          <Input
            type="number"
            value={evalYear}
            onChange={(e) => setEvalYear(e.target.value)}
            className="text-xs"
            placeholder="예: 2026"
            disabled={loading}
          />
        </FormField>
        <FormField label="국내학생 1인 평균 순등록금 (원)">
          <Input
            type="number"
            value={tuition}
            onChange={(e) => setTuition(e.target.value)}
            className="text-xs"
            placeholder="등록금부담률 계산 기준"
            disabled={loading}
          />
        </FormField>
      </div>

      {message && (
        <div
          className={
            "mt-3 rounded-md border px-[13px] py-[10px] text-[11.5px] font-semibold " +
            (message.tone === "ok"
              ? "border-green-200 bg-green-50 text-green-700"
              : "border-red-200 bg-red-50 text-red-600")
          }
        >
          {message.text}
        </div>
      )}

      <button
        onClick={onSave}
        disabled={loading || saving}
        className="mt-4 rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {saving ? "저장 중…" : "저장"}
      </button>
    </SectionCard>
  );
}
