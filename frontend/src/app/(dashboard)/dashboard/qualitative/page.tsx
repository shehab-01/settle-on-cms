"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { LoadState, schoolLine, useSchool } from "@/components/ieqas/indicator-shell";
import { BundleCard } from "@/components/qualitative/bundle-card";
import { FilesCard } from "@/components/qualitative/files-card";
import { IndicatorPicker } from "@/components/qualitative/indicator-picker";
import { loadText } from "@/components/qualitative/saver";
import type { QualFrom } from "@/components/qualitative/state";
import { TextCard } from "@/components/qualitative/text-card";
import { TrackNote } from "@/components/qualitative/track-note";
import type { Track } from "@/lib/api/ieqas";
import { getQualitative, type QualDetail, type QualFile, type QualOverview, type QualText } from "@/lib/api/qualitative";
import { cn } from "@/lib/utils";
import { useClosedYear } from "@/stores/year-store";

/** 정성 실적 자료 (WO-33): the only place where the six 정성 지표 are written; the same for every track. */
export default function Page() {
  return (
    <React.Suspense fallback={<LoadState error={null} loading />}>
      <Qualitative />
    </React.Suspense>
  );
}

const BACK: Record<QualFrom, { href: string; label: string }> = {
  verdict: { href: "/dashboard/indicators", label: "← 종합 판정으로 돌아가기" },
  report: { href: "/dashboard/report", label: "← 보고서 생성으로 돌아가기" },
};
const TABS = [
  { key: "input", label: "입력" },
  { key: "bundle", label: "별첨2 묶기 미리보기" },
] as const;

const failed = (e: unknown) => (e instanceof Error ? e.message : "불러오지 못했습니다.");

function Qualitative() {
  const [config] = useSchool();
  const params = useSearchParams();
  const from = params.get("from");
  const back = from === "verdict" || from === "report" ? BACK[from] : null;
  const track = params.get("track") ?? "new"; // of the screen it was opened from
  const [all, setAll] = React.useState<QualOverview | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [tab, setTab] = React.useState<(typeof TABS)[number]["key"]>("input");
  const flush = React.useRef<() => Promise<boolean>>(async () => true);

  const reload = React.useCallback(() => {
    getQualitative()
      .then(setAll)
      .catch((e) => setError(failed(e)));
  }, []);
  React.useEffect(reload, [reload]);
  const register = React.useCallback((f: () => Promise<boolean>) => {
    flush.current = f;
  }, []);

  const asked = params.get("code");
  const code = all?.indicators.find((i) => i.code === asked)?.code ?? all?.indicators[0].code;

  /** Leave the text only when it is saved: what could not be saved stays on the screen. */
  async function leave(next: () => void) {
    if ((await flush.current()) || window.confirm("저장하지 못한 내용이 있습니다. 버리고 이동할까요?")) {
      flush.current = async () => true;
      next();
    }
  }
  const pick = (next: string) =>
    leave(() => window.history.replaceState(null, "", `?code=${next}${from ? `&from=${from}&track=${track}` : ""}`));

  return (
    <>
      {back && (
        <Link
          href={`${back.href}?track=${encodeURIComponent(track)}`}
          className="mb-3 inline-block rounded-md border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-bold text-slate-600 hover:text-blue"
        >
          {back.label}
        </Link>
      )}
      <PageHeader title="정성 실적 자료" subtitle={schoolLine(config)} breadcrumb={["보고서", "정성 실적 자료"]} />
      <LoadState error={error} loading={!all && !error} />
      {all && code && (
        <div className="pb-16">
          <Progress settled={all.settled} total={all.total} />
          {config && <TrackNote track={config.track as Track} />}
          <div role="tablist" className="mb-4 flex gap-1 border-b border-slate-200">
            {TABS.map((t) => (
              <button
                key={t.key}
                type="button"
                role="tab"
                aria-selected={tab === t.key}
                onClick={() =>
                  void leave(() => {
                    setTab(t.key);
                    reload();
                  })
                }
                className={cn(
                  "-mb-px border-b-2 px-4 py-2 text-[12.5px] font-bold",
                  tab === t.key ? "border-blue text-blue" : "border-transparent text-slate-500 hover:text-blue",
                )}
              >
                {t.label}
              </button>
            ))}
          </div>
          {tab === "bundle" ? (
            <BundleCard proofs={all.proofs} />
          ) : (
            <Indicator
              key={code}
              code={code}
              year={all.year}
              picker={<IndicatorPicker indicators={all.indicators} code={code} onPick={(c) => void pick(c)} />}
              onChanged={reload}
              register={register}
            />
          )}
        </div>
      )}
    </>
  );
}

