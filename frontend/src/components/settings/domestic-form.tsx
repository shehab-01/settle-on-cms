"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { getDomestic, putDomestic, type DomesticRow } from "@/lib/api/ieqas";
import { getTenantConfig } from "@/lib/api/tenant";

type Draft = { semester: string; label: string; student_count: string; tuition_total: string; scholarship_total: string };

const FIELDS: [keyof Omit<Draft, "semester" | "label">, string][] = [
  ["student_count", "④ 내국인 학생 수 (명)"],
  ["tuition_total", "⑤ 내국인 등록금 납입총액 (원)"],
  ["scholarship_total", "⑥ 내국인 장학금 수혜총액 (원)"],
];

const toDraft = (r: DomesticRow): Draft => ({
  semester: r.semester,
  label: r.label ?? r.semester,
  student_count: r.student_count?.toString() ?? "",
  tuition_total: r.tuition_total?.toString() ?? "",
  scholarship_total: r.scholarship_total?.toString() ?? "",
});

/**
 * 양식 (10) 내국인 집계: replaces the deleted 국내학생 1인 평균 순등록금. 등록금 ④~⑥ per semester, in 원;
 * the calculation truncates the totals to 천원.
 */
export function DomesticForm() {
  const [legacyAverage, setLegacyAverage] = React.useState<number | null>(null);
  const [rows, setRows] = React.useState<Draft[] | null>(null);
  const [note, setNote] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [message, setMessage] = React.useState<{ tone: "ok" | "err"; text: string } | null>(null);

  React.useEffect(() => {
    getDomestic()
      .then((f) => {
        setRows(f.rows.map(toDraft));
        setNote(f.note);
      })
      .catch((e) => setMessage({ tone: "err", text: e instanceof Error ? e.message : "불러오지 못했습니다." }));
    getTenantConfig()
      .then((c) => setLegacyAverage(c.domestic_avg_net_tuition))
      .catch(() => undefined);
  }, []);

  function set(i: number, key: keyof Draft, value: string) {
    setRows((cur) => cur && cur.map((r, j) => (j === i ? { ...r, [key]: value.replace(/[^\d]/g, "") } : r)));
  }

  async function save() {
    if (!rows) return;
    const filled = rows.filter((r) => FIELDS.some(([k]) => r[k] !== ""));
    if (filled.some((r) => FIELDS.some(([k]) => r[k] === ""))) {
      setMessage({ tone: "err", text: "입력한 학기는 세 칸을 모두 채우세요." });
      return;
    }
    setSaving(true);
    setMessage(null);
    try {
      const f = await putDomestic(
        filled.map((r) => ({
          semester: r.semester,
          student_count: Number(r.student_count),
          tuition_total: Number(r.tuition_total),
          scholarship_total: Number(r.scholarship_total),
        })),
      );
      setRows(f.rows.map(toDraft));
      setMessage({ tone: "ok", text: "저장했습니다. 등록금 부담률을 다시 계산했습니다." });
    } catch (e) {
      setMessage({ tone: "err", text: e instanceof Error ? e.message : "저장하지 못했습니다." });
    } finally {
      setSaving(false);
    }
  }

  return (
    <SectionCard title="내국인 집계 입력 (양식 10)" className="mb-4">
      {legacyAverage != null && (
        <div className="mb-3 rounded-md bg-slate-50 px-3 py-2 text-[11.5px] font-medium text-slate-500">
          삭제된 항목: 국내학생 1인 평균 순등록금 {legacyAverage.toLocaleString("ko-KR")}원 → 내국인 집계(학생 수 ·
          등록금 총액 · 장학금 총액)로 대체합니다.
        </div>
      )}
      {!rows ? (
        <div className="py-4 text-center text-xs font-semibold text-slate-400">{message?.text ?? "불러오는 중…"}</div>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-max border-collapse text-[12px]">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="border border-slate-200 px-2.5 py-1.5 text-left font-bold">학기</th>
                  {FIELDS.map(([, label]) => (
                    <th key={label} className="border border-slate-200 px-2.5 py-1.5 text-left font-bold">
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={r.semester}>
                    <td className="border border-slate-200 px-2.5 py-1.5 font-semibold text-slate-700">{r.label}</td>
                    {FIELDS.map(([key]) => (
                      <td key={key} className="border border-slate-200 bg-amber-lt p-0">
                        <input
                          value={r[key] === "" ? "" : Number(r[key]).toLocaleString("ko-KR")}
                          onChange={(e) => set(i, key, e.target.value)}
                          inputMode="numeric"
                          className="h-8 w-full bg-transparent px-2.5 text-right font-bold tabular-nums text-slate-800 outline-none focus:bg-white"
                          aria-label={`${r.label} ${key}`}
                          disabled={saving}
                        />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-2 text-[11px] font-medium text-slate-500">{note}</div>
          {message && (
            <div className={message.tone === "ok" ? "mt-2 text-[11.5px] font-semibold text-green" : "mt-2 text-[11.5px] font-semibold text-red"}>
              {message.text}
            </div>
          )}
          <button
            type="button"
            onClick={save}
            disabled={saving}
            className="mt-3 rounded-lg bg-blue px-4 py-[7px] text-[12px] font-bold text-white hover:opacity-90 disabled:opacity-50"
          >
            {saving ? "저장 중…" : "저장"}
          </button>
        </>
      )}
    </SectionCard>
  );
}
