"use client";

import {
  Bar,
  BarChart as RBarChart,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Area,
  AreaChart as RAreaChart,
  ResponsiveContainer,
} from "recharts";

export type ChartPoint = { label: string; value: number };

const AXIS = {
  tick: { fill: "var(--slate-400)", fontSize: 11 },
  tickLine: false,
  axisLine: false,
} as const;

const GRID = "var(--slate-100)";

type ChartProps = {
  data: ChartPoint[];
  color?: string;
  height?: number;
  unit?: string;
};

type BarChartProps = ChartProps & {
  /** show every x label, cut to this many characters (the tooltip keeps the full label) */
  tickChars?: number;
};

const cut = (n: number) => (label: string) => (label.length > n ? `${label.slice(0, n)}…` : label);

export function BarChartMini({
  data,
  color = "var(--blue)",
  height = 170,
  unit,
  tickChars,
}: BarChartProps) {
  const fmt = unit ? (v: number) => `${v}${unit}` : undefined;
  const ticks = tickChars ? { interval: 0, tickFormatter: cut(tickChars) } : {};
  return (
    <ResponsiveContainer width="100%" height={height}>
      <RBarChart data={data} margin={{ top: 8, right: 4, left: -12, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={GRID} />
        <XAxis dataKey="label" {...AXIS} {...ticks} />
        <YAxis {...AXIS} tickFormatter={fmt} width={44} />
        <Tooltip
          cursor={{ fill: "var(--slate-50)" }}
          contentStyle={{
            borderRadius: 8,
            border: "1px solid var(--slate-200)",
            fontSize: 12,
            boxShadow: "0 2px 6px rgba(16,24,40,.06)",
          }}
          formatter={(value) => {
            const v = typeof value === "number" ? value : Number(value);
            return [fmt ? fmt(v) : v, ""];
          }}
        />
        <Bar dataKey="value" fill={color} radius={[4, 4, 0, 0]} maxBarSize={54} />
      </RBarChart>
    </ResponsiveContainer>
  );
}

export function LineChartMini({
  data,
  color = "var(--green)",
  height = 170,
  unit,
}: ChartProps) {
  const fmt = unit ? (v: number) => `${v}${unit}` : undefined;
  const gid = `fill-${color.replace(/[^a-z0-9]/gi, "")}`;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <RAreaChart data={data} margin={{ top: 8, right: 4, left: -12, bottom: 0 }}>
        <defs>
          <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.16} />
            <stop offset="100%" stopColor={color} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke={GRID} />
        <XAxis dataKey="label" {...AXIS} />
        <YAxis {...AXIS} tickFormatter={fmt} width={44} />
        <Tooltip
          contentStyle={{
            borderRadius: 8,
            border: "1px solid var(--slate-200)",
            fontSize: 12,
            boxShadow: "0 2px 6px rgba(16,24,40,.06)",
          }}
          formatter={(value) => {
            const v = typeof value === "number" ? value : Number(value);
            return [fmt ? fmt(v) : v, ""];
          }}
        />
        <Area
          type="monotone"
          dataKey="value"
          stroke={color}
          strokeWidth={2}
          fill={`url(#${gid})`}
          dot={{ r: 3, fill: color, strokeWidth: 0 }}
          activeDot={{ r: 4 }}
        />
      </RAreaChart>
    </ResponsiveContainer>
  );
}
