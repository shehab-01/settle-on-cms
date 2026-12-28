"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { checkYear, type YearCheck, type YearCheckItem } from "@/lib/api/tenant";
import { cn } from "@/lib/utils";

export const message = (e: unknown, fallback: string) => (e instanceof Error ? e.message : fallback);

/** The 점검 of a year (WO-R2) and the ticks its warnings need, for 마감 and for 진행 중으로 올리기. */
export function useYearCheck(year: number) {
  const [found, setFound] = React.useState<YearCheck | null>(null);
  const [ticked, setTicked] = React.useState<Record<string, boolean>>({});
  const [error, setError] = React.useState<string | null>(null);

  const check = React.useCallback(() => {
    setError(null);
    setFound(null);
    setTicked({});
    checkYear(year)
      .then(setFound)
      .catch((e) => setError(message(e, "점검하지 못했습니다.")));
  }, [year]);
  React.useEffect(check, [check]);

  const required = (found?.items ?? []).filter((i) => i.level === "required");
  const warnings = (found?.items ?? []).filter((i) => i.level === "warning" && i.count > 0);
  return {
    found,
    error,
    check,
    warnings,
    items: [...required, ...warnings],
    open: required.reduce((n, i) => n + i.count, 0),
    ticked,
    tick: (key: string, on: boolean) => setTicked((t) => ({ ...t, [key]: on })),
    /** every required item is at 0 and every warning is ticked */
    passed: !!found?.ready && warnings.every((w) => ticked[w.key]),
  };
}

export type YearChecking = ReturnType<typeof useYearCheck>;

export function CheckList({
  checking,
  action,
  disabled,
  extra,
}: {
  checking: YearChecking;
  /** what the open items stand in the way of: "마감할", "진행 중으로 올릴" */
  action: string;
  disabled?: boolean;
  /** an item's own way to settle it, in place of the link */
  extra?: (item: YearCheckItem) => React.ReactNode;
}) {
  const { found, error, check, items, open } = checking;
  return (
    <>
      {!found ? (
        <p className="text-[11.5px] font-medium text-slate-400">{error ?? "점검하는 중…"}</p>
      ) : (
        <>
          <p className={cn("text-[11.5px] font-semibold", found.ready ? "text-green" : "text-red")}>
            {found.ready
              ? "꼭 해결해야 하는 항목이 없습니다."
              : `해결 필요 ${open.toLocaleString("ko-KR")}건: 0건이 되어야 ${action} 수 있습니다.`}
          </p>
          <ul className="mt-1">
            {items.map((i) => (
              <CheckRow key={i.key} item={i} extra={extra?.(i)} />
            ))}
          </ul>
        </>
      )}
      <button
        type="button"
        onClick={check}
        disabled={disabled}
        className="mt-1 text-[11.5px] font-bold text-slate-500 underline underline-offset-2 hover:text-blue"
      >
        다시 점검
      </button>
    </>
  );
}

const linkClass = "text-[11.5px] font-semibold text-blue hover:underline";

export function CheckRow({ item, extra }: { item: YearCheckItem; extra?: React.ReactNode }) {
  const left = item.count > 0;
  const parts = item.parts.length > 1 ? item.parts : [];
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-0.5 py-1 text-[12px]">
      <Pill tone={!left ? "green" : item.level === "required" ? "red" : "amber"}>
        {left ? `${item.count.toLocaleString("ko-KR")}${item.unit}` : "0"}
      </Pill>
      <span className="font-semibold text-slate-700">{item.label}</span>
      {left &&
        (extra ??
          (parts.length ? (
            parts.map((p) => (
              <Link key={p.label} href={p.href} className={linkClass}>
                {p.label} {p.count} ›
              </Link>
            ))
          ) : (
            <Link href={item.href} className={linkClass}>
              {item.parts[0]?.label ?? "바로 가기"} ›
            </Link>
          )))}
    </li>
  );
}

/** The tick each open warning needs before the ``action``. */
export function WarningTicks({ checking, action, disabled }: { checking: YearChecking; action: string; disabled: boolean }) {
  return checking.warnings.map((w) => (
    <Tick key={w.key} checked={!!checking.ticked[w.key]} disabled={disabled} onChange={(on) => checking.tick(w.key, on)}>
      {w.label} {w.count}
      {w.unit} ({w.parts.map((p) => p.label).join(", ")})인 채로 {action}
    </Tick>
  ));
}

export function Tick({
  checked,
  disabled,
  onChange,
  children,
}: {
  checked: boolean;
  disabled: boolean;
  onChange: (on: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-2 text-[12px] font-semibold text-slate-700">
      <input type="checkbox" className="mt-0.5" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span>{children}</span>
    </label>
  );
}
