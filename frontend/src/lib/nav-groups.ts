"use client";

import * as React from "react";

import type { NavGroupId } from "@/config/navigation";

type Open = Partial<Record<NavGroupId, boolean>>;

const KEY = "ieqas.nav.groups";
const NONE: Open = {};

/** What the person opened and closed, kept in the browser. */
let chosen: Open | null = null;
/** `chosen`, and the groups opened because their page was opened: the sidebar as it is now. */
let current: Open = NONE;
const listeners = new Set<() => void>();

function load(): Open {
  if (chosen === null) {
    try {
      const saved: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? "{}");
      chosen = saved && typeof saved === "object" ? { ...saved } : {};
    } catch {
      chosen = {}; // no storage, or something else in it: the groups start as they are listed
    }
    current = chosen;
  }
  return current;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function put(id: NavGroupId, open: boolean) {
  current = { ...load(), [id]: open };
  listeners.forEach((l) => l());
}

/** Opened or closed by the person: remembered. */
export function setNavGroup(id: NavGroupId, open: boolean) {
  put(id, open);
  chosen = { ...chosen, [id]: open };
  try {
    window.localStorage.setItem(KEY, JSON.stringify(chosen));
  } catch {
    // not remembered; the sidebar works all the same
  }
}

/** Opened because the page on the screen is in it: until the next visit. */
export function showNavGroup(id: NavGroupId) {
  if (load()[id] !== true) put(id, true);
}

/** The groups opened or closed so far; the others are as `primaryNav` says. */
export function useNavGroups(): Open {
  return React.useSyncExternalStore(subscribe, load, () => NONE);
}
