"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { getTenantConfig, updateTenantConfig, type SchoolType, type TenantConfig, type TenantConfigUpdate } from "@/lib/api/tenant";
import { HelpTip } from "@/components/ieqas/help-tip";
import { basisTexts } from "@/lib/eval-year";
import { cn } from "@/lib/utils";
import { useOtherYear, useYearStore } from "@/stores/year-store";

const TRACKS: { value: TenantConfig["track"]; label: string; rule: string }[] = [
  { value: "new", label: "신규 인증", rule: "기본요건 + 3개 영역 각 2/3" },
  { value: "monitoring", label: "모니터링 (인증 유지)", rule: "기본요건 + 핵심 4개 중 3개" },
  { value: "survey", label: "실태조사 (미인증)", rule: "핵심 5개 중 부실 3개 이상 시 비자심사 강화" },
];
const SCHOOL_TYPES: { value: SchoolType; label: string }[] = [
  { value: "4YEAR", label: "4년제 대학" },
  { value: "COLLEGE", label: "전문대학" },
  { value: "GRAD_SCHOOL", label: "대학원대학" },
];

const CAMPUSES: { value: TenantConfig["campus"]; label: string }[] = [
  { value: "main", label: "본교" },
  { value: "branch", label: "분교" },
];

type Form = {
  name: string;
  track: TenantConfig["track"];
  school_type: SchoolType;
  campus: TenantConfig["campus"];
  sido: string;
  eval_year: string;
  tuition_basis_option: TenantConfig["tuition_basis_option"];
  law_basis_option: TenantConfig["law_basis_option"];
  law_exclude_leavers: boolean;
  new_teps_basis: TenantConfig["new_teps_basis"];
  enrolled_foreign_count: string;
  new_foreign_override_degree: string;
  new_foreign_override_grad: string;
  total_foreign_count: string;
};

const str = (v: number | null | undefined) => (v === null || v === undefined ? "" : String(v));

function toForm(c: TenantConfig): Form {
  return {
    name: c.name,
    track: c.track,
    school_type: c.school_type,
    campus: c.campus,
    sido: c.sido ?? "",
    eval_year: str(c.eval_year),
    tuition_basis_option: c.tuition_basis_option,
    law_basis_option: c.law_basis_option,
    law_exclude_leavers: c.law_exclude_leavers,
    new_teps_basis: c.new_teps_basis,
    enrolled_foreign_count: str(c.enrolled_foreign_count),
    new_foreign_override_degree: str(c.new_foreign_override_degree),
    new_foreign_override_grad: str(c.new_foreign_override_grad),
    total_foreign_count: str(c.total_foreign_count),
  };
}

const COUNT_FIELDS = [
  "enrolled_foreign_count",
  "new_foreign_override_degree",
  "new_foreign_override_grad",
  "total_foreign_count",
] as const;

const field =
  "h-9 w-full rounded-md border border-slate-200 bg-white px-2.5 text-[12.5px] font-semibold text-slate-800 outline-none focus:border-blue disabled:bg-slate-50";

function Field({ label, hint, children }: { label: string; hint?: React.ReactNode; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11.5px] font-bold text-slate-500">{label}</span>
      {children}
      {hint && <span className="text-[10.5px] font-medium leading-[1.5] text-slate-400">{hint}</span>}
    </label>
  );
}

function Heading({ children }: { children: React.ReactNode }) {
  return <div className="mb-3 mt-5 text-[13px] font-bold text-slate-800 first:mt-0">{children}</div>;
}

