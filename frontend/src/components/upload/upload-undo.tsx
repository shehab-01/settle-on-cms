"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { getUndoPreview, undoUpload, type UndoPreview } from "@/lib/api/upload";

/** "이 업로드 취소" on the last upload (WO-U5): shows what would change, then puts the data back. */
export function UploadUndo({ onUndone }: { onUndone: () => void }) {
  const [open, setOpen] = React.useState(false);
  const [preview, setPreview] = React.useState<UndoPreview | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [working, setWorking] = React.useState(false);

  async function start() {
    setOpen(true);
    setPreview(null);
    setError(null);
    try {
      setPreview(await getUndoPreview());
    } catch (e) {
      setError(e instanceof Error ? e.message : "불러오지 못했습니다.");
    }
  }

  async function confirm() {
    if (!preview) return;
    setWorking(true);
    setError(null);
    try {
      const done = await undoUpload(preview.batch_id);
      if (done.ieqas?.ok === false) {
        setError(`되돌렸지만 다시 계산하지 못했습니다: ${done.ieqas.error ?? ""}`);
        setPreview(null);
        return;
      }
      setOpen(false);
      onUndone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "되돌리지 못했습니다.");
    } finally {
      setWorking(false);
    }
  }

  function close(next: boolean) {
    if (working) return;
    setOpen(next);
    if (!next && error) onUndone(); // the history may have changed since it was read
  }

  const more = preview ? preview.hidden.claims + preview.hidden.supplements : 0;
  return (
    <>
      <button
        type="button"
        onClick={start}
        className="whitespace-nowrap rounded-[7px] border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-bold text-slate-600 hover:border-red hover:text-red"
      >
        이 업로드 취소
      </button>
      <Dialog open={open} onOpenChange={close}>
        <DialogContent className="sm:max-w-[520px]">
          <DialogHeader>
            <DialogTitle>업로드를 취소하고 직전 상태로 되돌릴까요?</DialogTitle>
          </DialogHeader>
          {!preview && !error && <div className="py-4 text-xs font-semibold text-slate-400">확인하는 중…</div>}
          {preview && (
            <div className="space-y-3 text-[12px] leading-[1.7] text-slate-700">
              <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
                <div>
                  <span className="font-bold">취소할 업로드</span> {preview.file_name || "파일 이름 없음"} · {preview.datetime}
                </div>
                {preview.previous && (
                  <div>
                    <span className="font-bold">돌아갈 자료</span> {preview.previous.file_name || "파일 이름 없음"} · {preview.previous.datetime}
                  </div>
                )}
              </div>
              <div className="font-bold">{preview.summary}</div>
              {preview.lines.length > 0 && (
                <ul className="list-disc space-y-1 pl-4">
                  {preview.lines.map((l) => (
                    <li key={l}>{l}</li>
                  ))}
                </ul>
              )}
              {preview.hidden.student_nos.length > 0 && (
                <div className="text-[11px] text-slate-500">
                  대상 아님이 되는 학번: {preview.hidden.student_nos.join(", ")}
                  {more > preview.hidden.student_nos.length && ` (입력 ${more}건)`}
                </div>
              )}
              <div className="text-[11px] text-slate-500">가장 최근 업로드 1건만 취소할 수 있고, 취소한 것을 다시 되살리려면 파일을 다시 올려야 합니다.</div>
            </div>
          )}
          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-[11.5px] font-semibold text-red-600">{error}</div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => close(false)} disabled={working}>
              닫기
            </Button>
            <Button variant="destructive" onClick={confirm} disabled={!preview || working}>
              {working ? "되돌리는 중…" : "업로드 취소"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
