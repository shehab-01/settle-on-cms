"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { importPastResults, type PastResultsImport } from "@/lib/api/indicators";
import { cn } from "@/lib/utils";

/** 지난 연도 결과 입력 (WO-R8, wireframe v4 F): the results of years before SettleOn, typed in Excel files. Folded, as it is
 * optional; `#past-results` in the address opens it. */
export function PastResultsInput({ onSaved }: { onSaved: () => void }) {
  const box = React.useRef<HTMLDetailsElement>(null);
  const [files, setFiles] = React.useState<File[]>([]);
  const [over, setOver] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState<PastResultsImport | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (window.location.hash !== "#past-results" || !box.current) return;
    box.current.open = true;
    box.current.scrollIntoView({ block: "center" });
  }, []);

  function choose(list: FileList | null) {
    if (!list?.length) return;
    setFiles([...list]);
    setResult(null);
    setError(null);
  }

  async function upload() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await importPastResults(files));
      setFiles([]);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : "가져오지 못했습니다.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <details ref={box} id="past-results" className="mt-3 scroll-mt-24 rounded-lg border border-slate-200 px-4 py-3">
      <summary className="cursor-pointer text-[12.5px] font-bold text-slate-800">지난 연도 결과 입력 (선택)</summary>
      <p className="mt-2 text-[11.5px] font-medium leading-[1.7] text-slate-500">
        세틀온을 쓰기 전 연도의 결과를 숫자로 넣어 두면 올해와 비교해 볼 수 있습니다. 넣지 않아도 올해 지표 계산에는 영향이 없습니다. 자세히 다시
        계산하려면 연도를 선택해 자료를 올리세요.
      </p>
      <p className="mt-1 text-[11.5px] font-medium text-slate-500">
        입력할 지표: 등록금 부담률 · 법령 이수율 · 중도탈락률 · 언어능력(신입·재학) · 불법체류율(참고)
      </p>

      <label
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          choose(e.dataTransfer.files);
        }}
        className={cn(
          "mt-3 block cursor-pointer rounded-lg border border-dashed px-4 py-5 text-center text-[12px] font-medium focus-within:border-blue",
          over ? "border-blue bg-blue-lt text-blue" : "border-slate-300 bg-slate-50 text-slate-500",
        )}
      >
        <input
          type="file"
          accept=".xlsx"
          multiple
          className="sr-only"
          onChange={(e) => {
            choose(e.target.files);
            e.target.value = "";
          }}
        />
        {files.length > 0 ? (
          <span className="font-semibold text-blue">{files.map((f) => f.name).join(", ")}</span>
        ) : (
          "파일을 끌어 놓거나 선택하세요 · 여러 파일을 한 번에 첨부할 수 있습니다"
        )}
      </label>

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button size="sm" onClick={upload} disabled={!files.length || busy}>
          {busy ? "가져오는 중…" : "가져오기"}
        </Button>
        <a href="/templates/indicator-history.xlsx" download className="text-xs font-semibold text-blue hover:underline">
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
        <div role="status" className="mt-3 space-y-1 text-xs">
          {result.years.map((y) => (
            <p key={y.year} className={cn("font-bold", y.missing.length ? "text-amber-ink" : "text-green")}>
              {y.year}: {y.of}개 지표 중 {y.entered}개 입력됨{y.missing.length > 0 && ` (${y.missing.join(", ")} 없음)`}
            </p>
          ))}
          {result.errors.length > 0 && (
            <>
              <p className="font-bold text-red">넣지 못한 행 {result.errors.length}건</p>
              <ul className="list-inside list-disc text-red">
                {result.errors.slice(0, 10).map((e) => (
                  <li key={`${e.file} ${e.row}`}>
                    {e.file} {e.row}행: {e.message}
                  </li>
                ))}
                {result.errors.length > 10 && <li>… 외 {result.errors.length - 10}건</li>}
              </ul>
            </>
          )}
        </div>
      )}
    </details>
  );
}
