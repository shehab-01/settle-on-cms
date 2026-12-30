"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  DEGREE_LABELS,
  STATUS_LABELS,
  type StudentBasic,
} from "@/lib/api/students";

const TEXT_FIELDS: [keyof StudentBasic, string][] = [
  ["name_en", "성명(영문)"],
  ["nationality", "국적"],
  ["nationality_code", "국적코드(ISO)"],
  ["department", "학과"],
  ["major", "전공"],
  ["admission_ym", "입학 (YYYY-MM)"],
  ["visa_type", "비자유형"],
  ["advisor_professor", "지도교수"],
  ["staff_manager", "담당자"],
  ["email", "이메일"],
  ["phone", "연락처"],
];

const DEGREES = Object.keys(DEGREE_LABELS);
const STATUSES = Object.keys(STATUS_LABELS);

type Props = {
  mode: "create" | "edit";
  initial?: Partial<StudentBasic>;
  onSubmit: (data: Record<string, unknown>) => Promise<unknown>;
  onDone: () => void;
};

export function StudentBasicForm({ mode, initial, onSubmit, onDone }: Props) {
  const [f, setF] = React.useState(() => ({
    id: initial?.id ?? "",
    name: initial?.name ?? "",
    name_en: initial?.name_en ?? "",
    nationality: initial?.nationality ?? "",
    nationality_code: initial?.nationality_code ?? "",
    department: initial?.department ?? "",
    major: initial?.major ?? "",
    grade_year: initial?.grade_year != null ? String(initial.grade_year) : "",
    degree_program: initial?.degree_program ?? "",
    academic_status: initial?.academic_status ?? "ENROLLED",
    status_changed_on: initial?.status_changed_on ?? "",
    admission_ym: initial?.admission_ym ?? "",
    visa_type: initial?.visa_type ?? "",
    advisor_professor: initial?.advisor_professor ?? "",
    staff_manager: initial?.staff_manager ?? "",
    email: initial?.email ?? "",
    phone: initial?.phone ?? "",
    note: initial?.note ?? "",
  }));
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const set = (k: string, v: string) => setF((s) => ({ ...s, [k]: v }));
  const s = (v: string) => (v.trim() ? v.trim() : null);

  function payload(): Record<string, unknown> {
    const base = {
      name: f.name.trim(),
      name_en: s(f.name_en),
      nationality: s(f.nationality),
      nationality_code: s(f.nationality_code),
      department: s(f.department),
      major: s(f.major),
      grade_year: f.grade_year.trim() ? Number(f.grade_year) : null,
      degree_program: f.degree_program || null,
      academic_status: f.academic_status || "ENROLLED",
      status_changed_on: f.status_changed_on || null,
      admission_ym: s(f.admission_ym),
      visa_type: s(f.visa_type),
      advisor_professor: s(f.advisor_professor),
      staff_manager: s(f.staff_manager),
      email: s(f.email),
      phone: s(f.phone),
      note: s(f.note),
    };
    return mode === "create" ? { id: f.id.trim(), ...base } : base;
  }

  const statusChanged = f.academic_status !== (initial?.academic_status ?? "ENROLLED")
    || f.status_changed_on !== (initial?.status_changed_on ?? "");

  async function submit() {
    if (mode === "create" && !f.id.trim()) return setError("학번은 필수입니다.");
    if (!f.name.trim()) return setError("성명은 필수입니다.");
    if (f.academic_status !== "ENROLLED" && !f.status_changed_on && (mode === "create" || statusChanged))
      return setError("재학이 아닌 학생은 학적변동일이 필요합니다.");
    setSaving(true);
    setError(null);
    try {
      await onSubmit(payload());
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>{mode === "create" ? "학생 추가" : "학생 정보 수정"}</DialogTitle>
      </DialogHeader>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Field label="학번">
          <Input
            value={f.id}
            onChange={(e) => set("id", e.target.value)}
            disabled={mode === "edit"}
            placeholder="20260001"
          />
        </Field>
        <Field label="성명">
          <Input value={f.name} onChange={(e) => set("name", e.target.value)} />
        </Field>
        {TEXT_FIELDS.map(([k, label]) => (
          <Field key={k} label={label}>
            <Input value={String(f[k] ?? "")} onChange={(e) => set(k, e.target.value)} />
          </Field>
        ))}
        <Field label="학년">
          <Input
            type="number"
            value={f.grade_year}
            onChange={(e) => set("grade_year", e.target.value)}
          />
        </Field>
        <Field label="학위과정">
          <Select value={f.degree_program} onValueChange={(v) => set("degree_program", v)}>
            <SelectTrigger className="h-8 text-sm"><SelectValue placeholder="선택" /></SelectTrigger>
            <SelectContent>
              {DEGREES.map((d) => (
                <SelectItem key={d} value={d} className="text-xs">{DEGREE_LABELS[d]}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="학적상태">
          <Select value={f.academic_status} onValueChange={(v) => set("academic_status", v)}>
            <SelectTrigger className="h-8 text-sm"><SelectValue /></SelectTrigger>
            <SelectContent>
              {STATUSES.map((st) => (
                <SelectItem key={st} value={st} className="text-xs">{STATUS_LABELS[st]}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label={f.academic_status === "ENROLLED" ? "학적변동일 (복학한 학생만)" : "학적변동일 (필수)"}>
          <Input
            type="date"
            value={f.status_changed_on}
            onChange={(e) => set("status_changed_on", e.target.value)}
          />
        </Field>
        <div className="col-span-2 sm:col-span-3">
          <Field label="비고">
            <Input value={f.note} onChange={(e) => set("note", e.target.value)} />
          </Field>
        </div>
      </div>

      {error && <p className="text-xs font-medium text-red">{error}</p>}

      <DialogFooter>
        <Button onClick={submit} disabled={saving}>
          {saving ? "저장 중…" : "저장"}
        </Button>
      </DialogFooter>
    </>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1.5">
      <Label className="text-[11px] font-semibold text-slate-500">{label}</Label>
      {children}
    </div>
  );
}
