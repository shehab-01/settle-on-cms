"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { TRACK_LABEL } from "@/components/ieqas/format";
import { SubmissionCard } from "@/components/ieqas/submission-card";
import { CheckRow, message, Tick } from "@/components/settings/year-check";
import type { Track } from "@/lib/api/ieqas";
import {
  downloadReport,
  getReports,
  makeReport,
  saveReportInputs,
  type ReportFile,
  type ReportState,
  type ReportTrack,
} from "@/lib/api/reports";

const SLOW_SECONDS = 5; // a report that took longer is offered as a link instead of being downloaded at once
const INPUT_LIMIT = 2000;

const primary = "rounded-md bg-blue px-3.5 py-1.5 text-[12px] font-bold text-white hover:brightness-110 disabled:opacity-50";
const plain =
  "rounded-md border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-bold text-slate-600 hover:text-blue disabled:opacity-50";

/** What goes to the 재단, for the track and the 평가연도 on the screen: 보고서 만들기 (WO-21, 28, 29), 제출 파일 준비 and the
 * 이력 of the reports (WO-31). */
export function ReportCards({ track }: { track: Track }) {
  return (
    <div id="report" className="mt-4 flex scroll-mt-20 flex-col gap-4 pb-16">
      {track === "new" ? (
        <SectionCard title={makeTitle(track)} action={<Pill>준비 중</Pill>}>
          <p className="text-[12px] font-medium text-slate-500">신규 인증 보고서는 준비 중입니다.</p>
        </SectionCard>
      ) : (
        <Report key={track} track={track} />
      )}
    </div>
  );
}

const makeTitle = (track: Track) => `정량지표 보고서 만들기 · ${TRACK_LABEL[track]}`;

function Report({ track }: { track: ReportTrack }) {
  const [state, setState] = React.useState<ReportState | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [cover, setCover] = React.useState(true);
  const [text, setText] = React.useState("");
  const [busy, setBusy] = React.useState<"make" | "save" | null>(null);
  const [seconds, setSeconds] = React.useState(0);
  const [made, setMade] = React.useState<ReportFile | null>(null);
  const [saved, setSaved] = React.useState(false);

  const load = React.useCallback(
    () =>
      getReports(track)
        .then((s) => {
          setState(s);
          setText(s.inputs.video30_rule ?? "");
        })
        .catch((e) => setError(message(e, "불러오지 못했습니다."))),
    [track],
  );
  React.useEffect(() => {
    void load();
  }, [load]);

  const loaded = state !== null;
  React.useEffect(() => {
    // opened from the menu: the card was not on the page yet when the browser looked for it
    if (loaded && window.location.hash === "#report") document.getElementById("report")?.scrollIntoView();
  }, [loaded]);

  React.useEffect(() => {
    if (busy !== "make") return;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [busy]);

  if (!state) {
    return (
      <SectionCard title={makeTitle(track)}>
        <p className="text-[12px] font-medium text-slate-400">{error ?? "불러오는 중…"}</p>
      </SectionCard>
    );
  }

  const typed = state.inputs.video30_rule;
  const changed = typed !== undefined && text !== typed;

  async function saveText() {
    const inputs = await saveReportInputs(track, { video30_rule: text });
    setState((s) => s && { ...s, inputs });
    setText(inputs.video30_rule ?? "");
    setSaved(true);
  }

  async function run(what: "make" | "save", action: () => Promise<void>, fallback: string) {
    setBusy(what);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(message(e, fallback));
      if (what === "make") await load(); // what blocks it may have changed since the page was opened
    } finally {
      setBusy(null);
    }
  }

  const make = () => {
    setSeconds(0);
    setMade(null);
    const started = Date.now();
    return run(
      "make",
      async () => {
        if (changed && !state.closed) await saveText();
        const file = await makeReport(track, cover);
        setMade(file);
        setState((s) => s && { ...s, files: [file, ...s.files] });
        if (Date.now() - started < SLOW_SECONDS * 1000) await downloadReport(file);
      },
      "보고서를 만들지 못했습니다.",
    );
  };
  const download = (f: ReportFile) => downloadReport(f).catch((e) => setError(message(e, "내려받지 못했습니다.")));

  return (
    <>
      <SectionCard title={makeTitle(track)}>
        <p className="text-[12px] font-medium leading-[1.6] text-slate-500">
          지금 화면의 값으로 {state.year}년 {TRACK_LABEL[track]} 정량지표 보고서(.hwpx)를 만듭니다.
          {state.draft && " 초안 연도의 보고서에는 모든 쪽에 ‘초안 · 확인용 — 제출용 값이 아닙니다’가 표시됩니다."}
          {!state.draft && !state.closed && " 마감한 뒤에 만든 파일만 제출용으로 표시됩니다."}
        </p>

        {typed !== undefined && (
          <div className="mt-3">
            <label className="flex flex-col gap-1 text-[11.5px] font-bold text-slate-500">
              단순동영상 30% 규정 · 제정(규정제출) 칸에 적을 내용
              <textarea
                value={text}
                onChange={(e) => {
                  setText(e.target.value);
                  setSaved(false);
                }}
                rows={3}
                maxLength={INPUT_LIMIT}
                disabled={state.closed || busy !== null}
                placeholder="비워 두면 보고서에도 빈칸으로 나옵니다"
                className="rounded-md border border-slate-200 bg-amber-lt px-2 py-1.5 text-[13px] font-medium text-slate-800 disabled:bg-slate-50"
              />
            </label>
            {!state.closed && (
              <div className="mt-1.5 flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => run("save", saveText, "저장하지 못했습니다.")}
                  disabled={!changed || busy !== null}
                  className={plain}
                >
                  저장
                </button>
                {saved && !changed && <span className="text-[11.5px] font-semibold text-slate-600">저장했습니다.</span>}
              </div>
            )}
          </div>
        )}

        {state.blocks.length > 0 && (
          <div className="mt-3 rounded-lg border border-slate-200 px-3 py-2">
            <p className="text-[11.5px] font-semibold text-red">아래 항목이 0건이 되어야 보고서를 만들 수 있습니다.</p>
            <ul className="mt-1">
              {state.blocks.map((b) => (
                <CheckRow key={b.key} item={{ ...b, level: "required" }} />
              ))}
            </ul>
          </div>
        )}

        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
          <button type="button" onClick={make} disabled={busy !== null || state.blocks.length > 0} className={primary}>
            보고서 만들기
          </button>
          <Tick checked={cover} disabled={busy !== null} onChange={setCover}>
            표지·목차 포함
          </Tick>
          <span role="status" className="text-[11.5px] font-semibold text-slate-600">
            {busy === "make" && `만드는 중… ${seconds}초`}
            {made && busy !== "make" && (
              <>
                만들었습니다.{" "}
                <button type="button" onClick={() => download(made)} className="text-blue hover:underline">
                  {made.file_name} 내려받기
                </button>
              </>
            )}
          </span>
        </div>
        {error && <p className="mt-2 text-[11.5px] font-semibold text-red">{error}</p>}

      </SectionCard>

      <SubmissionCard track={track} blocked={state.blocks.length > 0} report={state.files.find((f) => f.submission)} onDownload={download} />

      {state.files.length > 0 && <Files files={state.files} onDownload={download} />}
    </>
  );
}

