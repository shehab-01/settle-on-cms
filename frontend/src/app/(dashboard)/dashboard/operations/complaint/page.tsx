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
  getComplaints,
  createComplaint,
  COMPLAINT_STATUS_OPTIONS,
  type ComplaintRow,
  type ComplaintStatus,
} from "@/lib/api/operations";

export default function Page() {
  const [rows, setRows] = React.useState<ComplaintRow[]>([]);
  const [open, setOpen] = React.useState(false);

  const refresh = React.useCallback(() => {
    getComplaints().then(setRows).catch(() => setRows([]));
  }, []);
  React.useEffect(() => refresh(), [refresh]);

  return (
    <>
      <PageHeader title="민원 처리 이력" breadcrumb={["운영센터", "민원 이력"]} />
      <div className="mb-3 flex justify-end">
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm">＋ 민원 등록</Button>
          </DialogTrigger>
          <ComplaintForm
            onCreated={() => {
              setOpen(false);
              refresh();
            }}
          />
        </Dialog>
      </div>
      <SimpleTable
        columns={["접수일", "학번", "유형", "처리상태"]}
        rows={rows.map((r) => [
          r.date,
          r.student_no,
          r.type,
          <Pill key={r.id} tone={r.tone}>
            {r.status_label}
          </Pill>,
        ])}
      />
    </>
  );
}

function ComplaintForm({ onCreated }: { onCreated: () => void }) {
  const [type, setType] = React.useState("");
  const [studentNo, setStudentNo] = React.useState("");
  const [content, setContent] = React.useState("");
  const [status, setStatus] = React.useState<ComplaintStatus>("RECEIVED");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function submit() {
    if (!type.trim()) {
      setError("민원 유형을 입력하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await createComplaint({
        complaint_type: type.trim(),
        student_no: studentNo.trim() || undefined,
        content: content.trim() || undefined,
        status,
      });
      onCreated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "등록에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>민원 등록</DialogTitle>
      </DialogHeader>
      <div className="grid gap-3.5">
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">민원 유형</Label>
          <Input value={type} onChange={(e) => setType(e.target.value)} placeholder="예: 장학금 관련 문의" />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">학번 (선택)</Label>
            <Input value={studentNo} onChange={(e) => setStudentNo(e.target.value)} placeholder="20260001" />
          </div>
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">처리상태</Label>
            <Select value={status} onValueChange={(v) => setStatus(v as ComplaintStatus)}>
              <SelectTrigger className="h-8 text-sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {COMPLAINT_STATUS_OPTIONS.map((o) => (
                  <SelectItem key={o.value} value={o.value} className="text-xs">
                    {o.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">내용 (선택)</Label>
          <Input value={content} onChange={(e) => setContent(e.target.value)} placeholder="민원 내용 요약" />
        </div>
        {error && <p className="text-xs font-medium text-red">{error}</p>}
      </div>
      <DialogFooter>
        <Button onClick={submit} disabled={saving}>
          {saving ? "등록 중…" : "등록"}
        </Button>
      </DialogFooter>
    </DialogContent>
  );
}
