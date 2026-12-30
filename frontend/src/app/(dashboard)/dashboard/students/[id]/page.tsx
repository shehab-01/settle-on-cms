"use client";

import * as React from "react";
import { useParams } from "next/navigation";
import { ChevronLeft } from "lucide-react";

import { TenantLink as Link } from "@/components/common/tenant-link";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTrigger } from "@/components/ui/dialog";
import {
  RecordFormDialog,
  type RecordField,
} from "@/components/student/record-form-dialog";
import { StudentBasicForm } from "@/components/student/student-basic-form";
import { createCounsel } from "@/lib/api/operations";
import {
  getStudentDetail,
  updateStudent,
  putStudentRecord,
  deleteStudentRecord,
  DEGREE_LABELS,
  STATUS_LABELS,
  type StudentDetail,
  type StudentRecordDomain,
} from "@/lib/api/students";
import { useClosedYear } from "@/stores/year-store";

const scoreTone = (n: number) => (n >= 70 ? "red" : n >= 40 ? "amber" : "green");
const yn = (v: boolean | null | undefined, t: string, f: string) =>
  v === true ? t : v === false ? f : "-";

// display "YYYY.MM.DD" → date input "YYYY-MM-DD"
const di = (d?: string) => (d && d !== "-" ? d.replaceAll(".", "-") : "");
const tx = (s?: string | null) => (s && s !== "-" ? s : "");
const nb = (n?: number | null) => (n != null ? String(n) : "");

const COMPETENCY = [
  { value: "TOPIK", label: "TOPIK" },
  { value: "KIIP", label: "KIIP(사회통합)" },
  { value: "SEJONG", label: "세종학당" },
  { value: "TOEFL", label: "TOEFL" },
  { value: "LANG_PROG", label: "자체프로그램" },
];
const APPTYPE = [
  { value: "NEW", label: "신입" },
  { value: "ENROLLED", label: "재학" },
];
// 체류연장 상태 — "NONE" is a select sentinel; converted to null on submit.
const EXT_STATUS = [
  { value: "NONE", label: "미신청" },
  { value: "APPLIED", label: "신청완료" },
  { value: "REVIEWING", label: "심사중" },
  { value: "APPROVED", label: "승인완료" },
  { value: "REJECTED", label: "반려" },
];
const EXT_LABEL: Record<string, string> = Object.fromEntries(
  EXT_STATUS.map((o) => [o.value, o.label]),
);

type Cfg = {
  title: string;
  dataKey: keyof StudentDetail;
  fields: RecordField[];
  initial: (r: Record<string, unknown> | undefined) => Record<string, string>;
};

