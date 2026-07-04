import { cn } from "@/lib/utils";

export type FlowStep = { label: string; tone?: "default" | "blue" | "green" };

const TONE = {
  default: "bg-slate-100 text-slate-600",
  blue: "bg-blue-lt text-blue",
  green: "bg-green-lt text-green",
};

/** The HTML `.flow-row` process chips separated by arrows. */
export function FlowSteps({ steps, className }: { steps: FlowStep[]; className?: string }) {
  return (
    <div className={cn("my-3 flex flex-wrap items-center gap-[7px]", className)}>
      {steps.map((s, i) => (
        <span key={s.label} className="flex items-center gap-[7px]">
          <span className={cn("rounded-lg px-[15px] py-[9px] text-[11.5px] font-bold", TONE[s.tone ?? "default"])}>
            {s.label}
          </span>
          {i < steps.length - 1 && <span className="text-[13px] text-slate-300">→</span>}
        </span>
      ))}
    </div>
  );
}
