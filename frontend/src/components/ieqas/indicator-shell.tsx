"use client";

import * as React from "react";

import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { getIndicator, type IndicatorDetail, type IndicatorKey, type Track } from "@/lib/api/ieqas";
import { getTenantConfig, updateTenantConfig, type TenantConfig } from "@/lib/api/tenant";
import { formVars, type FormKey } from "@/lib/form-style";
import { cn } from "@/lib/utils";
import { useClosedYear } from "@/stores/year-store";

import { TRACK_LABEL } from "./format";

/** The school's name, evaluation year and track for the page subtitle (wireframe: "한국대학교 · 평가연도 2026 · 모니터링"). */
export function useSchool(): [TenantConfig | null, () => void] {
  const [config, setConfig] = React.useState<TenantConfig | null>(null);
  const load = React.useCallback(() => {
    getTenantConfig()
      .then(setConfig)
      .catch(() => setConfig(null));
  }, []);
  React.useEffect(load, [load]);
  return [config, load];
}

export function schoolLine(config: TenantConfig | null): string | undefined {
  if (!config) return undefined;
  return `${config.name} · 평가연도 ${config.eval_year ?? ""} · ${TRACK_LABEL[config.track as Track] ?? config.track}`;
}

/** Load one indicator's detail; ``reload`` after a change, ``setDetail`` with a detail an action returned. */
export function useIndicator<Row = unknown>(key: IndicatorKey) {
  const [detail, setDetail] = React.useState<IndicatorDetail<Row> | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const reload = React.useCallback(() => {
    setError(null);
    getIndicator<Row>(key)
      .then(setDetail)
      .catch((e) => setError(e instanceof Error ? e.message : "불러오지 못했습니다."));
  }, [key]);
  React.useEffect(reload, [reload]);
  return { detail, setDetail, error, reload };
}

export function IndicatorHeader({
  title,
  config,
  intro,
  breadcrumb,
  right,
}: {
  title: string;
  config: TenantConfig | null;
  intro?: React.ReactNode;
  breadcrumb: string[];
  right?: React.ReactNode;
}) {
  return (
    <>
      <PageHeader title={title} subtitle={schoolLine(config)} breadcrumb={breadcrumb} right={right} />
      {intro && <div className="-mt-2 mb-4 text-[12px] font-medium leading-[1.6] text-slate-500">{intro}</div>}
    </>
  );
}

export function LoadState({ error, loading }: { error: string | null; loading: boolean }) {
  if (error) {
    return (
      <div className="rounded-md border border-red-200 bg-red-50 px-[13px] py-[10px] text-[11.5px] font-semibold text-red-600">
        {error}
      </div>
    );
  }
  if (loading) return <div className="py-10 text-center text-xs font-semibold text-slate-400">불러오는 중…</div>;
  return null;
}

/** WO-18: an indicator held at 확정 불가 lists what is missing and where to fill it in. */
export function MissingNotice({ detail }: { detail: IndicatorDetail }) {
  const missing = detail.after.detail.missing ?? detail.before.detail.missing;
  const open = [detail.before, detail.after].some((s) => s.status === "missing_input");
  if (!open) return null;
  const fields = (missing?.fields ?? []).map((f) => `${f.label} ${f.count}건`).join(", ");
  const message = detail.after.warnings.find((w) => w.includes("업로드 필요") || w.includes("입력 필요"));
  return (
    <Notice tone="warn" className="mb-4 mt-0">
      <b>확정 불가.</b>{" "}
      {missing ? (
        <>
          미입력 {missing.count}건{fields && ` (${fields})`}이 남아 판정을 확정하지 않았습니다. 값을 채우면 다시
          계산됩니다.
          {!!missing.defaulted && <> 빈칸 {missing.defaulted}건이 기본값으로 처리됨.</>}
        </>
      ) : (
        <>{message ?? "필요한 자료가 입력되지 않았습니다."}</>
      )}{" "}
      {missing ? (
        <Link href="/dashboard/supplement" className="font-bold underline">
          보완 입력
        </Link>
      ) : null}{" "}
      <Link href="/dashboard/upload" className="font-bold underline">
        엑셀 업로드
      </Link>
    </Notice>
  );
}

/** 기준일 (택 1, 필수): saved on the school's settings, so every screen uses the same option. */
export function BasisOption({
  form,
  field,
  config,
  options,
  onSaved,
  note,
}: {
  form: FormKey;
  field: "tuition_basis_option" | "law_basis_option";
  config: TenantConfig | null;
  options: { value: "option1" | "option2"; label: string; detail: string }[];
  onSaved: () => void;
  note?: React.ReactNode;
}) {
  const closed = useClosedYear() !== null;
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const current = config?.[field];

  async function choose(value: "option1" | "option2") {
    if (value === current) return;
    setSaving(true);
    setError(null);
    try {
      await updateTenantConfig({ [field]: value });
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장하지 못했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={formVars(form)} className="mb-4 rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-2.5 rounded-t-md bg-(--form-head) px-3 py-2 text-[12.5px] font-bold text-slate-800">
        □ 기준일 : 택 1 (아래 1번과 2번 중 선택할 기준일자를 클릭하세요.)
      </div>
      <div className="flex flex-col gap-1.5">
        {options.map((o) => (
          <label
            key={o.value}
            className={cn(
              "flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-[12px] font-semibold",
              current === o.value ? "border-blue bg-blue-lt/50 text-blue" : "border-slate-200 text-slate-600",
            )}
          >
            <input
              type="radio"
              name={field}
              checked={current === o.value}
              onChange={() => choose(o.value)}
              disabled={saving || closed || !config}
            />
            {o.label}
            <span className="font-medium text-slate-500">{o.detail}</span>
          </label>
        ))}
      </div>
      {note && <div className="mt-2 text-[11px] font-medium text-slate-500">{note}</div>}
      {error && <div className="mt-1 text-[11px] font-semibold text-red">{error}</div>}
    </div>
  );
}
