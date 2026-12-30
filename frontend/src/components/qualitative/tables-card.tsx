"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import type { QualDetail } from "@/lib/api/qualitative";
import {
  isBudget,
  MAX_ROWS,
  NO_ITEM,
  NO_PROGRAM,
  numberText,
  OWN_ITEMS,
  percent,
  subtotal,
  withCommas,
  type BudgetForm,
  type ProgramForm,
  type QualForm,
  type VideoRule,
} from "@/lib/qual-tables";
import { formVars } from "@/lib/form-style";
import { cn } from "@/lib/utils";

// the colours of the 재단's own workbook (lib/form-style); what the school fills in is light yellow, as on the other form screens
const HEAD = "bg-(--form-head)";
const MINT = "bg-(--form-second)";
const line = "border border-slate-300 px-2 py-1.5";
const heading = "mb-1.5 mt-4 text-[13px] font-bold text-slate-800";
const small = "text-[11.5px] font-medium leading-[1.7] text-slate-500";
const field =
  "w-full rounded border border-slate-200 bg-amber-lt px-2 py-1.5 text-[13px] font-semibold text-slate-800 disabled:bg-slate-50 disabled:text-slate-500";
const add =
  "rounded-md border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-bold text-slate-600 hover:text-blue disabled:opacity-50";

const SAME = "※ 해당 지표값은 보고서에 입력한 값과 동일하게 작성되어야 함";

/** 별첨1 표 입력 (WO-33, 2-1): the A-1, B-2 or B-3 sheet of the 신규인증, in the shape of the form. */
export function TablesCard({
  detail,
  year,
  form,
  rule,
  disabled,
  onChange,
}: {
  detail: QualDetail;
  year: number;
  form: QualForm;
  rule: VideoRule | null;
  disabled: boolean;
  onChange: (form: QualForm, rule: VideoRule | null) => void;
}) {
  return (
    <div style={formVars("qualitative")} className="contents">
      <SectionCard title={`별첨1 표 입력 · ${detail.sub} ${detail.name}`}>
        <p className={small}>
          여기에 넣은 값은 보고서를 만들 때 별첨1 엑셀의 {detail.sub} 시트에 그대로 들어가고, 보고서 본문에도 서식의 표로 들어갑니다. 같은 값을
          다시 입력하지 않습니다. {SAME}
        </p>
        {isBudget(form) ? (
          <Budget form={form} year={year} disabled={disabled} onChange={(f) => onChange(f, rule)} />
        ) : (
          <>
            <p className={small}>
              기준일: 최근 1년간(&apos;{yy(year - 1)}.9.~&apos;{yy(year)}.8.) 기준 (직전년도 2학기 및 평가연도 1학기)
            </p>
            {rule && <Rule rule={rule} disabled={disabled} onChange={(r) => onChange(form, r)} />}
            <Programs detail={detail} form={form} year={year} disabled={disabled} onChange={(f) => onChange(f, rule)} />
          </>
        )}
      </SectionCard>
    </div>
  );
}

const yy = (year: number) => String(year % 100).padStart(2, "0");

function NumberField({
  value,
  label,
  decimals = 0,
  disabled,
  onChange,
}: {
  value: string;
  label: string;
  decimals?: number;
  disabled: boolean;
  onChange: (value: string) => void;
}) {
  const [typing, setTyping] = React.useState(false); // commas only when it is left, so the cursor does not jump
  return (
    <input
      type="text"
      inputMode={decimals ? "decimal" : "numeric"}
      aria-label={label}
      value={typing ? value : withCommas(value)}
      disabled={disabled}
      onFocus={() => setTyping(true)}
      onBlur={() => setTyping(false)}
      onChange={(e) => onChange(numberText(e.target.value, decimals))}
      className={cn(field, "text-right tabular-nums")}
    />
  );
}

function TextField({ value, label, disabled, onChange }: { value: string; label: string; disabled: boolean; onChange: (v: string) => void }) {
  return (
    <input
      type="text"
      aria-label={label}
      value={value}
      maxLength={200}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value)}
      className={field}
    />
  );
}

