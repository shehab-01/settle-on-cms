import { cn } from "@/lib/utils";

export type AlertStat = { num: number | string; label: string; accent?: boolean };

/** The HTML `.alert-stats` / `.astat` white stat boxes. */
export function AlertStats({ items }: { items: AlertStat[] }) {
  return (
    <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
      {items.map((it) => (
        <div
          key={it.label}
          className="rounded-xl border border-slate-100 bg-white px-[10px] py-4 text-center shadow-[0_1px_2px_rgba(16,24,40,.05)]"
        >
          <div
            className={cn(
              "text-2xl font-extrabold leading-none tracking-[-.5px]",
              it.accent ? "text-blue" : "text-slate-800",
            )}
          >
            {it.num}
          </div>
          <div className="mt-1.5 text-[11px] font-semibold text-slate-400">{it.label}</div>
        </div>
      ))}
    </div>
  );
}
