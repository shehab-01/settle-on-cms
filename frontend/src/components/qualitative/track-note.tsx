"use client";

import * as React from "react";

import { TRACK_LABEL } from "@/components/ieqas/format";
import type { Track } from "@/lib/api/ieqas";
import { cn } from "@/lib/utils";

/** What the page is for on the school's track (the work order's words). */
const NOTES: Record<Track, React.ReactNode> = {
  new: (
    <>
      이 서술은 <b>신규인증 보고서의 정성 섹션</b>에 그대로 들어가고, 올린 증빙은 <b>별첨2</b>로 묶입니다. 우수사례
      보고서를 쓸 때 참고 자료로도 쓰입니다.
    </>
  ),
  monitoring: (
    <>
      모니터링 보고서에는 정성 입력 항목이 없습니다. 여기에 적은 내용은 <b>우수사례 보고서 작성 참고</b>로만 씁니다.
      쓰지 않아도 제출에는 지장이 없습니다.
    </>
  ),
  survey: (
    <>
      실태조사에는 정성 보고서가 없습니다. 우수사례 보고서는 <b>필요할 때 자율로 제출</b>할 수 있습니다. 이 화면은 쓰지
      않아도 됩니다.
    </>
  ),
};

const TRACKS: Track[] = ["new", "monitoring", "survey"];

/** [what, then for each track its text; ``*`` in front: the track uses it] */
const USES: [string, string, string, string][] = [
  ["실적 서술", "*보고서 정성 섹션에 삽입", "*우수사례 작성 참고", "해당 없음"],
  ["증빙 파일", "*별첨2 압축 파일에 포함", "모니터링 증빙은 별도 화면", "실태조사 증빙은 별도 화면"],
  ["우수사례 보고서", "*필수 제출 · 표지와 근거 자료 제공", "*필수 제출 · 표지와 근거 자료 제공", "자율 제출(필요할 때만)"],
];

export function TrackNote({ track }: { track: Track }) {
  const [more, setMore] = React.useState(false);
  return (
    <div
      className={cn(
        "mb-4 rounded-lg border border-slate-200 px-4 py-3 text-[12.5px] font-medium leading-[1.7] text-slate-700",
        track === "survey" ? "bg-slate-100" : "bg-blue-lt",
      )}
    >
      {NOTES[track]}{" "}
      <button type="button" aria-expanded={more} onClick={() => setMore(!more)} className="whitespace-nowrap font-bold text-blue hover:underline">
        더 알아보기 {more ? "▲" : "▼"}
      </button>
      {more && (
        <div className="mt-3">
          <b>이 화면의 자료가 쓰이는 곳</b>
          <p className="mb-2 text-[11.5px] text-slate-500">선택한 트랙({TRACK_LABEL[track]})에 해당하는 칸이 초록색입니다.</p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] border-collapse bg-white text-[12px]">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="border border-slate-200 px-3 py-2" />
                  {TRACKS.map((t) => (
                    <th key={t} className="border border-slate-200 px-3 py-2 text-left font-bold">{TRACK_LABEL[t]}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {USES.map(([what, ...texts]) => (
                  <tr key={what}>
                    <th className="border border-slate-200 px-3 py-2 text-left font-bold text-slate-700">{what}</th>
                    {texts.map((text, i) => (
                      <td
                        key={TRACKS[i]}
                        className={cn("border border-slate-200 px-3 py-2", text.startsWith("*") && TRACKS[i] === track && "bg-green-md")}
                      >
                        {text.replace("*", "")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[11.5px] text-slate-500">
            AI 초안 생성은 보안 검토 후에 붙입니다. 학생 개인정보는 AI로 보내지 않는 것이 제품 원칙입니다.
          </p>
        </div>
      )}
    </div>
  );
}