/** 대학 기준 설정 (WO-01, wireframe screen 12): track, school, basis options and sizes. Saving recalculates. */
export function TenantConfigForm({ onSaved }: { onSaved?: (config: TenantConfig) => void }) {
  const past = useOtherYear();
  const [config, setConfig] = React.useState<TenantConfig | null>(null);
  const [form, setForm] = React.useState<Form | null>(null);
  const [saving, setSaving] = React.useState(false);
  const [message, setMessage] = React.useState<{ tone: "ok" | "err"; text: string } | null>(null);

  React.useEffect(() => {
    getTenantConfig()
      .then((c) => {
        setConfig(c);
        setForm(toForm(c));
      })
      .catch((e) => setMessage({ tone: "err", text: e instanceof Error ? e.message : "설정을 불러오지 못했습니다." }));
  }, []);

  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => (f ? { ...f, [key]: value } : f));

  async function save() {
    if (!form) return;
    const body: TenantConfigUpdate = {
      name: form.name.trim() || undefined,
      track: form.track,
      school_type: form.school_type,
      campus: form.campus,
      sido: form.sido || undefined,
      tuition_basis_option: form.tuition_basis_option,
      law_basis_option: form.law_basis_option,
      law_exclude_leavers: form.law_exclude_leavers,
      new_teps_basis: form.new_teps_basis,
    };
    if (form.eval_year) body.eval_year = Number(form.eval_year);
    for (const key of COUNT_FIELDS) {
      const raw = form[key].trim();
      const n = raw === "" ? null : Number(raw);
      if (n !== null && (!Number.isInteger(n) || n < 0)) {
        setMessage({ tone: "err", text: "인원은 0 이상의 정수로 입력하세요." });
        return;
      }
      body[key] = n;
    }
    if (form.school_type !== "4YEAR") body.new_foreign_override_grad = null; // no 일반 대학원 column (TC-13)
    setSaving(true);
    setMessage(null);
    try {
      const res = await updateTenantConfig(body);
      setConfig(res.config);
      setForm(toForm(res.config));
      onSaved?.(res.config);
      useYearStore.getState().load().catch(() => undefined); // the current year may have changed
      setMessage({
        tone: res.ieqas?.ok === false ? "err" : "ok",
        text:
          res.ieqas?.ok === false
            ? `저장했지만 다시 계산하지 못했습니다: ${res.ieqas.error ?? ""}`
            : `저장했습니다. 모든 지표를 다시 계산했습니다${res.ieqas?.label ? ` (${res.ieqas.label})` : ""}.`,
      });
    } catch (e) {
      setMessage({ tone: "err", text: e instanceof Error ? e.message : "저장 중 오류가 발생했습니다." });
    } finally {
      setSaving(false);
    }
  }

  if (!form || !config) {
    return (
      <SectionCard>
        <div className="py-6 text-center text-xs font-semibold text-slate-400">{message?.text ?? "불러오는 중…"}</div>
      </SectionCard>
    );
  }

  const capitalText =
    form.sido === (config.sido ?? "")
      ? config.is_capital
        ? "수도권 (서울·인천·경기)"
        : "비수도권"
      : "저장하면 판정합니다";
  const students = config.student_count;
  const disabled = saving;
  const shared = saving || past !== null; // the school's own fields change only from the current year
  const basis = basisTexts(config.eval_year ?? 2026);

  return (
    <SectionCard className="mb-4">
      <div className="mb-4 text-[11.5px] font-medium text-slate-500">
        변경 내용은 감사 로그에 기록됩니다. 저장 즉시 모든 지표가 다시 계산됩니다.
        {past !== null && ` 지금은 ${past}년 설정입니다. 학교명·학교유형·본교/분교·소재지는 모든 연도에 함께 쓰여 현재 연도에서만 바꿀 수 있습니다.`}
      </div>

      <Heading>1. 신청 트랙</Heading>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
        {TRACKS.map((t) => (
          <label
            key={t.value}
            className={cn(
              "flex cursor-pointer items-start gap-2 rounded-lg border px-3 py-2.5",
              form.track === t.value ? "border-blue bg-blue-lt" : "border-slate-200 hover:border-blue-md",
            )}
          >
            <input
              type="radio"
              name="track"
              className="mt-0.5"
              checked={form.track === t.value}
              onChange={() => set("track", t.value)}
              disabled={disabled}
            />
            <span>
              <span className="block text-[12.5px] font-bold text-slate-800">{t.label}</span>
              <span className="block text-[11px] font-medium text-slate-500">{t.rule}</span>
            </span>
          </label>
        ))}
      </div>

      <Heading>2. 학교 정보</Heading>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="학교명">
          <input className={field} value={form.name} onChange={(e) => set("name", e.target.value)} disabled={shared} />
        </Field>
        <Field label="학교유형" hint="전문대학 · 대학원대학 선택 가능">
          <select
            className={field}
            value={form.school_type}
            onChange={(e) => set("school_type", e.target.value as SchoolType)}
            disabled={shared}
          >
            {SCHOOL_TYPES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="본교/분교" hint="보고서 표지에 표시됩니다">
          <select
            className={field}
            value={form.campus}
            onChange={(e) => set("campus", e.target.value as Form["campus"])}
            disabled={shared}
          >
            {CAMPUSES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label="소재지 (시·도)"
          hint={`수도권 자동 판정: ${capitalText}`}
        >
          <select className={field} value={form.sido} onChange={(e) => set("sido", e.target.value)} disabled={shared}>
            {!form.sido && <option value="">선택하세요</option>}
            {config.sido_choices.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label={past === null ? "현재 평가연도" : "평가연도"}
          hint={past === null ? "모든 사용자의 기본 연도입니다. 다음 연도는 아래 평가연도 관리에서 시작하고, 지난 연도는 화면 위의 평가연도에서 여세요" : "다른 연도를 보는 중에는 바꿀 수 없습니다"}
        >
          <input
            className={field}
            type="number"
            value={form.eval_year}
            onChange={(e) => set("eval_year", e.target.value)}
            disabled={shared}
          />
        </Field>
        <Field label="등록금 기준일 옵션" hint="두 학기에 같은 옵션을 적용합니다 (혼용 불가)">
          <select
            className={field}
            value={form.tuition_basis_option}
            onChange={(e) => set("tuition_basis_option", e.target.value as Form["tuition_basis_option"])}
            disabled={disabled}
          >
            <option value="option1">선택1 · {basis.tuition.option1}</option>
            <option value="option2">선택2 · {basis.tuition.option2}</option>
          </select>
        </Field>
        <Field label="법령교육 기준일 옵션">
          <select
            className={field}
            value={form.law_basis_option}
            onChange={(e) => set("law_basis_option", e.target.value as Form["law_basis_option"])}
            disabled={disabled}
          >
            <option value="option1">선택1 · {basis.law.option1.day} 재학 · {basis.law.option1.period}</option>
            <option value="option2">선택2 · {basis.law.option2.day} 재학 · {basis.law.option2.period}</option>
          </select>
        </Field>
        <Field label="NEW TEPS 환산 기준" hint="영어트랙 신입 성적 판정 (U-01)">
          <select
            className={field}
            value={form.new_teps_basis}
            onChange={(e) => set("new_teps_basis", e.target.value as Form["new_teps_basis"])}
            disabled={disabled}
          >
            <option value="form_326">서식 기준 326점</option>
            <option value="table_202">환산표 기준 202점</option>
          </select>
        </Field>
        <div className="flex flex-wrap items-center gap-2 self-end pb-2 text-[11.5px] font-semibold text-slate-600">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={form.law_exclude_leavers}
              onChange={(e) => set("law_exclude_leavers", e.target.checked)}
              disabled={disabled}
            />
            법령교육: 기준시점 이후 자퇴·제적·휴학 학생 모수 제외
          </label>
          <HelpTip k="law.leavers">근거</HelpTip>
        </div>
      </div>

      <Heading>3. 규모 입력</Heading>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field
          label="재적 외국인학생 수 (4.1 기준)"
          hint={
            <>
              업로드된 학생 {students}명
              {form.enrolled_foreign_count !== "" && Number(form.enrolled_foreign_count) === students ? "과 일치" : ""}
              {form.enrolled_foreign_count !== String(students) && (
                <button
                  type="button"
                  onClick={() => set("enrolled_foreign_count", String(students))}
                  className="ml-1.5 font-semibold text-blue hover:underline disabled:text-slate-400 disabled:no-underline"
                >
                  명단 기준으로 채우기
                </button>
              )}
            </>
          }
        >
          <input
            className={field}
            inputMode="numeric"
            value={form.enrolled_foreign_count}
            onChange={(e) => set("enrolled_foreign_count", e.target.value)}
            placeholder="비우면 명단 인원"
            disabled={disabled}
          />
        </Field>
        <Field label="신입 유학생 수 · 학위과정" hint="직전 2학기 + 당해 1학기 신·편입. 비우면 명단 인원">
          <input
            className={field}
            inputMode="numeric"
            value={form.new_foreign_override_degree}
            onChange={(e) => set("new_foreign_override_degree", e.target.value)}
            placeholder="비우면 명단 인원"
            disabled={disabled}
          />
        </Field>
        <Field
          label="신입 유학생 수 · 학위과정(대학원)"
          hint={form.school_type === "4YEAR" ? "4년제 대학의 대학원과정" : "이 학교 유형에는 없는 칸입니다"}
        >
          <input
            className={field}
            inputMode="numeric"
            value={form.school_type === "4YEAR" ? form.new_foreign_override_grad : ""}
            onChange={(e) => set("new_foreign_override_grad", e.target.value)}
            placeholder={form.school_type === "4YEAR" ? "비우면 명단 인원" : "해당 없음"}
            disabled={disabled || form.school_type !== "4YEAR"}
          />
        </Field>
        <Field label="전체 유학생 수 (공시 4-바-2 총계)" hint="중도탈락 구간 판정 모수 · 임시 기준 (U-05)">
          <input
            className={field}
            inputMode="numeric"
            value={form.total_foreign_count}
            onChange={(e) => set("total_foreign_count", e.target.value)}
            disabled={disabled}
          />
        </Field>
      </div>

      {message && (
        <div
          className={cn(
            "mt-4 rounded-md border px-[13px] py-[10px] text-[11.5px] font-semibold",
            message.tone === "ok" ? "border-green-200 bg-green-50 text-green-700" : "border-red-200 bg-red-50 text-red-600",
          )}
        >
          {message.text}
        </div>
      )}

      <div className="mt-4 flex gap-2">
        <button
          type="button"
          onClick={save}
          disabled={saving}
          className="rounded-lg bg-blue px-4 py-[7px] text-[12px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {saving ? "저장 중…" : "저장"}
        </button>
        <button
          type="button"
          onClick={() => {
            setForm(toForm(config));
            setMessage(null);
          }}
          disabled={saving}
          className="rounded-lg border border-slate-200 px-4 py-[7px] text-[12px] font-bold text-slate-600 hover:border-blue-md disabled:opacity-50"
        >
          취소
        </button>
      </div>
    </SectionCard>
  );
}
