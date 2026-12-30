"use client";

import * as React from "react";

import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { Pill, type PillTone } from "@/components/common/pill";
import { YearEditable } from "@/components/common/year-editable";
import { SectionCard } from "@/components/common/section-card";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { DraftPanel } from "@/components/settings/draft-panel";
import {
  DETAIL_HREF,
  formCode,
  fmtRatio,
  marginText,
  TRACK_LABEL,
  VERDICT_TONE,
  verdictSummary,
} from "@/components/ieqas/format";
import { LoadState, schoolLine, useSchool } from "@/components/ieqas/indicator-shell";
import { ReportLink } from "@/components/ieqas/report-link";
import { TrackTabs, useTrack } from "@/components/ieqas/track-tabs";
import { indicatorOf, itemOf, Judgment, pct, ROW_LABEL, video30Value } from "@/components/ieqas/verdict-parts";
import { qualHref, QualPill, useQualitative } from "@/components/qualitative/state";
import { VerdictHistory } from "@/components/ieqas/verdict-history";
import {
  getDisclosureCompare,
  getMissing,
  getVerdict,
  type IndicatorKey,
  type Track,
  type Verdict,
  type VerdictArea,
  type VerdictItem,
} from "@/lib/api/ieqas";
import type { QualOverview } from "@/lib/api/qualitative";
import { updateTenantConfig } from "@/lib/api/tenant";
import { cn } from "@/lib/utils";
import { useDraftYear } from "@/stores/year-store";

/** 트랙별 종합 판정 (WO-11, wireframe screens 1–3): the school's own track, and the other two as previews. */
export default function Page() {
  return (
    <React.Suspense fallback={<LoadState error={null} loading />}>
      <Verdicts />
    </React.Suspense>
  );
}

function Verdicts() {
  const [config, reloadConfig] = useSchool();
  const draft = useDraftYear();
  const track = useTrack(config);
  const { own, shown } = track;
  const [verdicts, setVerdicts] = React.useState<Partial<Record<Track, Verdict>>>({});
  const [error, setError] = React.useState<string | null>(null);
  const [missing, setMissing] = React.useState<number | null>(null);
  const [mismatch, setMismatch] = React.useState<number | null>(null);

  const load = React.useCallback((t: Track) => {
    setError(null);
    getVerdict(t)
      .then((v) => setVerdicts((cur) => ({ ...cur, [t]: v })))
      .catch((e) => setError(e instanceof Error ? e.message : "불러오지 못했습니다."));
  }, []);

  React.useEffect(() => {
    if (shown && !verdicts[shown]) load(shown);
  }, [shown, verdicts, load]);

  React.useEffect(() => {
    getMissing()
      .then((m) => setMissing(m.count))
      .catch(() => setMissing(null));
    getDisclosureCompare()
      .then((c) => setMismatch(Object.values(c).filter((x) => x.status === "mismatch").length))
      .catch(() => setMismatch(null));
  }, []);

  const verdict = shown ? verdicts[shown] : undefined;
  const reviewMismatch = (verdict?.indicators ?? []).reduce(
    (n, i) => n + [i.before, i.after].filter((s) => s?.review?.match === false).length,
    0,
  );

  function refresh() {
    if (shown) {
      setVerdicts((cur) => ({ [shown]: cur[shown] })); // it stays on the screen until the new one is there
      load(shown);
    }
    reloadConfig();
  }

  return (
    <>
      <PageHeader
        title={`트랙별 종합 판정${shown ? ` · ${TRACK_LABEL[shown]}` : ""}`}
        subtitle={schoolLine(config)}
        breadcrumb={["인증관리", "트랙별 종합 판정"]}
      />

      <TrackTabs {...track}>
        신청 트랙은{" "}
        <Link href="/dashboard/settings" className="font-semibold text-blue hover:underline">
          대학 기준 설정
        </Link>
        에서 정하며, 다른 트랙은 미리보기입니다.
      </TrackTabs>

      {draft !== null && (
        <SectionCard title="초안을 진행 중으로 올리기" className="mb-4">
          <DraftPanel year={draft} />
        </SectionCard>
      )}

      <VerdictHistory ready={(own && verdicts[own]) || error} />

      <LoadState error={error} loading={!verdict && !error} />

      {verdict && (
        <>
          {verdict.preview && (
            <Notice tone="info" className="mb-3 mt-0">
              미리보기: 이 학교가 {TRACK_LABEL[verdict.track]} 트랙이라면 받을 판정입니다. 저장되지 않습니다.
            </Notice>
          )}
          {verdict.track !== "new" && <VerdictBanner verdict={verdict} />}

          {verdict.track === "monitoring" && (
            <Monitoring
              verdict={verdict}
              progress={{ missing, mismatch, reviewMismatch }}
            />
          )}
          {verdict.track === "survey" && (
            <Survey verdict={verdict} missing={missing} preview={!!verdict.preview} onSaved={refresh} />
          )}
          {verdict.track === "new" && <NewTrack verdict={verdict} />}

          {verdict.detail.warnings.length > 0 && (
            <Notice tone="warn">
              {verdict.detail.warnings.map((w) => (
                <div key={w}>{w}</div>
              ))}
            </Notice>
          )}

          <ReportLink key={verdict.track} track={verdict.track} version={verdict} />
        </>
      )}
    </>
  );
}