const CFG: Record<string, Cfg> = {
  visa: {
    title: "비자 입력", dataKey: "visa",
    fields: [
      { key: "visa_type", label: "비자유형", type: "text" },
      { key: "expiry_date", label: "체류만료일", type: "date", required: true },
      { key: "issue_date", label: "발급일", type: "date" },
      { key: "extension_status", label: "연장 상태", type: "select", options: EXT_STATUS },
      { key: "extension_apply_date", label: "연장신청일", type: "date" },
      { key: "appointment_at", label: "출입국 예약일", type: "date" },
      { key: "appointment_reason", label: "예약 사유", type: "text" },
      { key: "appointment_org", label: "방문 기관", type: "text" },
    ],
    initial: (r) => ({
      visa_type: tx(r?.visa_type as string), expiry_date: di(r?.expiry_date as string), issue_date: di(r?.issue_date as string),
      extension_status: (r?.extension_status as string) || "NONE",
      extension_apply_date: di(r?.extension_apply_date as string),
      appointment_at: di(r?.appointment_at as string),
      appointment_reason: tx(r?.appointment_reason as string), appointment_org: tx(r?.appointment_org as string),
    }),
  },
  "illegal-stay": {
    title: "불법체류 확인 입력", dataKey: "illegal_stay",
    fields: [
      { key: "confirmed", label: "확정여부", type: "bool", boolLabels: ["확정", "미확정"] },
      { key: "notified", label: "통보여부", type: "bool", boolLabels: ["통보", "미통보"] },
      { key: "confirmed_date", label: "확정일", type: "date", required: true },
      { key: "reason", label: "사유", type: "text" },
      { key: "source", label: "출처", type: "text" },
    ],
    initial: (r) => ({
      confirmed: String(r?.confirmed ?? true), notified: String(r?.notified ?? false),
      confirmed_date: di(r?.confirmed_date as string), reason: tx(r?.reason as string), source: tx(r?.source as string),
    }),
  },
  dropout: {
    title: "중도탈락 입력", dataKey: "dropout",
    fields: [
      { key: "dropout_date", label: "탈락일", type: "date", required: true },
      { key: "dropout_type", label: "유형", type: "text" },
      { key: "reason", label: "사유", type: "text" },
    ],
    initial: (r) => ({ dropout_date: di(r?.dropout_date as string), dropout_type: tx(r?.dropout_type as string), reason: tx(r?.reason as string) }),
  },
  tuition: {
    title: "등록금 입력", dataKey: "tuition",
    fields: [
      { key: "registered", label: "등록여부", type: "bool", boolLabels: ["등록", "미납"] },
      { key: "tuition_paid", label: "납부액", type: "number", required: true },
      { key: "scholarship", label: "장학금", type: "number" },
      { key: "semester", label: "학기", type: "text" },
    ],
    initial: (r) => ({ registered: String(r?.registered ?? true), tuition_paid: nb(r?.tuition_paid as number), scholarship: nb(r?.scholarship as number), semester: tx(r?.semester as string) }),
  },
  "law-education": {
    title: "한국법령교육 입력", dataKey: "law_education",
    fields: [
      { key: "completed", label: "이수여부", type: "bool", boolLabels: ["이수", "미이수"] },
      { key: "session_no", label: "차수", type: "text" },
      { key: "education_date", label: "이수일", type: "date" },
      { key: "education_hours", label: "교육시간", type: "number" },
    ],
    initial: (r) => ({ completed: String(r?.completed ?? true), session_no: tx(r?.session_no as string), education_date: di(r?.education_date as string), education_hours: nb(r?.education_hours as number) }),
  },
  topik: {
    title: "공인언어능력 입력", dataKey: "topik",
    fields: [
      { key: "applicant_type", label: "구분", type: "select", required: true, options: APPTYPE },
      { key: "competency_type", label: "인정유형", type: "select", options: COMPETENCY },
      { key: "topik_level", label: "TOPIK등급", type: "number" },
      { key: "recognized_level", label: "인정등급", type: "text" },
      { key: "test_date", label: "취득일", type: "date" },
      { key: "test_type", label: "시험종류", type: "text" },
    ],
    initial: (r) => ({ applicant_type: (r?.applicant_type as string) ?? "NEW", competency_type: (r?.competency_type as string) ?? "TOPIK", topik_level: nb(r?.topik_level as number), recognized_level: tx(r?.recognized_level as string), test_date: di(r?.test_date as string), test_type: tx(r?.test_type as string) }),
  },
  attendance: {
    title: "출석 입력", dataKey: "attendance",
    fields: [
      { key: "attendance_rate", label: "출석률(%)", type: "number", required: true },
      { key: "semester", label: "학기", type: "text" },
    ],
    initial: (r) => ({ attendance_rate: nb(r?.attendance_rate as number), semester: tx(r?.semester as string) }),
  },
  counsel: {
    title: "상담 등록", dataKey: "counsel",
    fields: [
      { key: "counsel_type", label: "상담유형", type: "text" },
      { key: "counsel_date", label: "상담일", type: "date" },
      { key: "counselor", label: "담당자", type: "text" },
      { key: "memo", label: "요약", type: "text" },
    ],
    initial: () => ({ counsel_type: "", counsel_date: "", counselor: "", memo: "" }),
  },
};

