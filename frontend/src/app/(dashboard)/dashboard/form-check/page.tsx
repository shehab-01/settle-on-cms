"use client";

import * as React from "react";

import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { Pill, type PillTone } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { downloadCsv } from "@/components/ieqas/format";
import { schoolLine, useSchool } from "@/components/ieqas/indicator-shell";
import {
  checkForm,
  downloadFilledForms,
  runTemplateCheck,
  type AutoCheckStatus,
  type CellCheck,
  type CellCheckStatus,
  type FormCheck,
  type TemplateCheck,
} from "@/lib/api/ieqas-checks";
import { useAuthStore } from "@/stores/auth-store";
import { cn } from "@/lib/utils";
import { draftMarked, useClosedYear, useYear } from "@/stores/year-store";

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
  const closed = useClosedYear() !== null;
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
          <input type="checkbox" checked={saveReview} onChange={(e) => setSaveReview(e.target.checked)} disabled={busy || closed} />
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
      draftMarked(`서식검증_${report.file_name.replace(/\.[^.]+$/, "")}.csv`),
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

const AUTO_STATUS: Record<AutoCheckStatus, { text: string; tone: PillTone }> = {
  match: { text: "일치", tone: "green" },
  diff: { text: "불일치", tone: "red" },
  no_input: { text: "입력 없음", tone: "slate" },
};

