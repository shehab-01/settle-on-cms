"use client";

import * as React from "react";
import { Popover } from "radix-ui";

import texts from "@/data/official-text.json";
import { cn } from "@/lib/utils";

export type HelpKey = keyof typeof texts;

/** A key built at run time (e.g. a 소명 code), or undefined when the form has no text for it. */
export function helpKey(key: string): HelpKey | undefined {
  return key in texts ? (key as HelpKey) : undefined;
}

/**
 * WO-V7: an item's name with an "i"; hovering, tapping or Enter opens the official form's own text and its source.
 * The texts are in data/official-text.json, copied from the form (backend/tests/test_official_text.py checks them).
 */
export function HelpTip({ k, children, className }: { k: HelpKey | undefined; children: React.ReactNode; className?: string }) {
  const [open, setOpen] = React.useState(false);
  const timer = React.useRef<number | undefined>(undefined);
  const hovered = React.useRef(false);
  React.useEffect(() => () => window.clearTimeout(timer.current), []);
  if (!k) return <>{children}</>;
  const text = texts[k];

  function hover(e: React.PointerEvent, on: boolean) {
    if (e.pointerType !== "mouse") return; // a tap opens it by click
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(
      () => {
        hovered.current = on;
        setOpen(on);
      },
      on ? 120 : 200, // time to move from the name into the popup
    );
  }

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button
          type="button"
          onPointerEnter={(e) => hover(e, true)}
          onPointerLeave={(e) => hover(e, false)}
          onClick={(e) => {
            if (hovered.current && open) e.preventDefault(); // already open by hovering: a click keeps it open
          }}
          className={cn(
            "inline-flex cursor-help items-center gap-1 rounded text-left font-[inherit] outline-none focus-visible:ring-2 focus-visible:ring-blue-md",
            className,
          )}
        >
          <span>{children}</span>
          <span
            aria-hidden
            className="inline-flex size-[13px] shrink-0 items-center justify-center rounded-full border border-current text-[9px] font-bold leading-none opacity-60"
          >
            i
          </span>
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          side="bottom"
          align="start"
          sideOffset={4}
          collisionPadding={12}
          onOpenAutoFocus={(e) => e.preventDefault()}
          onCloseAutoFocus={(e) => e.preventDefault()}
          onPointerEnter={(e) => hover(e, true)}
          onPointerLeave={(e) => hover(e, false)}
          aria-label={text.title || undefined}
          className="z-50 max-h-[320px] w-[min(400px,calc(100vw-24px))] overflow-y-auto whitespace-normal rounded-lg border border-slate-200 bg-white p-3 text-left text-[11.5px] font-medium leading-[1.65] text-slate-700 shadow-lg"
        >
          {text.title && <div className="mb-1 font-bold text-slate-900">{text.title}</div>}
          {text.lines.map((line, i) => (
            <p key={i}>{line}</p>
          ))}
          <div className="mt-2 border-t border-slate-100 pt-1.5 text-[10px] font-semibold text-slate-400">{text.source}</div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/** WO-V10: the form's two rules on when a 중도탈락 소명값 is written, as the form words them. */
export function DropoutClaimGuide({ className }: { className?: string }) {
  return (
    <div className={cn("rounded-md border border-blue-md bg-blue-lt px-3 py-2 text-[11.5px] font-semibold leading-[1.7] text-blue", className)}>
      {[texts["dropout.same"], texts["dropout.value"]].flatMap((t) => t.lines).map((line) => (
        <div key={line}>{line}</div>
      ))}
      <div className="mt-0.5 text-[10px] font-medium text-slate-500">{texts["dropout.same"].source}</div>
    </div>
  );
}

export type EnglishScore = { test: string; minimum: string; period: string };

/** WO-V6: the accepted English scores, as the rules hold them; closed until asked for. */
export function EnglishScoreTable({ rows }: { rows?: EnglishScore[] }) {
  if (!rows?.length) return null;
  return (
    <details className="rounded-md border border-slate-200 bg-white px-3 py-2 text-[11.5px]">
      <summary className="cursor-pointer font-bold text-slate-600 hover:text-blue">영어트랙 공인영어시험 인정 기준</summary>
      <table className="mt-2 w-full max-w-[460px] border-collapse">
        <thead className="bg-slate-50 text-slate-500">
          <tr className="[&>th]:border [&>th]:border-slate-200 [&>th]:px-2 [&>th]:py-1 [&>th]:text-left [&>th]:font-bold">
            <th>시험</th>
            <th>기준</th>
            <th>적용 시기</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={`${r.test}|${r.period}`} className="[&>td]:border [&>td]:border-slate-200 [&>td]:px-2 [&>td]:py-1">
              <td className="font-semibold text-slate-700">{r.test}</td>
              <td className="tabular-nums text-slate-800">{r.minimum}</td>
              <td className="text-slate-500">{r.period || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