function RemoveRow({ label, disabled, onClick }: { label: string; disabled: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className="shrink-0 rounded px-1.5 text-[15px] font-bold leading-none text-slate-400 hover:text-red disabled:opacity-40"
    >
      ×
    </button>
  );
}

const Head = ({ children, className }: { children?: React.ReactNode; className?: string }) => (
  <th scope="col" className={cn(line, HEAD, "text-center text-[12px] font-bold text-slate-700", className)}>
    {children}
  </th>
);
/** 자동계산 */
const Result = ({ children, className }: { children: React.ReactNode; className?: string }) => (
  <td className={cn(line, "bg-slate-50 text-center text-[13px] font-bold tabular-nums text-slate-800", className)}>{children ?? "–"}</td>
);
const Table = ({ children, className }: { children: React.ReactNode; className?: string }) => (
  <div className="overflow-x-auto">
    <table className={cn("w-full min-w-[620px] border-collapse", className)}>{children}</table>
  </div>
);

function Notes({ lines }: { lines: string[] }) {
  return (
    <details className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5">
      <summary className="cursor-pointer text-[12.5px] font-bold text-slate-700">작성방법 및 유의사항 (서식 원문)</summary>
      <div className="mt-2 text-[12px] font-medium leading-[1.8] text-slate-600">
        {lines.map((text) => (
          <div key={text}>{text}</div>
        ))}
      </div>
    </details>
  );
}

/** 선택 1 or 2 of the form. */
function Basis({
  value,
  options,
  disabled,
  onChange,
}: {
  value: string;
  options: string[];
  disabled: boolean;
  onChange: (value: string) => void;
}) {
  const name = React.useId();
  return (
    <fieldset disabled={disabled} className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12.5px] font-semibold text-slate-700">
      <legend className="sr-only">기준일</legend>
      <b>기준일 : 택 1</b>
      {options.map((label, i) => (
        <label key={label} className="flex items-center gap-1.5">
          <input type="radio" name={name} checked={value === String(i + 1)} onChange={() => onChange(String(i + 1))} />
          {label}
        </label>
      ))}
      {!value && <span className="font-bold text-red">※ 선택 필수 ※</span>}
    </fieldset>
  );
}

