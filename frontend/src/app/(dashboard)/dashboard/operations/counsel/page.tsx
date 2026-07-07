"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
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
import { getCounsel, createCounsel, type CounselRow } from "@/lib/api/operations";
import { getStudentList } from "@/lib/api/students";
import type { StudentListRow } from "@/types/student";
import { cn } from "@/lib/utils";

const TYPES = ["학적 상담", "비자 상담", "생활 상담", "진로 상담", "학업 상담", "기타 상담"];

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}

export default function Page() {
  const [rows, setRows] = React.useState<CounselRow[]>([]);
  const [open, setOpen] = React.useState(false);
  const [detail, setDetail] = React.useState<CounselRow | null>(null);

  const refresh = React.useCallback(() => {
    getCounsel()
      .then(setRows)
      .catch(() => setRows([]));
  }, []);

  React.useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <>
      <PageHeader title="학생 상담 이력" breadcrumb={["운영센터", "상담 이력"]} />

      <div className="mb-3 flex justify-end">
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm">＋ 상담 등록</Button>
          </DialogTrigger>
          <CounselForm
            onCreated={() => {
              setOpen(false);
              refresh();
            }}
          />
        </Dialog>
      </div>

      <SimpleTable
        columns={["상담일", "학번", "이름", "상담유형", "담당자"]}
        rows={rows.map((r) => [
          r.date,
          <button
            type="button"
            onClick={() => setDetail(r)}
            className="font-semibold text-blue underline-offset-2 hover:underline"
          >
            {r.student_no}
          </button>,
          r.name,
          r.type,
          r.counselor,
        ])}
      />

      <Dialog open={!!detail} onOpenChange={(o) => !o && setDetail(null)}>
        {detail && <CounselDetail row={detail} />}
      </Dialog>
    </>
  );
}

function CounselDetail({ row }: { row: CounselRow }) {
  const fields: [string, React.ReactNode][] = [
    ["상담일", row.date],
    ["학번", row.student_no],
    ["상담유형", row.type],
    ["담당자", row.counselor],
  ];
  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>
          {row.name}
          <span className="ml-2 text-sm font-normal text-slate-400">상담 상세</span>
        </DialogTitle>
      </DialogHeader>

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        {fields.map(([k, v]) => (
          <React.Fragment key={k}>
            <dt className="font-semibold text-slate-400">{k}</dt>
            <dd className="text-slate-700">{v}</dd>
          </React.Fragment>
        ))}
      </dl>

      <div className="mt-1 grid gap-1.5">
        <div className="text-xs font-semibold text-slate-400">상담 요약</div>
        <div className="min-h-16 whitespace-pre-wrap rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-sm text-slate-700">
          {row.memo?.trim() ? row.memo : <span className="text-slate-400">내용 없음</span>}
        </div>
      </div>
    </DialogContent>
  );
}

function CounselForm({ onCreated }: { onCreated: () => void }) {
  const [roster, setRoster] = React.useState<StudentListRow[]>([]);
  const [query, setQuery] = React.useState("");
  const [picked, setPicked] = React.useState<StudentListRow | null>(null);
  const [type, setType] = React.useState(TYPES[0]);
  const [date, setDate] = React.useState(todayISO());
  const [counselor, setCounselor] = React.useState("");
  const [memo, setMemo] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    getStudentList()
      .then(setRoster)
      .catch(() => setRoster([]));
  }, []);

  const matches = React.useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    return roster
      .filter((s) => s.name.toLowerCase().includes(q) || s.id.includes(query.trim()))
      .slice(0, 6);
  }, [roster, query]);

  async function submit() {
    if (!picked) {
      setError("상담 대상 학생을 선택하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await createCounsel({
        student_no: picked.id,
        counsel_date: date || undefined,
        counsel_type: type,
        counselor: counselor.trim() || undefined,
        memo: memo.trim() || undefined,
      });
      onCreated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>상담 이력 등록</DialogTitle>
      </DialogHeader>

      <div className="grid gap-3.5">
        {/* 학생 검색/선택 */}
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">상담 학생</Label>
          {picked ? (
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-2.5 py-1.5 text-sm">
              <span>
                <span className="font-semibold">{picked.name}</span>
                <span className="ml-2 text-slate-400">
                  {picked.id} · {picked.nation} · {picked.dept}
                </span>
              </span>
              <Button
                variant="ghost"
                size="xs"
                onClick={() => {
                  setPicked(null);
                  setQuery("");
                }}
              >
                변경
              </Button>
            </div>
          ) : (
            <>
              <Input
                placeholder="이름 또는 학번으로 검색"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              {matches.length > 0 && (
                <div className="overflow-hidden rounded-lg border border-slate-200">
                  {matches.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => setPicked(s)}
                      className={cn(
                        "flex w-full items-center justify-between px-2.5 py-1.5 text-left text-sm",
                        "hover:bg-slate-50",
                      )}
                    >
                      <span className="font-medium">{s.name}</span>
                      <span className="text-xs text-slate-400">
                        {s.id} · {s.nation}
                      </span>
                    </button>
                  ))}
                </div>
              )}
              {query.trim() && matches.length === 0 && (
                <p className="text-xs text-slate-400">일치하는 재학생이 없습니다.</p>
              )}
            </>
          )}
        </div>

        {/* 상담유형 + 상담일 */}
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">상담유형</Label>
            <Select value={type} onValueChange={setType}>
              <SelectTrigger className="h-8 text-sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {TYPES.map((t) => (
                  <SelectItem key={t} value={t} className="text-xs">
                    {t}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">상담일</Label>
            <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </div>
        </div>

        {/* 담당자 */}
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">담당자</Label>
          <Input
            placeholder="예: 국제처 김담당"
            value={counselor}
            onChange={(e) => setCounselor(e.target.value)}
          />
        </div>

        {/* 상담 요약 */}
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">상담 요약</Label>
          <Textarea
            placeholder="상담 내용을 요약해 입력하세요."
            value={memo}
            onChange={(e) => setMemo(e.target.value)}
          />
        </div>

        {error && <p className="text-xs font-medium text-red">{error}</p>}
      </div>

      <DialogFooter>
        <Button onClick={submit} disabled={saving || !picked}>
          {saving ? "저장 중…" : "저장"}
        </Button>
      </DialogFooter>
    </DialogContent>
  );
}
