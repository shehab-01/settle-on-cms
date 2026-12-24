"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { Button } from "@/components/ui/button";
import { useYear } from "@/stores/year-store";
import {
  importIndicatorHistory,
  type HistoryImportResult,
} from "@/lib/api/indicators";

/**
 * 지표 이력 가져오기 — a new SaaS has no stored history, so a university bootstraps
 * its past-year indicator values from an Excel. Rows upsert into indicator_results;
 * the current year is computed by recalc, not imported. Feeds the 추이 charts.
 */
export function IndicatorHistoryImport() {
  const year = useYear();
  const [file, setFile] = React.useState<File | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState<HistoryImportResult | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  async function upload() {
    if (!file) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await importIndicatorHistory(file));
    } catch (e) {
      setError(e instanceof Error ? e.message : "가져오기에 실패했습니다.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <SectionCard title="지표 이력 가져오기" className="mt-4">
      <p className="mb-3 text-xs leading-relaxed text-slate-500">
        과거 연도의 지표 산출값(엑셀)을 업로드하면 대시보드 추이 차트에 반영됩니다.
        열: <b>지표</b> · <b>평가연도</b> · <b>구분</b>(공인언어능력만 신입/재학) ·
        <b> 산출값</b> · <b>통과여부</b>. 현재 평가연도({year})는 업로드 데이터로 자동
        계산되므로 <b>과거 연도만</b> 입력하세요.
      </p>

      <div className="flex flex-wrap items-center gap-2.5">
        <input
          type="file"
          accept=".xlsx"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="text-xs text-slate-600 file:mr-2 file:rounded-md file:border file:border-slate-200 file:bg-slate-50 file:px-2.5 file:py-1 file:text-xs file:font-semibold file:text-slate-600"
        />
        <Button size="sm" onClick={upload} disabled={!file || busy}>
          {busy ? "가져오는 중…" : "가져오기"}
        </Button>
        <a
          href="/templates/indicator-history.xlsx"
          download
          className="text-xs font-semibold text-blue hover:underline"
        >
          양식 다운로드
        </a>
        <a
          href="/templates/sample-indicator-history.xlsx"
          download
          className="text-xs font-semibold text-slate-400 hover:text-slate-600 hover:underline"
        >
          샘플 데이터
        </a>
      </div>

      {error && <p className="mt-2 text-xs font-medium text-red">{error}</p>}
      {result && (
        <div className="mt-3 text-xs">
          <p className="font-bold text-green">{result.imported}건 반영되었습니다.</p>
          {result.errors.length > 0 && (
            <ul className="mt-1.5 list-inside list-disc text-red">
              {result.errors.slice(0, 10).map((e, i) => (
                <li key={i}>
                  {e.row}행: {e.message}
                </li>
              ))}
              {result.errors.length > 10 && <li>… 외 {result.errors.length - 10}건</li>}
            </ul>
          )}
        </div>
      )}
    </SectionCard>
  );
}
