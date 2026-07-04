"use client";

import * as React from "react";
import { Search } from "lucide-react";

import { searchStudents } from "@/lib/api/students";
import { useUIStore } from "@/stores/ui-store";
import type { StudentSearchHit } from "@/types/student";
import { cn } from "@/lib/utils";

export function GlobalSearch() {
  const [query, setQuery] = React.useState("");
  const [results, setResults] = React.useState<StudentSearchHit[]>([]);
  const [open, setOpen] = React.useState(false);
  const [touched, setTouched] = React.useState(false);
  const inputRef = React.useRef<HTMLInputElement>(null);
  const wrapRef = React.useRef<HTMLDivElement>(null);
  const openStudent = useUIStore((s) => s.openStudent);

  // debounce the (mock) search
  React.useEffect(() => {
    const q = query.trim();
    if (!q) {
      setResults([]);
      setTouched(false);
      return;
    }
    setTouched(true);
    let active = true;
    const t = setTimeout(() => {
      searchStudents(q).then((hits) => {
        if (active) setResults(hits);
      });
    }, 150);
    return () => {
      active = false;
      clearTimeout(t);
    };
  }, [query]);

  // ⌘K / Ctrl+K to focus, Escape to close
  React.useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
        setOpen(true);
      }
      if (e.key === "Escape") setOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // click-outside to close
  React.useEffect(() => {
    function onClick(e: MouseEvent) {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  function choose(hit: StudentSearchHit) {
    setOpen(false);
    setQuery("");
    openStudent(hit.id);
  }

  return (
    <div ref={wrapRef} className="relative w-[340px] max-w-[42vw]">
      <Search className="pointer-events-none absolute left-3 top-1/2 size-[15px] -translate-y-1/2 text-slate-400" />
      <input
        ref={inputRef}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onFocus={() => query && setOpen(true)}
        placeholder="학생 이름, 학번, 국적, 비자유형으로 검색"
        className="w-full rounded-full border border-slate-200 bg-slate-50 py-2 pl-[34px] pr-14 text-[12.5px] font-medium text-slate-700 outline-none transition focus:border-blue focus:bg-white focus:ring-[3px] focus:ring-blue-lt"
      />
      <kbd className="pointer-events-none absolute right-[10px] top-1/2 -translate-y-1/2 rounded border border-slate-200 bg-white px-[6px] py-px text-[9.5px] font-bold text-slate-300">
        ⌘K
      </kbd>

      {open && touched && (
        <div className="absolute left-0 top-[calc(100%+8px)] z-[60] max-h-[340px] w-full overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-[0_12px_28px_rgba(16,24,40,.14)]">
          {results.length === 0 ? (
            <div className="p-[18px] text-center text-xs font-semibold text-slate-400">
              검색 결과가 없습니다. 학생이 명단 화면에서 한 번 이상 표시된 후
              검색에 노출됩니다.
            </div>
          ) : (
            results.map((r) => (
              <button
                key={r.id}
                onClick={() => choose(r)}
                className="flex w-full items-center justify-between border-b border-slate-100 px-[14px] py-[10px] text-left last:border-none hover:bg-slate-50"
              >
                <div>
                  <div className="text-[12.5px] font-bold text-slate-800">
                    {r.name}
                  </div>
                  <div className="mt-0.5 text-[10.5px] font-medium text-slate-400">
                    {r.id} · {r.nation} · {r.visa}
                  </div>
                </div>
                <span
                  className={cn(
                    "rounded-[10px] px-[7px] py-0.5 text-[9.5px] font-bold",
                    r.score >= 70
                      ? "bg-red-lt text-red"
                      : "bg-blue-lt text-blue",
                  )}
                >
                  {r.score >= 70 ? "위험" : "학생"}
                </span>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
}