function Progress({ settled, total }: { settled: number; total: number }) {
  return (
    <SectionCard className="mb-4 py-3">
      <div className="text-[12.5px] font-bold text-slate-600">
        {settled} / {total} 완료
      </div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full bg-green transition-[width]" style={{ width: `${(settled / total) * 100}%` }} />
      </div>
    </SectionCard>
  );
}

const GUIDE = [
  "개조식으로 씁니다. 분량 제한은 없습니다.",
  '증빙을 본문에서 인용할 때는 증빙 자료의 쪽수를 적습니다. 아래 파일마다 "보고서에 적을 쪽수"를 입력해 두세요.',
  '해당 사항이 없으면 비워 두지 말고 "해당사항 없음"과 사유를 적어야 합니다.',
];

function Indicator({
  code,
  year,
  picker,
  onChanged,
  register,
}: {
  code: string;
  year: number;
  picker: React.ReactNode;
  /** something the overview shows may be different now */
  onChanged: () => void;
  register: (flush: () => Promise<boolean>) => void;
}) {
  const readOnly = useClosedYear() !== null;
  const [detail, setDetail] = React.useState<QualDetail | null>(null);
  const [files, setFiles] = React.useState<QualFile[]>([]);
  const [loads, setLoads] = React.useState(0); // each one starts the text anew
  const [error, setError] = React.useState<string | null>(null);
  const state = React.useRef<QualText["state"] | null>(null);

  React.useEffect(() => {
    let gone = false;
    loadText(code)
      .then((d) => {
        if (gone) return;
        state.current = d.state;
        setFiles(d.files);
        setDetail(d);
      })
      .catch((e) => !gone && setError(failed(e)));
    return () => {
      gone = true;
    };
  }, [code, loads]);

  return (
    <div className="flex flex-col gap-4">
      <SectionCard title="정성 지표 선택">
        {picker}
        <details open className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5">
          <summary className="cursor-pointer text-[12.5px] font-bold text-slate-700">작성할 때 알아둘 것</summary>
          <ul className="mt-2 list-disc pl-5 text-[12.5px] font-medium leading-[1.8] text-slate-700">
            {GUIDE.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
          {detail && <FormGuide detail={detail} />}
        </details>
      </SectionCard>
      <LoadState error={error} loading={!detail && !error} />
      {detail && (
        <>
          <TextCard
            key={`${detail.code}-${loads}-${detail.version}`}
            detail={detail}
            year={year}
            aiFiles={files.filter((f) => f.ai_allowed).length}
            readOnly={readOnly}
            register={register}
            onSaved={(t) => {
              if (t.state !== state.current || t.not_applicable) onChanged();
              state.current = t.state;
            }}
            onReplaced={() => {
              setLoads((n) => n + 1);
              onChanged();
            }}
          />
          <FilesCard
            code={code}
            files={files}
            readOnly={readOnly}
            onChange={(change) => {
              setFiles(change);
              onChanged();
            }}
          />
        </>
      )}
    </div>
  );
}

/** 서식1's own words for this 지표. */
function FormGuide({ detail }: { detail: QualDetail }) {
  return (
    <details className="mt-2 border-t border-slate-200 pt-2">
      <summary className="cursor-pointer text-[12.5px] font-bold text-blue">서식1 작성방법 원문 보기</summary>
      {detail.sections.map((s) => (
        <div key={s.title} className="mt-3 text-[12px] font-medium leading-[1.8] text-slate-600">
          <div className="font-bold text-slate-800">{s.title}</div>
          {s.note && <div>{s.note}</div>}
          {s.tables.length > 0 && <div>서식에 있는 표: {s.tables.join(", ")}</div>}
          {s.how.map((line) => (
            <div key={line}>{line}</div>
          ))}
        </div>
      ))}
    </details>
  );
}
