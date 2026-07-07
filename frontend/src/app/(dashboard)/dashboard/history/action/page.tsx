"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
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
  getActions,
  createAction,
  ACTION_KIND_OPTIONS,
  type ActionRow,
  type ActionKind,
} from "@/lib/api/history";

export default function Page() {
  const [rows, setRows] = React.useState<ActionRow[]>([]);
  const [open, setOpen] = React.useState(false);

  const refresh = React.useCallback(() => {
    getActions().then(setRows).catch(() => setRows([]));
  }, []);
  React.useEffect(() => refresh(), [refresh]);

  return (
    <>
      <PageHeader title="조치내역 타임라인" breadcrumb={["인증이력", "조치내역"]} />
      <div className="mb-3 flex justify-end">
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm">＋ 조치 등록</Button>
          </DialogTrigger>
          <ActionForm
            onCreated={() => {
              setOpen(false);
              refresh();
            }}
          />
        </Dialog>
      </div>
      <SectionCard>
        {rows.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400">조치내역이 없습니다.</div>
        ) : (
          rows.map((a) => (
            <div key={a.id} className="flex items-start gap-[11px] py-[9px]">
              <div className="mt-[5px] size-2 shrink-0 rounded-full" style={{ background: a.color }} />
              <div>
                <div className="text-xs font-bold text-slate-700">{a.title}</div>
                <div className="mt-0.5 text-[11px] font-medium text-slate-400">{a.meta}</div>
              </div>
            </div>
          ))
        )}
      </SectionCard>
    </>
  );
}

function ActionForm({ onCreated }: { onCreated: () => void }) {
  const [title, setTitle] = React.useState("");
  const [actor, setActor] = React.useState("");
  const [kind, setKind] = React.useState<ActionKind>("INFO");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function submit() {
    if (!title.trim()) {
      setError("조치 내용을 입력하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await createAction({
        title: title.trim(),
        actor: actor.trim() || undefined,
        kind,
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
        <DialogTitle>조치 등록</DialogTitle>
      </DialogHeader>
      <div className="grid gap-3.5">
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">조치 내용</Label>
          <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="예: 공인언어능력 보완자료 제출 완료" />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">담당자 (선택)</Label>
            <Input value={actor} onChange={(e) => setActor(e.target.value)} placeholder="예: 국제처 이담당" />
          </div>
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">구분</Label>
            <Select value={kind} onValueChange={(v) => setKind(v as ActionKind)}>
              <SelectTrigger className="h-8 text-sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {ACTION_KIND_OPTIONS.map((o) => (
                  <SelectItem key={o.value} value={o.value} className="text-xs">
                    {o.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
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
