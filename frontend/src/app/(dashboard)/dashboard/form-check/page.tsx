"use client";

import * as React from "react";

import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { Pill, type PillTone } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { downloadCsv } from "@/components/ieqas/format";
import { schoolLine, useSchool } from "@/components/ieqas/indicator-shell";
import { checkForm, type CellCheck, type CellCheckStatus, type FormCheck } from "@/lib/api/ieqas-checks";
import { cn } from "@/lib/utils";

const STATUS: Record<CellCheckStatus, { text: string; tone: PillTone }> = {
  match: { text: "일치", tone: "green" },
  diff: { text: "불일치", tone: "red" },
  missing: { text: "SettleOn 값 없음", tone: "orange" },
  unknown: { text: "확인 불가", tone: "amber" },
};
const ORDER: CellCheckStatus[] = ["match", "diff", "missing", "unknown"];

function shown(v: string | null, kind: CellCheck["kind"]): string {
  if (v === null) return "—";
  if (kind === "check") return v;
  return /^-?\d+$/.test(v) ? Number(v).toLocaleString("ko-KR") : v;
}

function sheetCell(cell: string): string {
  return cell.split("!").pop() ?? cell;
}

function Upload({ onDone }: { onDone: (report: FormCheck) => void }) {
  const [file, setFile] = React.useState<File | null>(null);
  const [saveReview, setSaveReview] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const input = React.useRef<HTMLInputElement>(null);

  async function run() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      onDone(await checkForm(file, saveReview));
    } catch (e) {
      setError(e instanceof Error ? e.message : "서식을 검증하지 못했습니다.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <SectionCard title="02 서식 올리기" className="mb-4">
      <div className="mb-3 text-[12px] font-medium leading-[1.6] text-slate-500">
        학교가 직접 작성한 이 트랙의 02 서식(xlsx)을 올리면 집계값 · 대학 검토 값 · 재단 양식 값 · TRUE 여부를 SettleOn
        값과 칸별로 대조합니다. 엑셀에서 열어 저장한 파일이어야 수식 결과를 읽을 수 있습니다. 파일은 저장하지 않습니다.
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <input
          ref={input}
          type="file"
          accept=".xlsx,.xlsm"
          className="hidden"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setError(null);
          }}
        />
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={busy}
          className="rounded-lg border border-slate-200 px-3.5 py-[7px] text-[12px] font-bold text-slate-600 hover:border-blue-md hover:text-blue disabled:opacity-50"
        >
          파일 선택
        </button>
        <span className="min-w-0 truncate text-[12px] font-semibold text-slate-700">{file?.name ?? "선택된 파일 없음"}</span>
        <label className="flex items-center gap-1.5 text-[12px] font-semibold text-slate-600">
          <input type="checkbox" checked={saveReview} onChange={(e) => setSaveReview(e.target.checked)} disabled={busy} />
          대학 검토 값을 이 파일의 값으로 저장
        </label>
        <button
          type="button"
          onClick={run}
          disabled={!file || busy}
          className="rounded-lg bg-blue px-4 py-[7px] text-[12px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy ? "검증 중…" : "검증"}
        </button>
      </div>
      {saveReview && (
        <div className="mt-2 text-[11px] font-medium text-slate-500">
          서식의 대학 검토 값 칸에 숫자가 있는 지표만 바뀝니다. 빈 칸은 저장된 값을 그대로 둡니다. 변경은 감사 로그에 기록됩니다.
        </div>
      )}
      {error && <Notice tone="danger">{error}</Notice>}
    </SectionCard>
  );
}