function Budget({ form, year, disabled, onChange }: { form: BudgetForm; year: number; disabled: boolean; onChange: (f: BudgetForm) => void }) {
  const set = (changes: Partial<BudgetForm>) => onChange({ ...form, ...changes });
  const setItem = (i: number, changes: Partial<BudgetForm["items"][number]>) =>
    set({ items: form.items.map((r, n) => (n === i ? { ...r, ...changes } : r)) });
  const period = `'${yy(year - 1)}.9.~'${yy(year)}.8.`;
  return (
    <>
      <div className={heading}>□ 조직구성의 적절성 : 학위과정 투입 국제전담인력 비율 (단위 %)</div>
      <Basis
        value={form.basis}
        options={[`선택1 평가년도('${yy(year)}) 1학기(4.1.)`, `선택2 직전년도('${yy(year - 1)}) 2학기(10.1.)`]}
        disabled={disabled}
        onChange={(basis) => set({ basis })}
      />
      <Table>
        <thead>
          <tr>
            <Head className="w-1/3">1) 학위과정 투입 국제전담인력 (FTE)</Head>
            <Head className="w-1/3">2) 전체 외국인 유학생 수</Head>
            <Head>3) 국제전담인력비율 (자동계산)</Head>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className={line}>
              <NumberField label="학위과정 투입 국제전담인력" decimals={2} value={form.staff} disabled={disabled} onChange={(staff) => set({ staff })} />
            </td>
            <td className={line}>
              <NumberField label="전체 외국인 유학생 수" value={form.students} disabled={disabled} onChange={(students) => set({ students })} />
            </td>
            <Result>{percent(form.staff, form.students)}</Result>
          </tr>
        </tbody>
      </Table>
      <p className={small}>산식 ①/②×100%</p>
      <Notes
        lines={[
          "1) 겸직, 학생조교, 근로학생 불인정, 어학연수과정 담당인원 제외",
          "2) FTE (Full time equivalent): 풀타임근무자(근무기준) 1인=1, 파트타임 근무자 경우 2.5일/주 =0.5로 산정",
        ]}
      />

      <div className={heading}>□ 예산투입의 적절성 — 1. 국제처 예산 비율 (단위 %)</div>
      <Table>
        <thead>
          <tr>
            <Head className="w-1/3">1) 국제처 예산</Head>
            <Head className="w-1/3">2) 전체 대학예산</Head>
            <Head>3) 국제처 예산비율 (자동계산)</Head>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className={line}>
              <NumberField label="국제처 예산" value={form.office} disabled={disabled} onChange={(office) => set({ office })} />
            </td>
            <td className={line}>
              <NumberField label="전체 대학예산" value={form.total} disabled={disabled} onChange={(total) => set({ total })} />
            </td>
            <Result>{percent(form.office, form.total)}</Result>
          </tr>
        </tbody>
      </Table>
      <p className={small}>산식 ①/②×100%</p>

      <div className={heading}>2. 국제처 예산투입 현황 (단위 %)</div>
      <Table>
        <thead>
          <tr>
            <Head className="w-1/4">비목</Head>
            <Head className="w-1/4">1) 국제처 총예산액</Head>
            <Head className="w-1/4">2) 집행액</Head>
            <Head>3) 집행률 (자동계산)</Head>
          </tr>
        </thead>
        <tbody>
          {form.items.map((item, i) => {
            const own = i < OWN_ITEMS;
            const name = item.name || `추가 비목 ${i - OWN_ITEMS + 1}`;
            return (
              <tr key={i}>
                {own ? (
                  <th scope="row" className={cn(line, HEAD, "text-[12.5px] font-bold text-slate-700")}>
                    {item.name}
                  </th>
                ) : (
                  <td className={line}>
                    <div className="flex items-center">
                      <TextField label={`추가 비목 ${i - OWN_ITEMS + 1} 이름`} value={item.name} disabled={disabled} onChange={(v) => setItem(i, { name: v })} />
                      <RemoveRow label={`${name} 행 삭제`} disabled={disabled} onClick={() => set({ items: form.items.filter((_, n) => n !== i) })} />
                    </div>
                  </td>
                )}
                <td className={line}>
                  <NumberField label={`${name} 국제처 총예산액`} value={item.planned} disabled={disabled} onChange={(planned) => setItem(i, { planned })} />
                </td>
                <td className={line}>
                  <NumberField label={`${name} 집행액`} value={item.spent} disabled={disabled} onChange={(spent) => setItem(i, { spent })} />
                </td>
                <Result>{percent(item.spent, item.planned)}</Result>
              </tr>
            );
          })}
        </tbody>
      </Table>
      <div className="mt-2">
        <button
          type="button"
          className={add}
          disabled={disabled || form.items.length >= MAX_ROWS}
          onClick={() => set({ items: [...form.items, NO_ITEM] })}
        >
          비목 추가
        </button>
      </div>
      <p className={small}>산식 ③ = ②/①×100% · 국제처 총예산액은 최근 1년간({period}) 계획했던 예산</p>
      <Notes
        lines={[
          "1) 국제처(관련조직) 국제화사업 예산(홍보비 포함, 장학금 제외)",
          `2) 최근 1년간('${yy(year - 1)}.9.~'${yy(year)}.8) 국제화예산으로 수행한 홍보비 등의 총 예산 및 집행액, 집행률 작성하되, 인건비, 홍보비 및 프로그램비 외에 다른 비목 추가 가능`,
          "3) 결산서 및 예산서 금액을 기초로 각 비목별 산출내역을 바탕으로 작성하되, 상기 비목별로 구분되지 않을 경우 실제 해당 인건비, 홍보비, 프로그램비 금액을 작성",
          `4) 최근 1년간(${period}) 전년도 및 차년도에 걸쳐 전년도 결산회계와 차년도 예산회계로 작성하기 어려울 경우, 해당 표를 편집하여 ${year - 1}년 결산과 ${year}년 예산으로 구분하여 작성 가능`,
        ]}
      />
    </>
  );
}

