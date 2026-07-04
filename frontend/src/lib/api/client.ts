import { axiosInstance } from "@/lib/axiosInstance";

/**
 * The seam between "seed data now" and "real backend later".
 *
 * Every service in `lib/api/*` is written like:
 *
 *   export async function getThing() {
 *     if (USE_MOCK) return mock(seedThing);
 *     return axiosInstance.get<Thing>("/thing").then((r) => r.data);
 *   }
 *
 * When an endpoint is ready on the FastAPI side, delete its `USE_MOCK`
 * branch (or flip the flag globally). The UI calling `getThing()` never
 * changes.
 */
export const USE_MOCK =
  (process.env.NEXT_PUBLIC_USE_MOCK ?? "true").toLowerCase() !== "false";

/** Resolve seed data on the next tick so hooks exercise their loading state. */
export function mock<T>(data: T, ms = 120): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(data), ms));
}

export { axiosInstance };