function Result({ report }: { report: FormCheck }) {
  const [onlyOpen, setOnlyOpen] = React.useState(!report.passed);
  const open = report.rows.length - report.counts.match;
  const rows = report.rows.filter((r) => !onlyOpen || r.status !== "match");
  const groups = rows.reduce<{ label: string; rows: CellCheck[] }[]>((acc, r) => {
    const last = acc[acc.length - 1];
    if (last && last.label === r.indicator_label) last.rows.push(r);
    else acc.push({ label: r.indicator_label, rows: [r] });
    return acc;
  }, []);

  function download() {
    downloadCsv(
      `서식검증_${report.file_name.replace(/\.[^.]+$/, "")}.csv`,
      ["지표", "단계", "구분", "항목", "셀", "SettleOn", "학교 서식", "결과", "비고"],
      report.rows.map((r) => [
        r.indicator_label,
        report.stages[r.stage],
        report.kinds[r.kind],
        r.label,
        r.cell,
        r.settleon,
        r.school,
        STATUS[r.status].text,
        r.note,
      ]),
    );
  }

  return (
    <SectionCard
      title={`${report.file_name} · ${report.track_label} ${report.eval_year}`}
      action={
        <>
          <Pill tone={report.passed ? "green" : "red"} className="px-3 py-1 text-[12px]">
            {report.passed ? "통과" : `확인할 칸 ${open}개`}
          </Pill>
          <button
            type="button"
            onClick={download}
            className="rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-bold text-slate-600 hover:border-blue-md hover:text-blue"
          >
            결과 내려받기
          </button>
        </>
      }
    >
      <div className="mb-3 flex flex-wrap gap-2">
        {ORDER.map((s) => (
          <div key={s} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2">
            <Pill tone={STATUS[s].tone}>{STATUS[s].text}</Pill>
            <span className="text-[16px] font-extrabold tabular-nums text-slate-800">{report.counts[s]}</span>
          </div>
        ))}
      </div>

      {report.passed ? (
        <Notice tone="good">모든 칸이 SettleOn 값과 같습니다. 서식의 TRUE 여부도 모두 TRUE입니다.</Notice>
      ) : (
        <div className="text-[11.5px] font-medium leading-[1.6] text-slate-500">
          불일치는 학교 서식과 SettleOn 값이 다른 칸, SettleOn 값 없음은 서식에는 값이 있지만 SettleOn에 산출할 데이터가
          없는 칸, 확인 불가는 파일에 수식 결과가 저장되지 않은 칸입니다.
        </div>
      )}
      {report.warnings.length > 0 && (
        <Notice tone="warn">
          {report.warnings.map((w) => (
            <div key={w}>{w}</div>
          ))}
        </Notice>
      )}
      {report.saved_reviews !== undefined && (
        <Notice tone={report.review_errors?.length ? "warn" : "info"}>
          대학 검토 값 {report.saved_reviews}개를 이 파일의 값으로 저장했습니다.
          {report.review_errors?.map((e) => (
            <div key={e.cell}>
              저장하지 않음 · {sheetCell(e.cell)} ({e.value ?? "—"}): {e.message}
            </div>
          ))}
        </Notice>
      )}

      <label className="mb-2 mt-4 flex items-center gap-1.5 text-[12px] font-semibold text-slate-600">
        <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} />
        불일치만 보기 ({open} / {report.rows.length})
      </label>
      <div className="max-h-[560px] overflow-auto rounded-md border border-slate-100">
        <table className="w-full min-w-max border-collapse text-[11.5px]">
          <thead className="sticky top-0 z-10 bg-slate-50 text-slate-500">
            <tr>
              {["단계", "구분", "항목", "셀", "SettleOn", "학교 서식", "결과", "비고"].map((h, i) => (
                <th key={h} className={cn("px-2.5 py-1.5 font-bold", i === 4 || i === 5 ? "text-right" : "text-left")}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {groups.length === 0 && (
              <tr>
                <td colSpan={8} className="py-6 text-center font-semibold text-slate-400">
                  확인할 칸이 없습니다.
                </td>
              </tr>
            )}
            {groups.map((g) => (
              <React.Fragment key={g.label}>
                <tr className="border-t border-slate-200 bg-slate-50/60">
                  <td colSpan={8} className="px-2.5 py-1.5 text-[12px] font-bold text-slate-700">
                    {g.label}
                  </td>
                </tr>
                {g.rows.map((r, i) => (
                  <tr
                    key={`${r.cell}-${r.label}-${i}`}
                    className={cn("border-t border-slate-100 align-top", r.status === "diff" && "bg-red-lt/60")}
                  >
                    <td className="whitespace-nowrap px-2.5 py-1.5 text-slate-600">{report.stages[r.stage]}</td>
                    <td className="whitespace-nowrap px-2.5 py-1.5 text-slate-600">{report.kinds[r.kind]}</td>
                    <td className="px-2.5 py-1.5 font-semibold text-slate-700">{r.label}</td>
                    <td className="whitespace-nowrap px-2.5 py-1.5 font-mono text-[11px] text-slate-500" title={r.cell}>
                      {sheetCell(r.cell)}
                    </td>
                    <td className="whitespace-nowrap px-2.5 py-1.5 text-right font-semibold tabular-nums text-slate-800">
                      {shown(r.settleon, r.kind)}
                    </td>
                    <td
                      className={cn(
                        "whitespace-nowrap px-2.5 py-1.5 text-right font-semibold tabular-nums",
                        r.status === "diff" ? "text-red" : "text-slate-800",
                      )}
                    >
                      {shown(r.school, r.kind)}
                    </td>
                    <td className="whitespace-nowrap px-2.5 py-1.5">
                      <Pill tone={STATUS[r.status].tone}>{STATUS[r.status].text}</Pill>
                    </td>
                    <td className="px-2.5 py-1.5 text-slate-500">{r.note}</td>
                  </tr>
                ))}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </SectionCard>
  );
}

/** 서식 검증 (WO-10, X-05): the school's own 02 workbook against SettleOn, cell by cell. */
export default function FormCheckPage() {
  const [config] = useSchool();
  const [report, setReport] = React.useState<FormCheck | null>(null);

  return (
    <>
      <PageHeader title="서식 검증" subtitle={schoolLine(config)} />
      <div className="-mt-2 mb-4 text-[12px] font-medium leading-[1.6] text-slate-500">
        학교가 작성한 02 서식을 SettleOn 값과 칸별로 대조합니다.
      </div>
      <Upload onDone={setReport} />
      {report && <Result key={`${report.file_name}-${report.rows.length}-${report.counts.diff}`} report={report} />}
    </>
  );
}
