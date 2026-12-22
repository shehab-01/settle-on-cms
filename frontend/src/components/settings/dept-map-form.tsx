"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { getDeptFieldMap, putDeptFieldMap, type DeptFieldRow } from "@/lib/api/ieqas";

/**
 * 학과 → 계열: fills an empty 계열 in form (1) when calculating (students are not changed). The departments
 * in the roster that have no 계열 yet are listed first, so the school sees what is left.
 */
export function DeptMapForm() {
  const [rows, setRows] = React.useState<DeptFieldRow[] | null>(null);
  const [saving, setSaving] = React.useState(false);
  const [message, setMessage] = React.useState<{ tone: "ok" | "err"; text: string } | null>(null);

  const load = React.useCallback(() => {
    getDeptFieldMap()
      .then((m) => setRows([...m.unmapped.map((d) => ({ department: d, field_group: "" })), ...m.rows]))
      .catch((e) => setMessage({ tone: "err", text: e instanceof Error ? e.message : "불러오지 못했습니다." }));
  }, []);
  React.useEffect(load, [load]);

  function set(i: number, key: keyof DeptFieldRow, value: string) {
    setRows((cur) => cur && cur.map((r, j) => (j === i ? { ...r, [key]: value } : r)));
  }

  async function save() {
    if (!rows) return;
    setSaving(true);
    setMessage(null);
    try {
      const m = await putDeptFieldMap(
        rows
          .map((r) => ({ department: r.department.trim(), field_group: r.field_group.trim() }))
          .filter((r) => r.department && r.field_group),
      );
      setRows([...m.unmapped.map((d) => ({ department: d, field_group: "" })), ...m.rows]);
      setMessage({ tone: "ok", text: "저장했습니다. 다시 계산했습니다." });
    } catch (e) {
      setMessage({ tone: "err", text: e instanceof Error ? e.message : "저장하지 못했습니다." });
    } finally {
      setSaving(false);
    }
  }

  const unmapped = rows?.filter((r) => !r.field_group.trim()).length ?? 0;

  return (
    <SectionCard
      title="학과 → 계열 매핑"
      className="mb-4"
      action={unmapped > 0 ? <span className="text-[11px] font-bold text-orange">계열 미지정 {unmapped}개 학과</span> : undefined}
    >
      <div className="mb-2 text-[11px] font-medium text-slate-500">
        학생 기본정보(양식 1)의 계열이 비어 있으면 이 표로 채워 계산합니다. 학생 자료는 바꾸지 않습니다.
      </div>
      {!rows ? (
        <div className="py-4 text-center text-xs font-semibold text-slate-400">{message?.text ?? "불러오는 중…"}</div>
      ) : (
        <>
          <div className="max-h-[320px] overflow-auto rounded-md border border-slate-100">
            <table className="w-full border-collapse text-[12px]">
              <thead className="sticky top-0 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-2.5 py-1.5 text-left font-bold">학과</th>
                  <th className="px-2.5 py-1.5 text-left font-bold">계열</th>
                  <th className="w-10" />
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i} className="border-t border-slate-100">
                    <td className="p-1">
                      <input
                        value={r.department}
                        onChange={(e) => set(i, "department", e.target.value)}
                        className="h-8 w-full rounded border border-transparent px-2 font-semibold text-slate-700 outline-none focus:border-blue"
                        aria-label="학과"
                      />
                    </td>
                    <td className="p-1">
                      <input
                        value={r.field_group}
                        onChange={(e) => set(i, "field_group", e.target.value)}
                        placeholder="예: 인문사회계열"
                        className="h-8 w-full rounded border border-slate-200 bg-amber-lt px-2 font-semibold text-slate-800 outline-none focus:border-blue"
                        aria-label="계열"
                      />
                    </td>
                    <td className="p-1 text-center">
                      <button
                        type="button"
                        onClick={() => setRows((cur) => cur && cur.filter((_, j) => j !== i))}
                        className="text-[11px] font-bold text-slate-400 hover:text-red"
                        aria-label="행 삭제"
                      >
                        삭제
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex items-center gap-2">
            <button
              type="button"
              onClick={() => setRows((cur) => [...(cur ?? []), { department: "", field_group: "" }])}
              className="rounded-lg border border-slate-200 px-3 py-[6px] text-[12px] font-bold text-slate-600 hover:border-blue-md"
            >
              행 추가
            </button>
            <button
              type="button"
              onClick={save}
              disabled={saving}
              className="rounded-lg bg-blue px-4 py-[7px] text-[12px] font-bold text-white hover:opacity-90 disabled:opacity-50"
            >
              {saving ? "저장 중…" : "저장"}
            </button>
            {message && (
              <span className={message.tone === "ok" ? "text-[11.5px] font-semibold text-green" : "text-[11.5px] font-semibold text-red"}>
                {message.text}
              </span>
            )}
          </div>
        </>
      )}
    </SectionCard>
  );
}
