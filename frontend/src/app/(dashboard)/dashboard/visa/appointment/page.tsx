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
} from "@/components/ui/dialog";
import {
  getVisaAppointments,
  patchVisaWorkflow,
  type VisaAppointmentRow,
} from "@/data/visa";

// display "YYYY.MM.DD" → date input "YYYY-MM-DD"
const di = (d: string) => (/^\d{4}\.\d{2}\.\d{2}$/.test(d) ? d.replaceAll(".", "-") : "");

function BookDialog({
  row,
  onClose,
  onDone,
}: {
  row: VisaAppointmentRow;
  onClose: () => void;
  onDone: () => void;
}) {
  const [date, setDate] = React.useState(di(row.datetime));
  const [reason, setReason] = React.useState(row.booked ? row.reason : "체류기간 연장");
  const [org, setOrg] = React.useState(row.org === "-" ? "서울출입국·외국인청" : row.org);
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function submit() {
    if (!date) {
      setError("예약일을 선택하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await patchVisaWorkflow(row.id, {
        appointment_at: date,
        appointment_reason: reason || null,
        appointment_org: org || null,
      });
      onDone();
    } catch {
      setError("저장에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>
          방문예약 {row.booked ? "수정" : "등록"} — {row.name} ({row.id})
        </DialogTitle>
      </DialogHeader>
      <div className="grid grid-cols-2 gap-3">
        <div className="grid gap-1.5">
          <Label className="text-[11px] font-semibold text-slate-500">예약일 *</Label>
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </div>
        <div className="grid gap-1.5">
          <Label className="text-[11px] font-semibold text-slate-500">예약 사유</Label>
          <Input value={reason} onChange={(e) => setReason(e.target.value)} />
        </div>
        <div className="col-span-2 grid gap-1.5">
          <Label className="text-[11px] font-semibold text-slate-500">방문 기관</Label>
          <Input value={org} onChange={(e) => setOrg(e.target.value)} />
        </div>
      </div>
      {error && <p className="text-xs font-medium text-red">{error}</p>}
      <DialogFooter>
        <Button variant="outline" onClick={onClose} disabled={saving}>취소</Button>
        <Button onClick={submit} disabled={saving}>{saving ? "저장 중…" : "저장"}</Button>
      </DialogFooter>
    </DialogContent>
  );
}

export default function Page() {
  const [rows, setRows] = React.useState<VisaAppointmentRow[]>([]);
  const [editing, setEditing] = React.useState<VisaAppointmentRow | null>(null);

  const load = React.useCallback(() => {
    getVisaAppointments().then(setRows).catch(() => {});
  }, []);
  React.useEffect(() => load(), [load]);

  return (
    <>
      <PageHeader title="출입국·외국인청 방문예약 현황" breadcrumb={["비자 관리", "출입국 예약현황"]} />
      {rows.length > 0 ? (
        <SimpleTable
          columns={["학번", "이름", "예약 사유", "예약일", "방문 기관", "상태", ""]}
          rows={rows.map((r) => [
            r.id,
            r.name,
            r.reason,
            r.datetime,
            r.org,
            <Pill key={`${r.id}-p`} tone={r.status.tone}>{r.status.label}</Pill>,
            <Button key={`${r.id}-b`} size="xs" variant="outline" onClick={() => setEditing(r)}>
              {r.booked ? "수정" : "예약 등록"}
            </Button>,
          ])}
        />
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white py-10 text-center text-xs text-slate-400">
          예약 건과 만료 임박(30일 이내) 학생이 없습니다.
        </div>
      )}
      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        {editing && (
          <BookDialog
            row={editing}
            onClose={() => setEditing(null)}
            onDone={() => { setEditing(null); load(); }}
          />
        )}
      </Dialog>
    </>
  );
}