function Rule({ rule, disabled, onChange }: { rule: VideoRule; disabled: boolean; onChange: (r: VideoRule) => void }) {
  return (
    <>
      <div className={heading}>■ 국내 체류 외국인 학생 대상 단순 동영상 강의 수업 비율 제한 규정</div>
      <Table>
        <thead>
          <tr>
            <Head className="w-[22%]">제정여부</Head>
            <Head>규정내용</Head>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className={cn(line, "align-top")}>
              <select
                aria-label="제정여부"
                value={rule.exists === null ? "" : rule.exists ? "Y" : "N"}
                disabled={disabled}
                onChange={(e) => onChange({ ...rule, exists: e.target.value === "" ? null : e.target.value === "Y" })}
                className={field}
              >
                <option value="">선택하세요</option>
                <option value="Y">제정</option>
                <option value="N">미제정</option>
              </select>
            </td>
            <td className={line}>
              <textarea
                aria-label="규정내용"
                rows={3}
                maxLength={2000}
                value={rule.exists === false ? "" : rule.text}
                disabled={disabled || rule.exists !== true}
                onChange={(e) => onChange({ ...rule, text: e.target.value })}
                className={cn(field, "block font-medium leading-[1.6]")}
              />
            </td>
          </tr>
        </tbody>
      </Table>
      <p className={small}>
        종합 판정의 30% 규정과 같은 값입니다. 한 곳에서 고치면 다른 곳도 바뀝니다. 엑셀에는 제정은 Y, 미제정은 N으로 들어갑니다.
      </p>
    </>
  );
}

