import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch } from "@/lib/api";
import { invalidateApiCache } from "@/lib/api-cache";

// Targets and capital live in separate hooks. Both must reach Flask before
// another screen can capture a review, clone a portfolio or switch accounts.
const planSaves = new Set<() => Promise<boolean>>();

export function flushPlanChanges() {
  if (!planSaves.size) return null;
  return Promise.all(Array.from(planSaves, (flush) => flush())).then((results) => results.every(Boolean));
}

interface PagePersistence<T> {
  /** Merge a partial into the accumulated state and schedule a debounced POST. */
  persistState: (partial: Partial<T>) => void;
  /** Seed the accumulated state from server-loaded values without triggering a POST. */
  hydrate: (initial: Partial<T>) => void;
  /** Includes edits still waiting for the debounce timer. */
  isSaving: boolean;
  saveFailed: boolean;
  retry: () => void;
}

/**
 * Debounced (500ms) POST of accumulated state merges to /state.
 *
 * Each `persistState(partial)` call merges into an internal ref and schedules
 * a POST that includes the full accumulated state under the given `page`. Any
 * pending POST is cancelled so only the latest accumulated state is sent.
 *
 * Pages typically `hydrate(serverState)` once on mount so subsequent partial
 * updates POST the full merged state, not just the changed key.
 *
 * POST /state replaces every key of the page, so before posting, the flush
 * re-reads the server state and lets it win for keys this hook never edited.
 * That way a long-open tab can't clobber keys another page/tab wrote since
 * hydrate (e.g. a limits edit on Concentrations reverting an Apply-to-Plan),
 * and a failed initial GET can't shrink the posted key set to just the
 * edited keys.
 */
export function usePagePersistence<T extends object>(
  page: string,
): PagePersistence<T> {
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const running = useRef<Promise<boolean> | null>(null);
  const isPlan = page === "builder" || page === "plan";
  const stateRef = useRef<Partial<T>>({});
  const editedKeysRef = useRef<Set<string>>(new Set());
  const [isSaving, setIsSaving] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);

  const flush = useCallback(function flush(): Promise<boolean> {
    clearTimeout(timer.current);
    if (running.current) return running.current;
    if (!editedKeysRef.current.size) return Promise.resolve(true);
    const write = async () => {
      try {
        while (editedKeysRef.current.size) {
          const fresh = await apiFetch<Record<string, unknown>>(
            `/state?page=${encodeURIComponent(page)}`, { noStore: true }
          );
          const payload: Record<string, unknown> = { ...stateRef.current, ...fresh };
          const edits = editedKeysRef.current;
          for (const key of edits) {
            payload[key] = (stateRef.current as Record<string, unknown>)[key];
          }
          editedKeysRef.current = new Set();
          try {
            await apiFetch("/state", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ ...payload, page }),
            });
          } catch (error) {
            for (const key of edits) editedKeysRef.current.add(key);
            throw error;
          }
          if (page === "builder") void invalidateApiCache("/simulator/portfolio-data");
        }
        planSaves.delete(flush);
        setSaveFailed(false);
        return true;
      } catch {
        setSaveFailed(true);
        return false;
      } finally {
        running.current = null;
        setIsSaving(false);
      }
    };
    setIsSaving(true);
    running.current = write();
    return running.current;
  }, [page]);

  useEffect(() => {
    function warn(event: BeforeUnloadEvent) {
      if (planSaves.has(flush)) event.preventDefault();
    }
    if (isPlan) window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      clearTimeout(timer.current);
      // History navigation can bypass Next's Link.onNavigate.
      if (planSaves.has(flush)) void flush().finally(() => planSaves.delete(flush));
    };
  }, [flush, isPlan]);

  const persistState = useCallback(
    (partial: Partial<T>) => {
      stateRef.current = { ...stateRef.current, ...partial };
      for (const key of Object.keys(partial)) editedKeysRef.current.add(key);
      clearTimeout(timer.current);
      setIsSaving(true);
      setSaveFailed(false);
      if (isPlan) planSaves.add(flush);
      if (!running.current) timer.current = setTimeout(flush, 500);
    },
    [flush, isPlan],
  );

  const hydrate = useCallback((initial: Partial<T>) => {
    if (!editedKeysRef.current.size && !running.current) stateRef.current = { ...stateRef.current, ...initial };
  }, []);

  return { persistState, hydrate, isSaving, saveFailed, retry: flush };
}
