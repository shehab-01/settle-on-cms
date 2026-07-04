import { cn } from "@/lib/utils";

type MeterRowProps = {
  label: string;
  /** 0–100 */
  pct: number;
  value: string;
  /** css color for the fill, e.g. "var(--blue)" */
  color: string;
  /** css color for the value text (defaults to `color`) */
  valueColor?: string;
  className?: string;
};

/** The HTML `.ci` distribution row: label · track · value. */
export function MeterRow({ label, pct, value, color, valueColor, className }: MeterRowProps) {
  return (
    <div className={cn("mb-[10px] flex items-center gap-[10px]", className)}>
      <div className="min-w-0 flex-1 text-xs font-medium text-slate-600">{label}</div>
      <div className="h-[6px] w-[120px] shrink-0 overflow-hidden rounded bg-slate-100">
        <div className="h-full rounded" style={{ width: `${pct}%`, background: color }} />
      </div>
      <div
        className="min-w-[48px] shrink-0 text-right text-xs font-bold"
        style={{ color: valueColor ?? color }}
      >
        {value}
      </div>
    </div>
  );
}