function Programs({
  detail,
  form,
  year,
  disabled,
  onChange,
}: {
  detail: QualDetail;
  form: ProgramForm;
  year: number;
  disabled: boolean;
  onChange: (f: ProgramForm) => void;
}) {
  const title = detail.sections.flatMap((s) => s.tables).find((t) => t.endsWith("운영 현황")) ?? "";
  const program = title.replace(/ 운영 현황$/, "");
  const labels = [`${year - 1}년도 2학기`, `${year}년도 1학기`];
  const days = [`${year - 1}.10.1.`, `${year}.4.1.`];
  type Term = ProgramForm["terms"][number];
  const setTerm = (t: number, changes: Partial<Term>) =>
    onChange({ ...form, terms: form.terms.map((term, n) => (n === t ? { ...term, ...changes } : term)) });
  const setRow = (t: number, i: number, changes: Partial<Term["programs"][number]>) =>
    setTerm(t, { programs: form.terms[t].programs.map((p, n) => (n === i ? { ...p, ...changes } : p)) });
  const cell = cn(line, "text-center text-[12.5px] font-bold text-slate-700");

  return (
    <>
      <div className={heading}>■ {title}</div>
      <Basis
        value={form.basis}
        options={days.map((day, i) => `선택${i + 1} ${day} 기준`)}
        disabled={disabled}
        onChange={(basis) => onChange({ ...form, basis })}
      />
      <Table className="max-w-[620px]">
        <thead>
          <tr>
            <Head>기준</Head>
            {days.map((day, i) => (
              <Head key={day} className="w-[38%]">
                선택 {i + 1}. {day} 기준 재학생수
              </Head>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row" className={cn(line, HEAD, "text-[12.5px] font-bold text-slate-700")}>
              유학생수
            </th>
            {days.map((day, i) => (
              <td key={day} className={line}>
                <NumberField
                  label={`${day} 기준 재학생수`}
                  value={form.enrolled[i]}
                  disabled={disabled}
                  onChange={(v) => onChange({ ...form, enrolled: form.enrolled.map((e, n) => (n === i ? v : e)) })}
                />
              </td>
            ))}
          </tr>
        </tbody>
      </Table>

      <Table className="mt-3 min-w-[760px]">
        <thead>
          <tr>
            {["1) 연도/학기", `2) ${program}`, "3) 유학생수(명)", "4) 참여학생수(명)", "5) 재학생 대비 참여 학생 비율(%)"].map((text, i) => (
              <Head key={text} className={cn(MINT, i === 1 ? "w-[34%]" : "")}>
                {text}
              </Head>
            ))}
          </tr>
        </thead>
        {form.terms.map((term, t) => {
          const total = subtotal(term);
          return (
            <tbody key={labels[t]}>
              {term.programs.map((p, i) => (
                <tr key={i}>
                  {i === 0 && (
                    <th scope="rowgroup" rowSpan={term.programs.length + 1} className={cn(cell, "whitespace-nowrap")}>
                      {labels[t]}
                    </th>
                  )}
                  <td className={line}>
                    <div className="flex items-center">
                      <TextField label={`${labels[t]} 프로그램 ${i + 1}`} value={p.name} disabled={disabled} onChange={(name) => setRow(t, i, { name })} />
                      <RemoveRow
                        label={`${labels[t]} 프로그램 ${i + 1} 행 삭제`}
                        disabled={disabled || term.programs.length === 1}
                        onClick={() => setTerm(t, { programs: term.programs.filter((_, n) => n !== i) })}
                      />
                    </div>
                  </td>
                  {i === 0 && (
                    <td rowSpan={term.programs.length + 1} className={line}>
                      <NumberField label={`${labels[t]} 유학생수`} value={term.students} disabled={disabled} onChange={(students) => setTerm(t, { students })} />
                    </td>
                  )}
                  <td className={line}>
                    <NumberField label={`${labels[t]} 프로그램 ${i + 1} 참여학생수`} value={p.count} disabled={disabled} onChange={(count) => setRow(t, i, { count })} />
                  </td>
                  <td className={cn(line, "bg-slate-50")} />
                </tr>
              ))}
              <tr>
                <td className={cn(cell, MINT)}>소 계 ( {total.programs || "–"} )개</td>
                <Result className={MINT}>{total.takingPart ? withCommas(total.takingPart) : null}</Result>
                <Result className={MINT}>{percent(total.takingPart, term.students)}</Result>
              </tr>
            </tbody>
          );
        })}
      </Table>
      <div className="mt-2 flex flex-wrap gap-2">
        {form.terms.map((term, t) => (
          <button
            key={labels[t]}
            type="button"
            className={add}
            disabled={disabled || term.programs.length >= MAX_ROWS}
            onClick={() => setTerm(t, { programs: [...term.programs, NO_PROGRAM] })}
          >
            {labels[t]} 행 추가
          </button>
        ))}
      </div>
      <p className={small}>
        산식 ②/①×100% · ①은 3) 유학생수 칸의 값입니다. 비율은 소계 줄에만 나옵니다. 보고서와 엑셀에는 서식대로 소수점 첫째자리까지 표시됩니다.
      </p>
      <Notes lines={detail.code === "2-2" ? SUPPORT_NOTES : LIFE_NOTES} />
    </>
  );
}

const COUNTING =
  "2) 참여 학생 수는 출결증빙이 가능한 인원을 기준으로 작성하고, 수료 기준이 있는 프로그램의 경우 수료자를 기준으로 기재하되 프로그램 간 중복 계수가 가능함";
const ROWS = "3) 필요 시 행 추가 및 삭제 가능";
const SUPPORT_NOTES = [
  "1) 외국인 유학생 학위과정 재학생을 대상으로 하는 모든 교과, 비교과 프로그램(학습지원, 한국어교육지원, 멘토, study assistance) 중 외부 기관이 아닌 대학본부 주관으로 제공하면서 학생이 비용을 부담하지 않는 프로그램을 기재함",
  COUNTING,
  ROWS,
];
const LIFE_NOTES = [
  "1) 외국인 유학생 학위과정 재학생을 대상으로 하는 생활 및 진로지원 프로그램(기숙사 운영, 문화탐방, 내국 교류프로그램, 코로나 방역관리 등) 중 외부 기관이 아닌 대학본부 주관으로 제공하면서 학생이 비용을 부담하지 않는 프로그램을 기재함, 진로지도, 진로설계, 취업교육, 취업준비프로그램, 취업연계, 인턴쉽 프로그램들 중 외부기관이 아닌 대학 본부 주관으로 제공하면서 학생이 비용을 부담하지 않는 프로그램을 기재함)",
  COUNTING,
  ROWS,
];
