"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { DataTable, type Column } from "@/components/common/data-table";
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
  getRequests,
  createRequest,
  REQUEST_STATUS_OPTIONS,
  type RequestRow,
  type RequestStatus,
} from "@/lib/api/history";

const COLUMNS: Column[] = [
  { header: "접수일" },
  { header: "요청 내용" },
  { header: "관련 지표" },
  { header: "처리기한" },
  { header: "상태" },
];

export default function Page() {
  const [rows, setRows] = React.useState<RequestRow[]>([]);
  const [open, setOpen] = React.useState(false);

  const refresh = React.useCallback(() => {
    getRequests().then(setRows).catch(() => setRows([]));
  }, []);
  React.useEffect(() => refresh(), [refresh]);

  return (
    <>
      <PageHeader title="교육부 보완요청 사항" breadcrumb={["인증이력", "보완요청"]} />
      <div className="mb-3 flex justify-end">
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm">＋ 보완요청 등록</Button>
          </DialogTrigger>
          <RequestForm
            onCreated={() => {
              setOpen(false);
              refresh();
            }}
          />
        </Dialog>
      </div>
      <DataTable
        columns={COLUMNS}
        rows={rows}
        unit="건"
        renderRow={(r) => (
          <>
            <td>{r.date}</td>
            <td>{r.content}</td>
            <td>{r.indicator}</td>
            <td>{r.deadline}</td>
            <td>
              <Pill tone={r.tone}>{r.status_label}</Pill>
            </td>
          </>
        )}
      />
    </>
  );
}

function RequestForm({ onCreated }: { onCreated: () => void }) {
  const [content, setContent] = React.useState("");
  const [indicator, setIndicator] = React.useState("");
  const [deadline, setDeadline] = React.useState("");
  const [status, setStatus] = React.useState<RequestStatus>("PENDING");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function submit() {
    if (!content.trim()) {
      setError("요청 내용을 입력하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await createRequest({
        content: content.trim(),
        indicator: indicator.trim() || undefined,
        deadline: deadline || undefined,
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
        <DialogTitle>보완요청 등록</DialogTitle>
      </DialogHeader>
      <div className="grid gap-3.5">
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">요청 내용</Label>
          <Input value={content} onChange={(e) => setContent(e.target.value)} placeholder="예: 산정 근거자료 세부내역 보완" />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">관련 지표 (선택)</Label>
            <Input value={indicator} onChange={(e) => setIndicator(e.target.value)} placeholder="예: 불법체류율" />
          </div>
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">처리기한</Label>
            <Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </div>
        </div>
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">상태</Label>
          <Select value={status} onValueChange={(v) => setStatus(v as RequestStatus)}>
            <SelectTrigger className="h-8 text-sm">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {REQUEST_STATUS_OPTIONS.map((o) => (
                <SelectItem key={o.value} value={o.value} className="text-xs">
                  {o.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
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
