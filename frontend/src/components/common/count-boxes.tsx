import { cn } from "@/lib/utils";

export type CountBoxTone = "red" | "orange" | "amber" | "green" | "slate";

const TONE: Record<CountBoxTone, { box: string; text: string }> = {
  red: { box: "bg-red-lt", text: "text-red" },
  orange: { box: "bg-orange-lt", text: "text-orange" },
  amber: { box: "bg-amber-lt", text: "text-amber-ink" },
  green: { box: "bg-green-lt", text: "text-green" },
  slate: { box: "bg-slate-100", text: "text-slate-600" },
};

export type CountBox = { num: number | string; label: string; tone: CountBoxTone };

/** The HTML `.dgrid`/`.dbox` colored stat boxes. */
export function CountBoxes({ items }: { items: CountBox[] }) {
  return (
    <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
      {items.map((it) => (
        <div key={it.label} className={cn("rounded-xl px-3 py-4 text-center", TONE[it.tone].box)}>
          <div className={cn("text-[27px] font-extrabold leading-none tracking-[-.5px]", TONE[it.tone].text)}>
            {it.num}
          </div>
          <div className={cn("mt-1.5 text-[11px] font-bold", TONE[it.tone].text)}>{it.label}</div>
        </div>
      ))}
    </div>
  );
}