function VerdictBanner({ verdict, qual }: { verdict: Verdict; qual?: QualOverview | null }) {
  const d = verdict.detail;
  const summary = verdictSummary(verdict);
  const written = qual ? `정성 실적 ${qual.settled} / ${qual.total}` : null;
  const held = verdict.verdict === "on_hold" && written; // one pill for both (WO-34, 3)
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-5 py-4">
      <div className="text-[12.5px] font-semibold text-slate-600">{summary}</div>
      <div className="flex flex-wrap items-center gap-2">
        <Pill tone={VERDICT_TONE[verdict.verdict]} className="px-3 py-1 text-[12.5px]">
          {held ? `판정 보류: ${written} · 위원회 심의` : d.label}
        </Pill>
        {written && !held && (
          <Pill tone="blue" className="px-3 py-1 text-[12.5px]">
            {written}
          </Pill>
        )}
      </div>
    </div>
  );
}

function BasicCard({ verdict, title, note }: { verdict: Verdict; title: string; note: React.ReactNode }) {
  const ind = indicatorOf(verdict, "illegal_stay");
  const stage = ind?.after;
  const value = stage?.ratio !== null && stage?.ratio !== undefined ? `${fmtRatio(stage.ratio)}%` : "—";
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-2 flex items-center justify-between">
        <span className="text-[13px] font-bold text-slate-800">{title}</span>
        <Pill tone="slate">참고용</Pill>
      </div>
      <div className="text-[24px] font-extrabold tabular-nums text-slate-900">{value}</div>
      <div className="mt-1 text-[11px] font-medium leading-[1.6] text-slate-500">{note}</div>
      <Link href="/dashboard/illegal-stay" className="mt-2 inline-block text-[11.5px] font-semibold text-blue hover:underline">
        상세 ›
      </Link>
    </div>
  );
}