/** 서식 자동값 대조 (WO-16): SettleOn fills the blank 02 templates, the 재단's formulas recalculate them. */
function TemplateCheckCard() {
  const [report, setReport] = React.useState<TemplateCheck | null>(null);
  const [busy, setBusy] = React.useState<"check" | "download" | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [onlyOpen, setOnlyOpen] = React.useState(true);
  // a check of SettleOn itself: folded for 담당자, who can still open it (WO-R6)
  const isManager = useAuthStore((s) => s.canManageUsers);
  const [toggled, setToggled] = React.useState<boolean | null>(null);
  const open = toggled ?? isManager;

  async function run(kind: "check" | "download") {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "check") setReport(await runTemplateCheck());
      else await downloadFilledForms(report?.eval_year ?? new Date().getFullYear());
    } catch (e) {
      setError(e instanceof Error ? e.message : "대조하지 못했습니다");
    } finally {
      setBusy(null);
    }
  }

  const button =
    "rounded-lg px-[14px] py-[6px] text-[11.5px] font-bold transition disabled:cursor-not-allowed disabled:opacity-50";
  return (
    <SectionCard
      title="서식 자동값 대조 (3트랙) · 관리자·개발자용"
      className="mb-4"
      action={
        <div className="flex items-center gap-2">
          {report && (
            <Pill tone={report.passed ? "green" : "red"} className="px-3 py-1 text-[12px]">
              {report.passed ? "3트랙 모두 일치" : `불일치 ${report.diff}건`}
            </Pill>
          )}
          <button
            type="button"
            onClick={() => setToggled(!open)}
            aria-expanded={open}
            className="rounded-lg border border-slate-200 px-3 py-[4px] text-[11.5px] font-bold text-slate-600 hover:border-blue-md"
          >
            {open ? "접기" : "열기"}
          </button>
        </div>
      }
    >
      {!open ? (
        <div className="text-[12px] font-medium text-slate-500">
          SettleOn 계산이 재단 서식의 수식과 맞는지 보는 검증용입니다. 일반 담당자는 쓰지 않아도 됩니다.
        </div>
      ) : (
        <>
      <div className="mb-3 text-[12px] font-medium leading-[1.6] text-slate-500">
        SettleOn이 학교 데이터로 트랙별 빈 02 서식을 채우고, 재단 서식의 수식으로 다시 계산한 값(재단 양식 값)을
        SettleOn 값과 비교합니다. 파일을 올리지 않아도 되며, 서식 재계산에 10~30초 걸립니다.
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => run("check")}
          className={cn(button, "bg-blue text-white hover:opacity-90")}
        >
          {busy === "check" ? "대조하는 중…" : "대조 실행"}
        </button>
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => run("download")}
          className={cn(button, "bg-slate-100 text-slate-700 hover:bg-slate-200")}
        >
          {busy === "download" ? "만드는 중…" : "채운 02 서식 내려받기"}
        </button>
      </div>
      {error && (
        <Notice tone="danger" className="mt-3">
          {error}
        </Notice>
      )}

      {report && (
        <>
          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-3">
            {report.tracks.map((t) => (
              <div key={t.track} className="rounded-lg border border-slate-200 px-3 py-2">
                <div className="mb-1 flex items-center justify-between gap-2">
                  <span className="text-[12.5px] font-bold text-slate-800">
                    {t.track_label}
                    {t.own && <span className="ml-1 text-[11px] font-semibold text-blue">· 이 학교</span>}
                  </span>
                  <Pill tone={t.passed ? "green" : "red"}>{t.passed ? "일치" : `불일치 ${t.counts.diff}`}</Pill>
                </div>
                <div className="text-[11.5px] font-medium text-slate-500">
                  일치 {t.counts.match} · 입력 없음 {t.counts.no_input}
                </div>
              </div>
            ))}
          </div>
          {report.tracks.some((t) => t.warnings.length > 0) && (
            <Notice tone="warn" className="mt-3">
              {report.tracks.flatMap((t) =>
                t.warnings.map((w) => (
                  <div key={`${t.track}-${w}`}>
                    {t.track_label}: {w}
                  </div>
                )),
              )}
            </Notice>
          )}
          <label className="mb-2 mt-4 flex items-center gap-1.5 text-[12px] font-semibold text-slate-600">
            <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} />
            불일치만 보기
          </label>
          <div className="max-h-[480px] overflow-auto rounded-md border border-slate-100">
            <table className="w-full min-w-max border-collapse text-[11.5px]">
              <thead className="sticky top-0 z-10 bg-slate-50 text-slate-500">
                <tr>
                  {["트랙", "지표", "단계", "셀", "SettleOn", "재단 양식 값", "결과", "비고"].map((h, i) => (
                    <th
                      key={h}
                      className={cn("px-2.5 py-1.5 font-bold", i === 4 || i === 5 ? "text-right" : "text-left")}
                    >
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {report.tracks.flatMap((t) =>
                  t.rows
                    .filter((r) => !onlyOpen || r.status === "diff")
                    .map((r) => (
                      <tr
                        key={`${t.track}-${r.cell}-${r.stage}`}
                        className={cn("border-t border-slate-100", r.status === "diff" && "bg-red-lt/60")}
                      >
                        <td className="whitespace-nowrap px-2.5 py-1.5 text-slate-600">{t.track_label}</td>
                        <td className="whitespace-nowrap px-2.5 py-1.5 font-semibold text-slate-700">
                          {r.indicator_label}
                        </td>
                        <td className="whitespace-nowrap px-2.5 py-1.5 text-slate-600">
                          {r.stage === "before" ? "소명 전" : "소명 후"}
                        </td>
                        <td
                          className="whitespace-nowrap px-2.5 py-1.5 font-mono text-[11px] text-slate-500"
                          title={r.cell}
                        >
                          {r.cell}
                        </td>
                        <td className="whitespace-nowrap px-2.5 py-1.5 text-right font-semibold tabular-nums">
                          {r.settleon ?? "—"}
                        </td>
                        <td
                          className={cn(
                            "whitespace-nowrap px-2.5 py-1.5 text-right font-semibold tabular-nums",
                            r.status === "diff" && "text-red",
                          )}
                        >
                          {r.workbook ?? "—"}
                        </td>
                        <td className="whitespace-nowrap px-2.5 py-1.5">
                          <Pill tone={AUTO_STATUS[r.status].tone}>{AUTO_STATUS[r.status].text}</Pill>
                        </td>
                        <td className="px-2.5 py-1.5 text-slate-500">{r.note}</td>
                      </tr>
                    )),
                )}
                {onlyOpen && report.diff === 0 && (
                  <tr>
                    <td colSpan={8} className="py-6 text-center font-semibold text-slate-400">
                      불일치가 없습니다. 모든 칸을 보려면 체크를 해제하세요.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
        </>
      )}
    </SectionCard>
  );
}

/** The first 평가연도 whose 02 서식 the 재단 gave us (개정 8, answer 8) */
const FORMS_FROM = 2026;

/** 서식 검증 (WO-10, X-05): the school's own 02 workbook against SettleOn, cell by cell; 서식 자동값 대조 (WO-16). */
export default function FormCheckPage() {
  const [config] = useSchool();
  const year = useYear();
  const [report, setReport] = React.useState<FormCheck | null>(null);

  return (
    <>
      <PageHeader title="서식 검증" subtitle={schoolLine(config)} />
      <div className="-mt-2 mb-4 text-[12px] font-medium leading-[1.6] text-slate-500">
        학교가 직접 작성한 재단 양식(02 서식)과 SettleOn 계산값이 같은지 확인합니다. 업로드 자료를 올리는 화면이 아니라 계산이
        맞는지 검증하는 화면입니다.
      </div>
      {year < FORMS_FROM ? (
        <Notice tone="warn">
          {year}년 서식 검증은 준비 중입니다 ({FORMS_FROM} 서식만 지원합니다)
        </Notice>
      ) : (
        <Upload onDone={setReport} />
      )}
      {report && <Result key={`${report.file_name}-${report.rows.length}-${report.counts.diff}`} report={report} />}
      {year >= FORMS_FROM && <TemplateCheckCard />}
    </>
  );
}
