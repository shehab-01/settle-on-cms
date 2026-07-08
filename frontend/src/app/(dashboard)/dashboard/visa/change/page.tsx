"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  CHANGE_STATUS_OPTIONS,
  createVisaChange,
  deleteVisaChange,
  getVisaChanges,
  updateVisaChange,
  type VisaChangeRow,
} from "@/data/visa";

const VISA_TYPES = ["D-2", "D-4", "D-10", "E-7", "F-2", "F-4", "F-6"];

function CreateDialog({ onDone }: { onDone: () => void }) {
  const [open, setOpen] = React.useState(false);
  const [sno, setSno] = React.useState("");
  const [toVisa, setToVisa] = React.useState("D-10");
  const [date, setDate] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function submit() {
    if (!sno.trim()) {
      setError("학번을 입력하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await createVisaChange({
        student_no: sno.trim(),
        to_visa: toVisa,
        planned_date: date || undefined,
      });
      setOpen(false);
      setSno("");
      setDate("");
      onDone();
    } catch (e) {
      const detail = (e as { response?: { data?: { detail?: string } } })
        .response?.data?.detail;
      setError(detail ?? "등록에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">＋ 변경 예정 등록</Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>비자 변경 예정 등록</DialogTitle>
        </DialogHeader>
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label className="text-[11px] font-semibold text-slate-500">학번 *</Label>
            <Input value={sno} onChange={(e) => setSno(e.target.value)} placeholder="20241234" />
          </div>
          <div className="grid gap-1.5">
            <Label className="text-[11px] font-semibold text-slate-500">변경 예정 비자 *</Label>
            <Select value={toVisa} onValueChange={setToVisa}>
              <SelectTrigger className="h-8 text-sm"><SelectValue /></SelectTrigger>
              <SelectContent>
                {VISA_TYPES.map((v) => (
                  <SelectItem key={v} value={v} className="text-xs">{v}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid gap-1.5">
            <Label className="text-[11px] font-semibold text-slate-500">예정일</Label>
            <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </div>
        </div>
        <p className="text-[11px] text-slate-400">
          현재 비자는 학생의 비자 기록에서 자동으로 채워집니다.
        </p>
        {error && <p className="text-xs font-medium text-red">{error}</p>}
        <DialogFooter>
          <Button onClick={submit} disabled={saving}>
            {saving ? "등록 중…" : "등록"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function Page() {
  const [rows, setRows] = React.useState<VisaChangeRow[]>([]);

  const load = React.useCallback(() => {
    getVisaChanges().then(setRows).catch(() => {});
  }, []);
  React.useEffect(() => load(), [load]);

  async function setStatus(id: string, status: string) {
    await updateVisaChange(id, { status });
    load();
  }
  async function remove(id: string) {
    await deleteVisaChange(id);
    load();
  }

  return (
    <>
      <PageHeader
        title="비자 변경 예정 명단"
        subtitle="D-2→D-10, D-10→E-7, D-10→F-2 등 전환 예정 학생"
        breadcrumb={["비자 관리", "비자 변경 예정"]}
        right={<CreateDialog onDone={load} />}
      />
      {rows.length > 0 ? (
        <SimpleTable
          columns={["학번", "이름", "현재 비자", "변경 예정 비자", "예정일", "진행상태", ""]}
          rows={rows.map((r) => [
            r.sno,
            r.name,
            r.cur,
            r.next,
            r.date,
            <Select key={`${r.id}-s`} value={r.statusCode} onValueChange={(v) => setStatus(r.id, v)}>
              <SelectTrigger className="h-7 w-auto min-w-[110px] border-none bg-transparent p-0 shadow-none">
                <Pill tone={r.status.tone}>{r.status.label}</Pill>
              </SelectTrigger>
              <SelectContent>
                {CHANGE_STATUS_OPTIONS.map((o) => (
                  <SelectItem key={o.value} value={o.value} className="text-xs">{o.label}</SelectItem>
                ))}
              </SelectContent>
            </Select>,
            <Button key={`${r.id}-d`} size="xs" variant="ghost" onClick={() => remove(r.id)}>
              삭제
            </Button>,
          ])}
        />
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white py-10 text-center text-xs text-slate-400">
          등록된 변경 예정 건이 없습니다. 우측 상단에서 등록하세요.
        </div>
      )}
    </>
  );
}
