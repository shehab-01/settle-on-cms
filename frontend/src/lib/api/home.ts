import * as React from "react";

import { axiosInstance } from "@/lib/api/client";

/**
 * Home dashboard aggregate — mirrors the backend /home/summary 1:1.
 *
 * The readiness score is a derived gauge: each indicator maps to a 0–20 bar
 * from its margin vs. the rule-engine threshold (pass ≥ 13, fail ≤ 12), summed
 * to /100. `score` is null until all 5 indicators have data ("데이터 입력 중").
 * The status label always comes from the real certification verdict.
 */
export type HomeReadinessBar = {
  key: string;
  name: string;
  score: number | null;
  max: number;
  pct: number;
  value_label: string | null;
  passed: boolean | null;
  has_data: boolean;
};

export type HomeNextAction = { label: string; cta: string; href: string };

export type HomeTodoCounts = {
  visa: number | null;
  lang: number | null;
  lawedu: number | null;
  docs: number | null;
};

export type HomeSummary = {
  eval_year: number;
  certified: boolean;
  score: number | null;
  capped: boolean;
  status: "stable" | "watch" | "warning" | "risk";
  status_label: string;
  data_complete: boolean;
  data_count: number;
  bars: HomeReadinessBar[];
  next_actions: HomeNextAction[];
  todos: HomeTodoCounts;
};

/** LIVE — one call powering the score card, todo grid, and status row. */
export async function getHomeSummary(): Promise<HomeSummary> {
  return axiosInstance.get<HomeSummary>("/home/summary").then((r) => r.data);
}

// ── 업무 타임라인 ────────────────────────────────────────────────────────────

/**
 * A timeline / calendar item. `type`:
 *  - custom     — a user to-do (has `id`, editable, `done`-able)
 *  - compliance — GLOBAL annual IEQAS milestone (read-only)
 *  - derived    — computed from domain data, e.g. 체류만료 (read-only)
 */
export type TimelineItem = {
  id: string | null;
  date: string; // ISO yyyy-mm-dd
  label: string;
  type: "derived" | "compliance" | "custom";
  href: string | null;
  done: boolean;
  note: string | null;
};

/** LIVE — rolling forward window (open to-dos only) for the home card. */
export async function getTimeline(days = 30): Promise<TimelineItem[]> {
  return axiosInstance
    .get<TimelineItem[]>("/home/timeline", { params: { days } })
    .then((r) => r.data);
}

/** LIVE — full [from, to] range (incl. completed to-dos) for the /calendar board. */
export async function getCalendar(from: string, to: string): Promise<TimelineItem[]> {
  return axiosInstance
    .get<TimelineItem[]>("/home/calendar", { params: { from, to } })
    .then((r) => r.data);
}

export async function createTimelineEvent(body: {
  event_date: string;
  title: string;
  note?: string;
  href?: string;
}): Promise<TimelineItem> {
  return axiosInstance.post<TimelineItem>("/home/events", body).then((r) => r.data);
}

export async function updateTimelineEvent(
  id: string,
  patch: { event_date?: string; title?: string; note?: string | null; done?: boolean },
): Promise<TimelineItem> {
  return axiosInstance
    .patch<TimelineItem>(`/home/events/${id}`, patch)
    .then((r) => r.data);
}

export async function deleteTimelineEvent(id: string): Promise<void> {
  await axiosInstance.delete(`/home/events/${id}`);
}

// One in-flight promise shared by the home components (score card, todo grid,
// status row all mount together — fetch once, not three times).
let shared: Promise<HomeSummary> | null = null;

export function useHomeSummary(): HomeSummary | null {
  const [data, setData] = React.useState<HomeSummary | null>(null);

  React.useEffect(() => {
    let alive = true;
    if (!shared) {
      shared = getHomeSummary().catch((e) => {
        shared = null; // let the next mount retry
        throw e;
      });
    }
    shared.then((s) => alive && setData(s)).catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  return data;
}