function ProgressCard({ entries }: { entries: { label: string; value: React.ReactNode; warn?: boolean }[] }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-3 text-[13px] font-bold text-slate-800">진행 현황</div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {entries.map((e) => (
          <div key={e.label} className="rounded-lg bg-slate-50 px-3 py-2">
            <div className="text-[10.5px] font-bold text-slate-400">{e.label}</div>
            <div className={cn("text-[16px] font-extrabold tabular-nums", e.warn ? "text-orange" : "text-slate-800")}>
              {e.value}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

const n = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v}건`);

function Monitoring({
  verdict,
  progress,
}: {
  verdict: Verdict;
  progress: { missing: number | null; mismatch: number | null; reviewMismatch: number };
}) {
  const d = verdict.detail;
  const keys: IndicatorKey[] = ["dropout", "tuition", "law_edu", "lang_new", "lang_enrolled"];
  return (
    <>
      <div className="mb-4 grid grid-cols-1 gap-3 lg:grid-cols-[1fr_2fr]">
        <BasicCard verdict={verdict} title="기본요건: 불법체류율" note="법무부 산정 · 대학은 제출하지 않음" />
        <ProgressCard
          entries={[
            { label: "핵심 충족", value: `${d.counts.good} / ${d.counts.of}` },
            { label: "공시 불일치", value: n(progress.mismatch), warn: !!progress.mismatch },
            { label: "소명 증빙 필요", value: n(d.claims.pending), warn: !!d.claims.pending },
            { label: "미입력", value: n(progress.missing), warn: !!progress.missing },
            { label: "검토 값 불일치", value: n(progress.reviewMismatch), warn: progress.reviewMismatch > 0 },
          ]}
        />
      </div>
      <IndicatorTable
        title="핵심 지표 4개 (모니터링 양식 핵심1~핵심4)"
        verdict={verdict}
        keys={keys}
        columns="stages"
        footnote="언어능력은 신입·재학 둘 다 40% 이상이어야 충족입니다. 소명 후 값은 자체평가 인정 상한 10%p 안에서만 반영됩니다. 판정 표시는 충족·미충족과 여유폭이며 점수는 쓰지 않습니다."
      />
    </>
  );
}

function IndicatorTable({
  title,
  verdict,
  keys,
  columns,
  footnote,
  extra,
}: {
  title: string;
  verdict: Verdict;
  keys: IndicatorKey[];
  columns: "stages" | "value";
  footnote?: string;
  extra?: (key: IndicatorKey) => React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-3 text-[13px] font-bold text-slate-800">{title}</div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-max border-collapse text-[12px]">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-3 py-2 text-left font-bold">지표</th>
              <th className="px-3 py-2 text-left font-bold">양식</th>
              {columns === "stages" ? (
                <>
                  <th className="px-3 py-2 text-right font-bold">소명 전</th>
                  <th className="px-3 py-2 text-right font-bold">소명 후</th>
                  <th className="px-3 py-2 text-left font-bold">기준</th>
                </>
              ) : (
                <>
                  <th className="px-3 py-2 text-right font-bold">값</th>
                  <th className="px-3 py-2 text-left font-bold">부실 기준</th>
                </>
              )}
              <th className="px-3 py-2 text-left font-bold">판정</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {keys.map((key) => {
              const item = itemOf(verdict, key);
              const ind = indicatorOf(verdict, key);
              const margin = marginText(ind?.after);
              const href = DETAIL_HREF[key];
              return (
                <tr key={key} className="border-t border-slate-100">
                  <td className="px-3 py-2 font-semibold text-slate-800">{ROW_LABEL[key] ?? key}</td>
                  <td className="px-3 py-2 text-slate-500">{formCode(key, verdict.track)}</td>
                  {columns === "stages" ? (
                    <>
                      <td className="px-3 py-2 text-right tabular-nums text-slate-700">{pct(ind?.before?.ratio)}</td>
                      <td className="px-3 py-2 text-right font-bold tabular-nums text-slate-900">
                        {pct(ind?.after?.ratio)}
                      </td>
                    </>
                  ) : (
                    <td className="px-3 py-2 text-right font-bold tabular-nums text-slate-900">
                      {key === "video30" ? video30Value(item) : pct(ind?.after?.ratio)}
                    </td>
                  )}
                  <td className="px-3 py-2 text-slate-500">{item?.threshold ?? ind?.after?.threshold ?? "—"}</td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-2">
                      <Judgment item={item} ind={ind} />
                      {margin && item?.state !== "missing" && (
                        <span className="text-[11px] font-semibold text-slate-400">{margin}</span>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-2 text-right">
                    {extra?.(key) ??
                      (href && (
                        <Link href={href} className="text-[11.5px] font-semibold text-blue hover:underline">
                          상세 ›
                        </Link>
                      ))}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {footnote && <div className="mt-3 text-[11px] font-medium leading-[1.6] text-slate-500">{footnote}</div>}
    </div>
  );
}

function Survey({
  verdict,
  missing,
  preview,
  onSaved,
}: {
  verdict: Verdict;
  missing: number | null;
  preview: boolean;
  onSaved: () => void;
}) {
  const d = verdict.detail;
  const keys: IndicatorKey[] = ["tuition", "law_edu", "video30", "lang_new", "lang_enrolled"];
  return (
    <>
      <div className="mb-4 grid grid-cols-1 gap-3 lg:grid-cols-[1fr_2fr]">
        <BasicCard
          verdict={verdict}
          title="불법체류 위험 (법무부 산정)"
          note="대학 제출 대상 아님 · 4년제 기준: 20명 미만 2명 이상, 20~30명 3명 이상, 30명 이상 5% 이상이면 위험"
        />
        <ProgressCard
          entries={[
            { label: "부실", value: `${d.counts.poor} / ${d.counts.of}`, warn: d.counts.poor >= d.counts.threshold },
            { label: "미입력", value: n(missing), warn: !!missing },
            { label: "소명 증빙 필요", value: n(d.claims.pending), warn: !!d.claims.pending },
          ]}
        />
      </div>
      <IndicatorTable
        title="핵심 지표 5개 (실태조사 양식 핵심1~핵심5)"
        verdict={verdict}
        keys={keys}
        columns="value"
        extra={(key) =>
          key === "video30" ? (
            <a href="#video30" className="text-[11.5px] font-semibold text-blue hover:underline">
              입력 ›
            </a>
          ) : null
        }
        footnote="실태조사에는 중도탈락률 서식이 없습니다. 언어능력 소명의 자체평가 인정 상한은 15% 중 5%p입니다."
      />
      <YearEditable>
        <Video30Input preview={preview} onSaved={onSaved} />
      </YearEditable>
    </>
  );
}

/** 단순동영상 30% 규정 (실태조사 핵심3 · 양식 B6:C6). */
function Video30Input({ preview, onSaved }: { preview: boolean; onSaved: () => void }) {
  const [config] = useSchool();
  const [exists, setExists] = React.useState<"" | "Y" | "N">("");
  const [text, setText] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [message, setMessage] = React.useState<string | null>(null);

  const loaded = config !== null;
  React.useEffect(() => {
    // from 보고서 생성: the card was not on the page yet when the browser looked for it
    if (loaded && window.location.hash === "#video30") document.getElementById("video30")?.scrollIntoView();
  }, [loaded]);

  React.useEffect(() => {
    if (!config) return;
    setExists(config.video30_rule_exists === null ? "" : config.video30_rule_exists ? "Y" : "N");
    setText(config.video30_rule_text ?? "");
  }, [config]);

  async function save() {
    setSaving(true);
    setMessage(null);
    try {
      await updateTenantConfig({
        video30_rule_exists: exists === "" ? null : exists === "Y",
        video30_rule_text: exists === "Y" ? text : null,
      });
      setMessage("저장했습니다. 판정을 다시 계산했습니다.");
      onSaved();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "저장하지 못했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div id="video30" className="mt-4 scroll-mt-20 rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-3 text-[13px] font-bold text-slate-800">단순동영상 30% 규정 (핵심3 양식 B6:C6)</div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[180px_1fr]">
        <label className="flex flex-col gap-1 text-[11.5px] font-bold text-slate-500">
          규정 제정 여부 (Y/N)
          <select
            value={exists}
            onChange={(e) => setExists(e.target.value as "" | "Y" | "N")}
            className="h-9 rounded-md border border-slate-200 bg-amber-lt px-2 text-[13px] font-semibold text-slate-800"
          >
            <option value="">입력 없음</option>
            <option value="Y">Y</option>
            <option value="N">N</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11.5px] font-bold text-slate-500">
          규정 내용
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={3}
            maxLength={2000}
            disabled={exists !== "Y"}
            placeholder={exists === "Y" ? "예: 학칙 제40조 (원격수업 학점 제한)" : "규정이 없으면 입력하지 않음"}
            className="rounded-md border border-slate-200 bg-amber-lt px-2 py-1.5 text-[13px] font-medium text-slate-800 disabled:bg-slate-50"
          />
        </label>
      </div>
      <div className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">
        강제력 있는 규정만 인정하며 지침이나 가이드는 인정하지 않습니다. 학기 이수학점의 30% 이하, 재학 유학생의
        90% 이상 준수가 필요합니다. 규정 내용은 보고서의 제정(규정제출) 칸에 그대로 들어갑니다.
      </div>
      <div className="mt-3 flex items-center gap-3">
        <button
          type="button"
          onClick={save}
          disabled={saving || !config}
          className="rounded-md bg-blue px-3.5 py-1.5 text-[12px] font-bold text-white hover:brightness-110 disabled:opacity-50"
        >
          저장
        </button>
        {preview && (
          <span className="text-[11px] font-medium text-slate-400">
            저장하면 학교 설정에 기록됩니다 (신청 트랙이 실태조사가 아니어도).
          </span>
        )}
        {message && <span className="text-[11.5px] font-semibold text-slate-600">{message}</span>}
      </div>
    </div>
  );
}

/** Written on 정성 실적 자료; the sixth text, 졸업요건, belongs to C-2, which has numbers too. */
const QUALITATIVE = new Set(["A-1", "A-2", "B-2", "B-3", "C-3"]);
const GRADUATION = "C-2";

function subStatus(sub: VerdictArea["subs"][number]): { text: string; tone: PillTone } {
  switch (sub.state) {
    case "good":
      return { text: "충족", tone: "green" };
    case "bad":
      return { text: "미충족", tone: "red" };
    case "missing":
      return { text: "확정 불가", tone: "orange" };
    case "excluded":
      return { text: "제외 (대학원생만 재학)", tone: "slate" };
    default:
      return { text: "확정 대기", tone: "blue" };
  }
}

function areaCounts(area: VerdictArea, qual: QualOverview | null): string {
  const texts = area.subs.filter((s) => QUALITATIVE.has(s.code));
  const numbers = area.subs.length - texts.length;
  const written = texts.filter((s) => ["done", "na"].includes(qual?.indicators.find((i) => i.sub === s.code)?.state ?? ""));
  return `정량 충족 ${area.good} / ${numbers} · 정성 실적 ${qual ? written.length : "—"} / ${texts.length}`;
}

function NewTrack({ verdict }: { verdict: Verdict }) {
  const areas = verdict.detail.areas;
  const qual = useQualitative();
  const graduation = qual?.indicators.find((i) => i.sub === GRADUATION);
  const language = itemOf(verdict, "language");
  const conditions: { label: string; item?: VerdictItem; key?: IndicatorKey }[] = [
    { label: "신입 언어능력", item: itemOf(verdict, "lang_new"), key: "lang_new" },
    { label: "재학 언어능력", item: itemOf(verdict, "lang_enrolled"), key: "lang_enrolled" },
    { label: "졸업요건 언어 규정" },
  ];
  return (
    <>
      <VerdictBanner verdict={verdict} qual={qual} />
      <div className="mb-4 grid grid-cols-1 gap-3 xl:grid-cols-3">
        {areas.map((a) => {
          return (
            <div key={a.code} className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-[13px] font-bold text-slate-800">
                  {a.code} {a.name}
                </span>
                <Pill tone={a.status === "met" ? "green" : a.status === "not_met" ? "red" : "blue"}>
                  {a.status === "met" ? "2/3 충족" : a.status === "not_met" ? "2/3 미달" : "확정 대기"}
                </Pill>
              </div>
              <table className="w-full text-[11.5px]">
                <thead className="text-slate-400">
                  <tr>
                    <th className="py-1 text-left font-bold">세부 지표</th>
                    <th className="py-1 text-left font-bold">양식</th>
                    <th className="py-1 text-right font-bold">상태</th>
                  </tr>
                </thead>
                <tbody>
                  {a.subs.map((s) => {
                    if (QUALITATIVE.has(s.code)) {
                      const text = qual?.indicators.find((i) => i.sub === s.code);
                      return (
                        <tr key={s.code} className="border-t border-slate-100">
                          <td className="py-1.5 font-semibold text-slate-700">
                            <Link href={qualHref("verdict", text?.code)} className="hover:text-blue hover:underline">
                              {s.code} {s.name}
                            </Link>
                          </td>
                          <td className="py-1.5 text-slate-500">정성</td>
                          <td className="py-1.5 text-right">
                            <Link href={qualHref("verdict", text?.code)} aria-label={`${s.code} 입력하러 가기`}>
                              {text ? <QualPill of={text} /> : <Pill tone="slate">—</Pill>}
                            </Link>
                          </td>
                        </tr>
                      );
                    }
                    const st = subStatus(s);
                    return (
                      <tr key={s.code} className="border-t border-slate-100">
                        <td className="py-1.5 font-semibold text-slate-700">
                          {s.code} {s.name}
                        </td>
                        <td className="py-1.5 text-slate-500">{s.code}</td>
                        <td className="py-1.5 text-right">
                          <Pill tone={st.tone}>{st.text}</Pill>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <div className="mt-2 text-[11px] font-semibold text-slate-500">
                {areaCounts(a, qual)}
              </div>
            </div>
          );
        })}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="mb-3 text-[13px] font-bold text-slate-800">
          C-2 공인언어능력은 세 조건을 모두 충족해야 합니다
          {language && <span className="ml-2 align-middle"><Judgment item={language} /></span>}
        </div>
        <table className="w-full text-[12px]">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-3 py-2 text-left font-bold">조건</th>
              <th className="px-3 py-2 text-right font-bold">현재 값</th>
              <th className="px-3 py-2 text-left font-bold">기준</th>
              <th className="px-3 py-2 text-left font-bold">판정</th>
            </tr>
          </thead>
          <tbody>
            {conditions.map((c) => (
              <tr key={c.label} className="border-t border-slate-100">
                <td className="px-3 py-2 font-semibold text-slate-700">{c.label}</td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {c.key ? pct(indicatorOf(verdict, c.key)?.after?.ratio) : "서술 입력"}
                </td>
                <td className="px-3 py-2 text-slate-500">{c.item?.threshold ?? "규정 있음"}</td>
                <td className="px-3 py-2">
                  {c.item ? (
                    <Judgment item={c.item} ind={c.key ? indicatorOf(verdict, c.key) : undefined} />
                  ) : (
                    <span className="flex flex-wrap items-center gap-2">
                      {graduation && <QualPill of={graduation} />}
                      <Link href={qualHref("verdict", graduation?.code)} className="font-semibold text-blue hover:underline">
                        입력하러 가기
                      </Link>
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="mt-3 flex gap-4 text-[11.5px] font-semibold">
          <Link href="/dashboard/tuition" className="text-blue hover:underline">
            정량지표 상세 보기 ›
          </Link>
        </div>
        <div className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">
          졸업요건 서술은 신규인증 보고서 Ⅲ-2 공인 언어능력(공통)에 들어갑니다. 정성 실적은 판정에 직접 반영되지 않고
          위원회 심의 자료가 됩니다.
        </div>
      </div>
    </>
  );
}
