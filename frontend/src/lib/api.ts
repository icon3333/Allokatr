const API_BASE = "/api";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

interface CacheEntry { data: unknown; ts: number }
const cache = new Map<string, CacheEntry>();
const inflight = new Map<string, Promise<unknown>>();
const CACHE_TTL = 30_000;

// Writes that only persist UI/review state don't change live portfolio data.
// Exempt them from broad mutation notification; their owning hooks explicitly
// refresh their narrower query families after a successful write.
const UI_STATE_WRITE_PATHS = ["/state", "/monthly-reviews"];

function uiStateWritePrefix(path: string): string | undefined {
  return UI_STATE_WRITE_PATHS.find((prefix) => path.startsWith(prefix));
}

type MutationListener = () => void;
const mutationListeners = new Set<MutationListener>();

/**
 * Register a callback fired after every successful data-changing request.
 * Client-side mirror of the Flask `after_request` hook that invalidates the
 * account's memoized reads on every successful write. Returns unsubscribe.
 */
export function onApiMutation(listener: MutationListener): () => void {
  mutationListeners.add(listener);
  return () => {
    mutationListeners.delete(listener);
  };
}

function notifyMutation(path: string) {
  if (uiStateWritePrefix(path)) return;
  for (const listener of mutationListeners) listener();
}

/** Drop cached GET responses; with `prefix`, only those whose path starts with it. */
export function clearApiCache(prefix = "") {
  const urlPrefix = `${API_BASE}${prefix}`;
  for (const store of [cache, inflight]) {
    for (const key of store.keys()) {
      if (key.startsWith(urlPrefix)) store.delete(key);
    }
  }
}

async function doFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: "include",
    ...init,
  });

  if (!res.ok) {
    const contentType = res.headers.get("content-type");
    if (contentType?.includes("application/json")) {
      const data = await res.json();
      throw new ApiError(data.error || `HTTP ${res.status}`, res.status);
    }
    throw new ApiError(`HTTP ${res.status}`, res.status);
  }

  return res.json();
}

export interface ApiFetchOptions extends RequestInit {
  /**
   * Bypass *serving* from the TTL cache and inflight dedupe so the request
   * always hits the network (the fresh response still populates the cache).
   * Used by the SWR layer, whose revalidation must never be a cache no-op.
   */
  noStore?: boolean;
}

export async function apiFetch<T>(path: string, options?: ApiFetchOptions): Promise<T> {
  const { noStore, ...init } = options ?? {};
  const method = (init.method ?? "GET").toUpperCase();
  const url = `${API_BASE}${path}`;

  if (method !== "GET") {
    const data = await doFetch<T>(url, init);
    clearApiCache(uiStateWritePrefix(path));
    notifyMutation(path);
    return data;
  }

  if (!noStore) {
    const cached = cache.get(url);
    if (cached && Date.now() - cached.ts < CACHE_TTL) {
      return cached.data as T;
    }

    const pending = inflight.get(url);
    if (pending) {
      return (await pending) as T;
    }
  }

  const promise = doFetch<T>(url, noStore ? { ...init, cache: "no-store" } : init);
  inflight.set(url, promise);

  try {
    const data = await promise;
    Object.freeze(data);
    // Only the latest request still owned by this key may publish a result.
    if (inflight.get(url) === promise) {
      cache.set(url, { data, ts: Date.now() });
    }
    return data as T;
  } catch (e) {
    if (inflight.get(url) === promise) cache.delete(url);
    throw e;
  } finally {
    // A noStore request may have replaced this key with a newer in-flight
    // promise — only clean up our own entry.
    if (inflight.get(url) === promise) inflight.delete(url);
  }
}

/**
 * POST a form to a form-style endpoint (e.g. `/api/manage_portfolios`).
 * These endpoints signal failure via `success: false` + `message` in a
 * non-2xx JSON body, so the body is returned as-is instead of throwing;
 * mutation notification fires only on success.
 */
export async function apiPostForm<T extends { success?: boolean }>(
  url: string,
  formData: FormData
): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    body: formData,
    credentials: "include",
    headers: { Accept: "application/json" },
  });

  let data: T;
  try {
    data = await res.json();
  } catch {
    throw new ApiError(`HTTP ${res.status}`, res.status);
  }

  if (data?.success) {
    clearApiCache();
    notifyMutation(url);
  }
  return data;
}
