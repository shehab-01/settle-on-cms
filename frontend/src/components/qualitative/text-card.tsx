"use client";

import * as React from "react";

import { Notice } from "@/components/common/notice";
import { SectionCard } from "@/components/common/section-card";
import { QualEditor, type Written } from "@/components/qualitative/editor";
import { Saver, type SaveStatus } from "@/components/qualitative/saver";
import { TablesCard } from "@/components/qualitative/tables-card";
import { copyLastYear, type QualDetail, type QualDraft, type QualText } from "@/lib/api/qualitative";
import { missingPlaces, withRows } from "@/lib/qual-tables";

const plain =
  "rounded-md border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-bold text-slate-600 hover:text-blue disabled:opacity-50";
const hint = "text-[11.5px] font-medium leading-[1.7] text-slate-500";

const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

/** 별첨1 표 입력, 실적 서술, 해당사항 없음 and 완료로 표시 of one 지표, saved together. Give it a new ``key`` to start from
 * another text. */
export function TextCard({
  detail,
  year,
  aiFiles,
  readOnly,
  onSaved,
  onReplaced,
  register,
}: {
  detail: QualDetail;
  year: number;
  /** files with AI 참고 허용 */
  aiFiles: number;
  readOnly: boolean;
  onSaved: (t: QualText) => void;
  /** the text was replaced on the server: load it again */
  onReplaced: () => void;
  /** gives the page the way to save before it shows another 지표 */
  register: (flush: () => Promise<boolean>) => void;
}) {
  const [saver, setSaver] = React.useState<Saver | null>(null);
  const [status, setStatus] = React.useState<SaveStatus>({ phase: "saved" });
  const [stored, setStored] = React.useState<QualText>(detail);
  const [text, setText] = React.useState<Written | null>(null);
  const [na, setNa] = React.useState(detail.not_applicable);
  const [reason, setReason] = React.useState(detail.na_reason);
  const [form, setForm] = React.useState(() => detail.form && withRows(detail.form));
  const [rule, setRule] = React.useState(detail.rule);
  const [changed, setChanged] = React.useState(false); // not saved yet
  const [ai, setAi] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!saver) return;
    register(() => saver.flush());
    const leave = (e: BeforeUnloadEvent) => {
      if (!saver.dirty) return;
      void saver.flush();
      e.preventDefault();
    };
    window.addEventListener("beforeunload", leave);
    return () => {
      window.removeEventListener("beforeunload", leave);
      void saver.flush();
    };
  }, [saver, register]);

  function start(w: Written) {
    setText(w);
    setSaver(
      new Saver(detail.code, detail.version, { doc: w.doc, not_applicable: na, na_reason: reason, form, rule }, {
        status: setStatus,
        saved: (t) => {
          setStored(t);
          onSaved(t);
        },
      }),
    );
  }

  function edit(next: Partial<QualDraft>, w: Written | null = text) {
    if (!saver || !w || readOnly) return;
    setChanged(saver.change({ doc: w.doc, not_applicable: na, na_reason: reason, form, rule, ...next }));
  }

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장하지 못했습니다");
    } finally {
      setBusy(false);
    }
  }

  const waiting = changed && status.phase !== "saved";
  const done = stored.done && !waiting;
  const missing = form && !na ? missingPlaces(form, rule) : 0;
  const mayFinish = na ? !!reason.trim() : !!text?.filled && !missing;

  return (
    <>
      {form && (
        <TablesCard
          detail={detail}
          year={year}
          form={form}
          rule={rule}
          disabled={na || readOnly || !saver}
          onChange={(f, r) => {
            setForm(f);
            setRule(r);
            edit({ form: f, rule: r });
          }}
        />
      )}
      <SectionCard
        title="실적 서술"
        action={
          <>
            {detail.last_year !== null && !readOnly && (
              <button
                type="button"
                disabled={busy || !saver}
                className={plain}
                onClick={() => {
                  if ((text?.filled || reason.trim()) && !window.confirm(`지금 쓴 내용이 ${detail.last_year}년 내용으로 바뀝니다. 불러올까요?`)) return;
                  void act(async () => {
                    if (!(await saver!.flush())) return;
                    await copyLastYear(detail.code, saver!.currentVersion);
                    onReplaced();
                  });
                }}
              >
                지난 연도({detail.last_year}) 내용 불러오기
              </button>
            )}
            <button type="button" aria-expanded={ai} onClick={() => setAi(!ai)} className={`${plain} border-dashed`}>
              ✨ AI 초안 만들기 (준비 중)
            </button>
          </>
        }
      >
        {ai && (
          <div className="mb-3 rounded-lg bg-blue-lt px-4 py-3 text-[12.5px] font-medium leading-[1.7] text-slate-700">
            <b>AI 초안은 보안 검토가 끝난 뒤에 쓸 수 있습니다.</b> 열리면 이렇게 동작합니다.
            <ul className="mt-1 list-disc pl-5">
              <li>
                이 지표에서 <b>&quot;AI 참고 허용&quot;</b>을 켠 파일과 집계값만 AI에 보냅니다(현재 {aiFiles}개). 학생
                개인정보는 보내지 않습니다.
              </li>
              <li>보내기 전에 전송 내용을 미리 보여 주고 확인을 받습니다.</li>
              <li>초안의 문장마다 근거 파일과 위치를 표시하고, 근거가 없으면 &quot;자료 부족&quot;으로 표시합니다.</li>
              <li>
                초안은 아래 편집기에 들어오고, 담당자가 고치고 &quot;완료로 표시&quot;를 눌러야 보고서에 반영됩니다.
              </li>
            </ul>
          </div>
        )}

        <QualEditor
          doc={detail.doc}
          disabled={na || readOnly}
          onReady={start}
          onChange={(w) => {
            setText(w);
            edit({}, w);
          }}
          onBlur={() => void saver?.flush()}
        />

        <div className="mt-2 flex flex-wrap items-center gap-3 text-[12px] font-medium text-slate-500">
          <span>{text?.chars ?? 0}자</span>
          <span role="status" className="flex-1 text-right">
            {readOnly
              ? "마감되어 읽기 전용입니다"
              : status.phase === "failed"
                ? "저장되지 않았습니다"
                : status.phase === "saving"
                  ? "저장하는 중…"
                  : waiting
                    ? "저장 전"
                    : stored.updated_at
                      ? `자동 저장됨 · ${clock(stored.updated_at)}${stored.updated_by ? ` · ${stored.updated_by}` : ""}`
                      : "입력하면 자동 저장됩니다"}
          </span>
          {!readOnly && (
            <button
              type="button"
              className={plain}
              disabled={!saver || !waiting || status.phase === "saving" || status.stopped}
              onClick={() => void saver?.flush()}
            >
              저장
            </button>
          )}
        </div>
        {(status.error || error) && (
          <Notice tone="danger">
            {status.error ?? error}
            {status.stopped && (
              <button type="button" onClick={onReplaced} className="ml-2 font-bold underline">
                새로 고침
              </button>
            )}
          </Notice>
        )}
        <p className={`mt-2 ${hint}`}>
          표 안에 커서를 두면 행·열 버튼이 켜집니다. 글꼴과 글자 크기는 보고서를 만들 때 규격대로 자동 적용됩니다.
          엑셀·워드·한글에서 복사한 표를 붙여넣을 수 있습니다(글꼴과 색은 정리되고 표와 글만 남습니다). 그림은 위
          &quot;그림&quot; 버튼으로 넣습니다(PNG·JPG, 5MB까지). 그림 안에 학생 개인정보가 보이지 않는지 확인하세요. 그림을
          지우려면 그림을 누르고 Backspace를 누르세요. 편람은 불필요한 그림과 표는 지양하라고 합니다.
        </p>

        <div className="mt-3 rounded-lg bg-slate-100 px-3.5 py-2.5">
          <label className="flex items-center gap-2 text-[12.5px] font-semibold text-slate-700">
            <input
              type="checkbox"
              checked={na}
              disabled={readOnly || !saver}
              onChange={(e) => {
                setNa(e.target.checked);
                edit({ not_applicable: e.target.checked });
              }}
            />
            이 지표는 해당사항이 없습니다
          </label>
          {na && (
            <>
              <input
                type="text"
                aria-label="사유"
                placeholder="사유를 입력하세요(필수)"
                value={reason}
                maxLength={2000}
                disabled={readOnly}
                onChange={(e) => {
                  setReason(e.target.value);
                  edit({ na_reason: e.target.value });
                }}
                onBlur={() => void saver?.flush()}
                className="mt-2 w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-[12.5px]"
              />
              {!reason.trim() ? (
                <div className="mt-2 rounded-md bg-amber-lt px-3 py-1.5 text-[11.5px] font-medium text-amber-ink">
                  사유가 있어야 &quot;해당없음&quot;으로 인정됩니다.
                </div>
              ) : (
                !done && <div className={`mt-1.5 ${hint}`}>사유를 확인했으면 아래 &quot;완료로 표시&quot;를 누르세요.</div>
              )}
            </>
          )}
        </div>

        {missing > 0 && !readOnly && (
          <div className="mt-3 rounded-md bg-amber-lt px-3 py-1.5 text-[12px] font-bold text-amber-ink">
            별첨1 표에 비어 있는 곳이 {missing}군데 있습니다
          </div>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <span className={`flex-1 ${hint}`}>
            완료로 표시해도 언제든 다시 고칠 수 있습니다. 내용을 고치면 완료 표시가 풀립니다.
          </span>
          <button
            type="button"
            disabled={busy || readOnly || !saver || status.stopped || (!done && !mayFinish)}
            onClick={() => void act(() => saver!.mark(!done))}
            className="rounded-md bg-blue px-4 py-2 text-[12.5px] font-bold text-white hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {done ? "완료 취소" : "완료로 표시"}
          </button>
        </div>
      </SectionCard>
    </>
  );
}
