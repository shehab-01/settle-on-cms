"use client";

import * as React from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { getAuditLog, type AuditRow } from "@/lib/api/operations";
import { cn } from "@/lib/utils";

const show = (v: unknown): string => {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "object") return JSON.stringify(v, null, 1).replace(/\n\s*/g, " ");
  return String(v);
};

/** 변경 전·후 by key: objects side by side; anything else as one value each. */
function Changes({ before, after }: { before: unknown; after: unknown }) {
  const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);
  if (isObj(before) || isObj(after)) {
    const b = isObj(before) ? before : {};
    const a = isObj(after) ? after : {};
    const keys = Array.from(new Set([...Object.keys(b), ...Object.keys(a)]));
    return (
      <table className="w-full border-collapse text-[11.5px]">
        <thead className="text-slate-400">
          <tr className="[&>th]:px-2 [&>th]:py-1 [&>th]:text-left [&>th]:font-bold">
            <th className="w-1/4">항목</th>
            <th>변경 전</th>
            <th>변경 후</th>
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => (
            <tr key={k} className="border-t border-slate-100 align-top [&>td]:px-2 [&>td]:py-1">
              <td className="font-semibold text-slate-600">{k}</td>
              <td className="break-all text-slate-500">{show(b[k])}</td>
              <td className="break-all text-slate-800">{show(a[k])}</td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }
  return (
    <div className="grid grid-cols-2 gap-3 text-[11.5px]">
      <div><span className="font-bold text-slate-400">변경 전 </span>{show(before)}</div>
      <div><span className="font-bold text-slate-400">변경 후 </span>{show(after)}</div>
    </div>
  );
}

export default function Page() {
  const [rows, setRows] = React.useState<AuditRow[] | null>(null);
  const [open, setOpen] = React.useState<Set<string>>(new Set());
  const [query, setQuery] = React.useState("");

  React.useEffect(() => {
    getAuditLog()
      .then(setRows)
      .catch(() => setRows([]));
  }, []);

  const toggle = (id: string) =>
    setOpen((cur) => {
      const next = new Set(cur);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const q = query.trim();
  const shown = (rows ?? []).filter((r) => !q || [r.action, r.target, r.actor].some((t) => t.includes(q)));

  return (
    <>
      <PageHeader
        title="감사로그"
        subtitle="INSERT 전용 · 수정·삭제 불가 · 데이터 초기화 후에도 보존 · 보존기간 최소 3년"
        breadcrumb={["운영센터", "감사로그"]}
      />
      <SectionCard
        action={
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="행위·대상·수행자 검색"
            className="h-8 w-56 rounded-md border border-slate-200 px-2 text-[12px]"
          />
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-[12px]">
            <thead className="bg-slate-50 text-slate-500">
              <tr className="[&>th]:border-b [&>th]:border-slate-200 [&>th]:px-2.5 [&>th]:py-1.5 [&>th]:text-left [&>th]:font-bold">
                <th className="w-6" />
                <th>일시</th>
                <th>수행자</th>
                <th>행위</th>
                <th>대상</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => {
                const has = r.before != null || r.after != null;
                const isOpen = open.has(r.id);
                return (
                  <React.Fragment key={r.id}>
                    <tr
                      className={cn("border-b border-slate-100 [&>td]:px-2.5 [&>td]:py-1.5", has && "cursor-pointer hover:bg-slate-50")}
                      onClick={() => has && toggle(r.id)}
                    >
                      <td className="text-slate-400">
                        {has ? isOpen ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" /> : null}
                      </td>
                      <td className="whitespace-nowrap tabular-nums text-slate-500">{r.datetime}</td>
                      <td className="text-slate-700">{r.actor}</td>
                      <td className="font-semibold text-slate-800">{r.action}</td>
                      <td className="text-slate-600">{r.target}</td>
                    </tr>
                    {has && isOpen && (
                      <tr className="border-b border-slate-100 bg-slate-50/60">
                        <td />
                        <td colSpan={4} className="px-2.5 py-2">
                          <Changes before={r.before} after={r.after} />
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
              {rows !== null && shown.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[12px] font-semibold text-slate-400">
                    기록이 없습니다.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {rows === null && <div className="py-6 text-center text-xs font-semibold text-slate-400">불러오는 중…</div>}
      </SectionCard>
    </>
  );
}