const time = (s: string) => new Date(s).toLocaleString("ko-KR", { dateStyle: "short", timeStyle: "short" });

/** 만든 보고서 이력, folded (WO-31): the latest one in a line. The 제출용 files are always shown, and come first. */
function Files({ files, onDownload }: { files: ReportFile[]; onDownload: (f: ReportFile) => void }) {
  const [open, setOpen] = React.useState(false);
  const latest = files[0];
  const forSubmission = files.filter((f) => f.submission);
  const shown = open ? [...forSubmission, ...files.filter((f) => !f.submission)] : forSubmission;
  return (
    <SectionCard
      title="만든 보고서 이력"
      action={
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className="text-[11.5px] font-bold text-blue hover:underline"
        >
          {open ? "이력 접기" : `이력 ${files.length}개 펼치기`}
        </button>
      }
    >
      <p className="text-[12px] font-medium text-slate-600">
        최신 {time(latest.created_at)} · {latest.draft ? "초안" : latest.submission ? "제출용" : "확인용"} · {latest.rule_year}년 기준
      </p>
      {shown.length > 0 && <FileTable files={shown} onDownload={onDownload} />}
    </SectionCard>
  );
}

function FileTable({ files, onDownload }: { files: ReportFile[]; onDownload: (f: ReportFile) => void }) {
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="w-full min-w-max border-collapse text-[12px]">
        <thead className="bg-slate-50 text-slate-500">
          <tr className="[&>th]:border-b [&>th]:border-slate-200 [&>th]:px-2.5 [&>th]:py-1.5 [&>th]:text-left [&>th]:font-bold">
            <th>만든 시각</th>
            <th>만든 사람</th>
            <th>파일</th>
            <th>구분</th>
            <th>적용 기준</th>
          </tr>
        </thead>
        <tbody>
          {files.map((f) => (
            <tr key={f.id} className="[&>td]:border-b [&>td]:border-slate-100 [&>td]:px-2.5 [&>td]:py-1.5">
              <td className="tabular-nums text-slate-500">{time(f.created_at)}</td>
              <td className="text-slate-600">{f.created_by ?? "—"}</td>
              <td>
                <button type="button" onClick={() => onDownload(f)} className="font-semibold text-blue hover:underline">
                  {f.file_name}
                </button>
                {!f.with_cover && <span className="ml-1.5 text-[11px] text-slate-400">표지·목차 없음</span>}
              </td>
              <td>
                {f.draft ? <Pill tone="amber">초안</Pill> : f.submission ? <Pill tone="green">제출용</Pill> : <Pill>확인용</Pill>}
              </td>
              <td className="text-slate-500">{f.rule_year}년 기준</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
