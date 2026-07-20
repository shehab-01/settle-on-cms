"use client";

import * as React from "react";
import { ChevronLeft, ChevronRight, Plus, Trash2, ExternalLink } from "lucide-react";

import { TenantLink as Link } from "@/components/common/tenant-link";

import {
  getCalendar,
  createTimelineEvent,
  updateTimelineEvent,
  deleteTimelineEvent,
  type TimelineItem,
} from "@/lib/api/home";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

// type accent — custom(blue): user to-do · compliance(amber): IEQAS cycle ·
// derived(slate): computed from data
const TYPE_DOT: Record<TimelineItem["type"], string> = {
  custom: "bg-blue",
  compliance: "bg-amber-ink",
  derived: "bg-slate-400",
};

// ── local-date helpers (avoid UTC shifts from Date.toISOString) ───────────────
function iso(y: number, m0: number, d: number): string {
  return `${y}-${String(m0 + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}
function todayISO(): string {
  const n = new Date();
  return iso(n.getFullYear(), n.getMonth(), n.getDate());
}
function addDays(base: Date, n: number): Date {
  const d = new Date(base);
  d.setDate(d.getDate() + n);
  return d;
}
/** 42-cell (6-week) grid starting on the Sunday on/before the 1st. */
function monthGrid(year: number, month0: number): Date[] {
  const first = new Date(year, month0, 1);
  const gridStart = addDays(first, -first.getDay());
  return Array.from({ length: 42 }, (_, i) => addDays(gridStart, i));
}
function fmtDayTitle(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const wd = WEEKDAYS[new Date(y, m - 1, d).getDay()];
  return `${y}년 ${m}월 ${d}일 (${wd})`;
}

export function CalendarBoard() {
  const now = React.useMemo(() => new Date(), []);
  const [cursor, setCursor] = React.useState({ y: now.getFullYear(), m: now.getMonth() });
  const [items, setItems] = React.useState<TimelineItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [showOverlay, setShowOverlay] = React.useState(true);
  const [openDay, setOpenDay] = React.useState<string | null>(null);

  const grid = React.useMemo(() => monthGrid(cursor.y, cursor.m), [cursor]);
  const rangeFrom = iso(grid[0].getFullYear(), grid[0].getMonth(), grid[0].getDate());
  const rangeTo = iso(grid[41].getFullYear(), grid[41].getMonth(), grid[41].getDate());
  const today = todayISO();

  const reload = React.useCallback(() => {
    setLoading(true);
    getCalendar(rangeFrom, rangeTo)
      .then(setItems)
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [rangeFrom, rangeTo]);

  React.useEffect(() => {
    reload();
  }, [reload]);

  const byDate = React.useMemo(() => {
    const map = new Map<string, TimelineItem[]>();
    for (const it of items) {
      if (!showOverlay && it.type !== "custom") continue;
      (map.get(it.date) ?? map.set(it.date, []).get(it.date)!).push(it);
    }
    return map;
  }, [items, showOverlay]);

  const move = (delta: number) => {
    const m = cursor.m + delta;
    setCursor({ y: cursor.y + Math.floor(m / 12), m: ((m % 12) + 12) % 12 });
  };
  const goToday = () => setCursor({ y: now.getFullYear(), m: now.getMonth() });

  // ── mutations (refetch after each — small data, keeps state honest) ──────────
  const toggleDone = async (it: TimelineItem) => {
    if (!it.id) return;
    await updateTimelineEvent(it.id, { done: !it.done });
    reload();
  };
  const addTodo = async (date: string, title: string, note: string) => {
    await createTimelineEvent({ event_date: date, title, note: note || undefined });
    reload();
  };
  const removeTodo = async (id: string) => {
    await deleteTimelineEvent(id);
    reload();
  };

  const openCounts = items.filter((i) => i.type === "custom" && !i.done).length;

  return (
    <div>
      {/* toolbar */}
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-1">
          <button
            onClick={() => move(-1)}
            className="rounded-lg border border-slate-200 p-1.5 text-slate-500 transition hover:bg-slate-50"
            aria-label="이전 달"
          >
            <ChevronLeft className="size-4" />
          </button>
          <button
            onClick={() => move(1)}
            className="rounded-lg border border-slate-200 p-1.5 text-slate-500 transition hover:bg-slate-50"
            aria-label="다음 달"
          >
            <ChevronRight className="size-4" />
          </button>
          <button
            onClick={goToday}
            className="ml-1 rounded-lg border border-slate-200 px-3 py-1.5 text-[11.5px] font-bold text-slate-600 transition hover:bg-slate-50"
          >
            오늘
          </button>
        </div>
        <div className="text-lg font-extrabold tracking-tight text-slate-800">
          {cursor.y}년 {cursor.m + 1}월
        </div>
        <div className="ml-auto flex items-center gap-3 text-[11px] font-semibold text-slate-500">
          <span className="text-slate-400">진행 중 할 일 {openCounts}건</span>
          <label className="flex cursor-pointer select-none items-center gap-1.5">
            <input
              type="checkbox"
              checked={showOverlay}
              onChange={(e) => setShowOverlay(e.target.checked)}
              className="size-3.5 accent-blue"
            />
            관련 일정 표시
          </label>
        </div>
      </div>

      {/* legend */}
      <div className="mb-2 flex items-center gap-4 text-[10.5px] font-semibold text-slate-400">
        <span className="flex items-center gap-1.5">
          <span className="size-2 rounded-full bg-blue" /> 할 일
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-2 rounded-full bg-slate-400" /> 자동 감지 (비자·법령 등)
        </span>
      </div>

      {/* grid */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div className="grid grid-cols-7 border-b border-slate-100 bg-slate-50">
          {WEEKDAYS.map((w, i) => (
            <div
              key={w}
              className={cn(
                "py-2 text-center text-[11px] font-bold text-slate-500",
                i === 0 && "text-red",
                i === 6 && "text-blue",
              )}
            >
              {w}
            </div>
          ))}
        </div>

        <div className="grid grid-cols-7">
          {grid.map((d, idx) => {
            const dISO = iso(d.getFullYear(), d.getMonth(), d.getDate());
            const inMonth = d.getMonth() === cursor.m;
            const isToday = dISO === today;
            const dayItems = byDate.get(dISO) ?? [];
            const shown = dayItems.slice(0, 3);
            const extra = dayItems.length - shown.length;

            return (
              <button
                key={idx}
                onClick={() => setOpenDay(dISO)}
                className={cn(
                  "flex min-h-[104px] flex-col gap-0.5 border-b border-r border-slate-100 p-1.5 text-left transition hover:bg-slate-50/70",
                  idx % 7 === 6 && "border-r-0",
                  idx >= 35 && "border-b-0",
                  !inMonth && "bg-slate-50/40",
                )}
              >
                <div
                  className={cn(
                    "mb-0.5 flex size-[22px] items-center justify-center rounded-full text-[11.5px] font-bold",
                    !inMonth ? "text-slate-300" : "text-slate-600",
                    isToday && "bg-blue text-white",
                  )}
                >
                  {d.getDate()}
                </div>
                {shown.map((it, i) => (
                  <div
                    key={it.id ?? `${it.type}-${i}`}
                    className={cn(
                      "flex items-center gap-1 rounded px-1 py-[1px] text-[10px] font-semibold leading-tight",
                      it.type === "custom"
                        ? it.done
                          ? "text-slate-300 line-through"
                          : "text-slate-600"
                        : "text-slate-400",
                    )}
                  >
                    <span
                      className={cn(
                        "size-1.5 shrink-0 rounded-full",
                        it.done ? "bg-slate-300" : TYPE_DOT[it.type],
                      )}
                    />
                    <span className="truncate">{it.label}</span>
                  </div>
                ))}
                {extra > 0 && (
                  <div className="px-1 text-[9.5px] font-bold text-slate-400">
                    +{extra}건 더보기
                  </div>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {loading && (
        <div className="mt-2 text-[11px] font-semibold text-slate-400">불러오는 중…</div>
      )}

      <DayModal
        dayISO={openDay}
        items={openDay ? byDate.get(openDay) ?? [] : []}
        onClose={() => setOpenDay(null)}
        onToggle={toggleDone}
        onAdd={addTodo}
        onDelete={removeTodo}
      />
    </div>
  );
}

function DayModal({
  dayISO,
  items,
  onClose,
  onToggle,
  onAdd,
  onDelete,
}: {
  dayISO: string | null;
  items: TimelineItem[];
  onClose: () => void;
  onToggle: (it: TimelineItem) => void;
  onAdd: (date: string, title: string, note: string) => Promise<void>;
  onDelete: (id: string) => void;
}) {
  const [title, setTitle] = React.useState("");
  const [note, setNote] = React.useState("");
  const [saving, setSaving] = React.useState(false);

  React.useEffect(() => {
    setTitle("");
    setNote("");
  }, [dayISO]);

  const submit = async () => {
    if (!dayISO || !title.trim() || saving) return;
    setSaving(true);
    try {
      await onAdd(dayISO, title.trim(), note.trim());
      setTitle("");
      setNote("");
    } finally {
      setSaving(false);
    }
  };

  const todos = items.filter((i) => i.type === "custom");
  const context = items.filter((i) => i.type !== "custom");

  return (
    <Dialog open={dayISO !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="w-[440px] max-w-[92vw]">
        <DialogHeader>
          <DialogTitle className="text-[14px] font-bold text-slate-800">
            {dayISO ? fmtDayTitle(dayISO) : ""}
          </DialogTitle>
        </DialogHeader>

        {/* to-dos */}
        <div className="space-y-1">
          {todos.length === 0 && (
            <div className="py-1 text-[11.5px] font-semibold text-slate-400">
              등록된 할 일이 없습니다.
            </div>
          )}
          {todos.map((t) => (
            <div key={t.id} className="group flex items-start gap-2 rounded-lg px-1 py-1.5 hover:bg-slate-50">
              <input
                type="checkbox"
                checked={t.done}
                onChange={() => onToggle(t)}
                className="mt-0.5 size-4 shrink-0 accent-blue"
              />
              <div className="min-w-0 flex-1">
                <div
                  className={cn(
                    "text-[12px] font-semibold",
                    t.done ? "text-slate-300 line-through" : "text-slate-700",
                  )}
                >
                  {t.label}
                </div>
                {t.note && (
                  <div className="mt-0.5 text-[10.5px] font-medium text-slate-400">{t.note}</div>
                )}
              </div>
              <button
                onClick={() => t.id && onDelete(t.id)}
                className="mt-0.5 hidden text-slate-300 transition hover:text-red group-hover:block"
                aria-label="삭제"
              >
                <Trash2 className="size-3.5" />
              </button>
            </div>
          ))}
        </div>

        {/* add form */}
        <div className="mt-1 space-y-1.5 rounded-lg bg-slate-50 p-2">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && submit()}
            placeholder="할 일 추가"
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1.5 text-[12px] font-semibold text-slate-700 outline-none focus:border-blue"
          />
          <div className="flex items-center gap-1.5">
            <input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submit()}
              placeholder="메모 (선택)"
              className="min-w-0 flex-1 rounded-md border border-slate-200 bg-white px-2 py-1.5 text-[11px] font-medium text-slate-600 outline-none focus:border-blue"
            />
            <button
              onClick={submit}
              disabled={saving || !title.trim()}
              className="flex shrink-0 items-center gap-1 rounded-md bg-blue px-3 py-1.5 text-[11px] font-bold text-white transition hover:bg-blue/90 disabled:opacity-40"
            >
              <Plus className="size-3.5" /> 추가
            </button>
          </div>
        </div>

        {/* read-only context (compliance + derived) */}
        {context.length > 0 && (
          <div className="mt-1 border-t border-slate-100 pt-2">
            <div className="mb-1 text-[10px] font-bold uppercase tracking-[.04em] text-slate-400">
              관련 일정
            </div>
            {context.map((c, i) => (
              <div key={i} className="flex items-center gap-2 py-1 text-[11.5px] font-semibold text-slate-500">
                <span
                  className={cn("size-1.5 shrink-0 rounded-full", TYPE_DOT[c.type])}
                />
                <span className="min-w-0 flex-1 truncate">{c.label}</span>
                {c.href && (
                  <Link
                    href={c.href}
                    className="shrink-0 text-slate-300 transition hover:text-blue"
                    aria-label="바로가기"
                  >
                    <ExternalLink className="size-3.5" />
                  </Link>
                )}
              </div>
            ))}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