export default function Page() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const closed = useClosedYear() !== null;
  const [data, setData] = React.useState<StudentDetail | null | undefined>(undefined);
  const [editOpen, setEditOpen] = React.useState(false);
  const [editing, setEditing] = React.useState<string | null>(null);
  const [msg, setMsg] = React.useState<string | null>(null);

  const load = React.useCallback(() => {
    if (!id) return;
    getStudentDetail(id).then(setData).catch(() => setData(null));
  }, [id]);
  React.useEffect(() => load(), [load]);
  React.useEffect(() => {
    if (!msg) return;
    const t = setTimeout(() => setMsg(null), 3500);
    return () => clearTimeout(t);
  }, [msg]);

  if (data === undefined) return <PageHeader title="불러오는 중…" breadcrumb={["학생 관리", "상세"]} />;
  if (!data) {
    return (
      <>
        <PageHeader title="학생을 찾을 수 없습니다" breadcrumb={["학생 관리", "상세"]} />
        <Link href="/dashboard/students" className="text-xs font-bold text-blue hover:underline">← 학생 명단으로</Link>
      </>
    );
  }

  const b = data.basic;
  const fields: [string, React.ReactNode][] = [
    ["학번", b.id], ["성명(영문)", b.name_en || "-"], ["국적", b.nationality || "-"],
    ["국적코드", b.nationality_code || "-"], ["학과", b.department || "-"], ["전공", b.major || "-"],
    ["학년", b.grade_year ?? "-"],
    ["학위과정", b.degree_program ? DEGREE_LABELS[b.degree_program] ?? b.degree_program : "-"],
    ["학적상태", STATUS_LABELS[b.academic_status] ?? b.academic_status],
    ["학적변동일", b.status_changed_on || "-"], ["입학", b.admission_ym || "-"],
    ["비자유형", b.visa_type || "-"], ["지도교수", b.advisor_professor || "-"], ["담당자", b.staff_manager || "-"],
    ["이메일", b.email || "-"], ["연락처", b.phone || "-"], ["비고", b.note || "-"],
  ];

  const sections: {
    slug: string; columns: string[]; rows: React.ReactNode[][]; clearable: boolean; addLabel?: string;
  }[] = [
    { slug: "visa", clearable: true, columns: ["비자유형", "만료일", "발급일", "연장상태", "출입국 예약일"], rows: data.visa.map((v) => [v.visa_type, v.expiry_date, v.issue_date, EXT_LABEL[v.extension_status ?? "NONE"] ?? v.extension_status, v.appointment_at]) },
    { slug: "illegal-stay", clearable: true, columns: ["확정여부", "통보여부", "확정일", "사유", "출처"], rows: data.illegal_stay.map((i) => [yn(i.confirmed, "확정", "미확정"), yn(i.notified, "통보", "미통보"), i.confirmed_date, i.reason, i.source]) },
    { slug: "dropout", clearable: true, columns: ["탈락일", "유형", "사유"], rows: data.dropout.map((d) => [d.dropout_date, d.dropout_type, d.reason]) },
    { slug: "tuition", clearable: true, columns: ["등록여부", "납부액", "장학금", "학기"], rows: data.tuition.map((t) => [yn(t.registered, "등록", "미납"), t.tuition_paid?.toLocaleString() ?? "-", t.scholarship?.toLocaleString() ?? "-", t.semester]) },
    { slug: "law-education", clearable: true, columns: ["이수여부", "차수", "이수일", "시간"], rows: data.law_education.map((l) => [yn(l.completed, "이수", "미이수"), l.session_no, l.education_date, l.education_hours ?? "-"]) },
    { slug: "topik", clearable: true, columns: ["구분", "인정유형", "TOPIK등급", "인정등급", "취득일"], rows: data.topik.map((t) => [t.applicant_type === "NEW" ? "신입" : "재학", t.competency_type, t.topik_level ?? "-", t.recognized_level, t.test_date]) },
    { slug: "attendance", clearable: true, columns: ["출석률", "학기"], rows: data.attendance.map((a) => [a.attendance_rate != null ? `${a.attendance_rate}%` : "-", a.semester]) },
    { slug: "counsel", clearable: false, addLabel: "＋ 상담", columns: ["상담일", "유형", "담당자", "요약"], rows: data.counsel.map((c) => [c.counsel_date, c.counsel_type, c.counselor, c.memo || "-"]) },
  ];

  const DOMAIN_TITLE: Record<string, string> = {
    visa: "비자", "illegal-stay": "불법체류 확인", dropout: "중도탈락", tuition: "등록금·장학금",
    "law-education": "한국법령교육", topik: "공인언어능력", attendance: "출석", counsel: "상담 이력",
  };

  function recordFor(slug: string): Record<string, unknown> | undefined {
    if (slug === "counsel" || !data) return undefined;
    const arr = data[CFG[slug].dataKey] as unknown[];
    return arr?.[0] as Record<string, unknown> | undefined;
  }
  async function onClear(slug: string) {
    if (!id) return;
    await deleteStudentRecord(id, slug as StudentRecordDomain);
    setMsg("삭제되었습니다.");
    load();
  }
  function submitFor(slug: string) {
    return async (payload: Record<string, unknown>) => {
      if (slug === "counsel") {
        const res = await createCounsel({ student_no: id!, ...payload });
        setMsg("상담이 등록되었습니다.");
        return res;
      }
      if (slug === "visa" && payload.extension_status === "NONE") {
        payload = { ...payload, extension_status: null };
      }
      const res = await putStudentRecord(id!, slug as StudentRecordDomain, payload);
      const rc = res?.recalc;
      setMsg(
        rc && rc !== "ok"
          ? `저장됨 · 재계산 보류: ${rc}`
          : rc === "ok"
            ? "저장됨 · 재계산 완료"
            : "저장되었습니다.",
      );
      return res;
    };
  }

  return (
    <>
      <Link href="/dashboard/students" className="mb-2 inline-flex items-center gap-1 text-[11.5px] font-bold text-slate-400 hover:text-slate-600">
        <ChevronLeft className="size-3.5" /> 학생 명단
      </Link>

      <PageHeader
        title={b.name}
        subtitle={`${b.id} · ${b.nationality ?? "-"} · ${b.department ?? "-"}`}
        right={
          <div className="flex items-center gap-2">
            <Pill tone={scoreTone(data.score)}>위험점수 {data.score}점</Pill>
            <Dialog open={editOpen} onOpenChange={setEditOpen}>
              <DialogTrigger asChild>
                <Button size="sm" variant="outline" disabled={closed}>정보 수정</Button>
              </DialogTrigger>
              <DialogContent className="sm:max-w-2xl">
                <StudentBasicForm mode="edit" initial={b}
                  onSubmit={async (patch) => {
                    const { recalc } = await updateStudent(b.id, patch);
                    setMsg(recalc === "ok" ? "저장됨 · 재계산 완료" : `저장됨 · 재계산 보류: ${recalc}`);
                  }}
                  onDone={() => { setEditOpen(false); load(); }} />
              </DialogContent>
            </Dialog>
          </div>
        }
      />

      <SectionCard title="기본정보" className="mb-4">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-xs sm:grid-cols-3 lg:grid-cols-4">
          {fields.map(([k, v]) => (
            <div key={k} className="flex flex-col gap-0.5 border-b border-slate-100 py-1.5">
              <dt className="text-[10.5px] font-semibold text-slate-400">{k}</dt>
              <dd className="font-medium text-slate-700">{v}</dd>
            </div>
          ))}
        </dl>
      </SectionCard>

      {sections.map((s) => {
        const has = s.rows.length > 0;
        const locked = closed && s.slug !== "visa" && s.slug !== "counsel"; // these two are not kept by year
        return (
          <SectionCard
            key={s.slug}
            title={DOMAIN_TITLE[s.slug]}
            className="mb-4"
            action={
              <>
                <Button size="xs" variant="outline" disabled={locked} onClick={() => setEditing(s.slug)}>
                  {s.addLabel ?? (has ? "수정" : "＋ 입력")}
                </Button>
                {s.clearable && has && (
                  <Button size="xs" variant="ghost" disabled={locked} onClick={() => onClear(s.slug)}>삭제</Button>
                )}
              </>
            }
          >
            {has ? (
              <SimpleTable card={false} columns={s.columns} rows={s.rows} />
            ) : (
              <div className="py-6 text-center text-xs text-slate-400">기록이 없습니다.</div>
            )}
          </SectionCard>
        );
      })}

      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        {editing && (
          <RecordFormDialog
            title={CFG[editing].title}
            fields={CFG[editing].fields}
            initial={CFG[editing].initial(recordFor(editing))}
            onSubmit={submitFor(editing)}
            onDone={() => { setEditing(null); load(); }}
          />
        )}
      </Dialog>

      {msg && (
        <div className="fixed bottom-5 right-5 z-50 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-[0_8px_24px_rgba(16,24,40,.16)]">
          {msg}
        </div>
      )}
    </>
  );
}
