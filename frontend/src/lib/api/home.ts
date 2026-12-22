import * as React from "react";

import { axiosInstance } from "@/lib/api/client";

/**
 * Home dashboard aggregate — mirrors the backend /home/summary 1:1: the 오늘 해야 할 일 counts and the
 * 다음 조치 list. The 0–100 readiness score and its bars were removed by WO v2.3; the home verdict, tiers and
 * indicator values come from the v2.3 track verdict (components/ieqas/use-verdict.ts).
 */
export type HomeNextAction = { label: string; cta: string; href: string };

export type HomeTodoCounts = {
  visa: number | null;
  lang: number | null;
  lawedu: number | null;
  docs: number | null;
  /** Students with any risk signal (the TOP 5 list shows the highest). */
  risk: number;
};

export type HomeSummary = {
  eval_year: number;
  next_actions: HomeNextAction[];
  todos: HomeTodoCounts;
};

/** LIVE — one call powering the todo grid, today's tasks and the 다음 조치 list. */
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

// One in-flight promise shared by the home components (todo grid, today's tasks,
// 다음 조치 all mount together — fetch once, not three times).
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
