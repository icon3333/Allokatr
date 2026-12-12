import { apiFetch } from "./api";

export type UploadPollStatus = "processing" | "completed" | "failed";

export function classifyUploadPollStatus(status: string): UploadPollStatus {
  if (status === "completed") return "completed";
  if (status === "processing") return "processing";
  return "failed";
}

interface UploadReceipt {
  review_id?: number;
  review_creation?: { status?: string };
  price_stage_failed?: boolean;
}

export function reviewHandoffUrl(receipt: UploadReceipt | undefined, jobId: string): string {
  if (receipt?.review_id) return `/review?review=${encodeURIComponent(receipt.review_id)}`;
  return `/review?job=${encodeURIComponent(jobId)}`;
}

type Handoff = (url: string, signal: AbortSignal) => void | Promise<void>;
type UploadState = {
  status: "idle" | "uploading" | "processing" | "failed" | "completed" | "handoffFailed";
  progress?: number;
  message?: string;
};

// One tracker per tab survives client-side navigation. Only an open dialog
// owns timers and navigation; already submitted work can still settle.
export function createUploadTracker() {
  let state: UploadState = { status: "idle" };
  const listeners = new Set<() => void>();
  let owner: { complete: Handoff; controller: AbortController } | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let polling = false;
  let handingOff = false;
  let jobId = "";
  let reviewUrl = "";

  function publish(next: UploadState) {
    if (state.status === next.status && state.progress === next.progress && state.message === next.message) return;
    state = next;
    listeners.forEach((notify) => notify());
  }

  async function handoff() {
    if (!owner || handingOff || state.status !== "completed") return;
    const { complete, controller: { signal } } = owner;
    handingOff = true;
    try {
      await complete(reviewUrl, signal);
      if (!signal.aborted) publish({ status: "idle" });
    } catch {
      if (!signal.aborted) publish({ ...state, status: "handoffFailed" });
    } finally {
      handingOff = false;
      if (signal.aborted && owner) void handoff();
    }
  }

  function schedule() {
    if (owner && state.status === "processing" && !polling && timer === undefined) {
      timer = setTimeout(poll, 1000);
    }
  }

  async function poll() {
    timer = undefined;
    polling = true;
    try {
      const data = await apiFetch<{
        status: string; percentage?: number; message?: string; receipt?: UploadReceipt;
      }>(`/simple_upload_progress?job_id=${encodeURIComponent(jobId)}`, { noStore: true });
      const status = classifyUploadPollStatus(data.status);
      if (status === "completed") {
        reviewUrl = reviewHandoffUrl(data.receipt, jobId);
        publish({ status, message: data.receipt?.price_stage_failed
          ? "Holdings imported. Price refresh was interrupted." : "Holdings imported." });
        void handoff();
      } else if (status === "processing") {
        publish({ status, progress: data.percentage, message: data.message || "Processing…" });
      } else {
        publish({ status, message: data.message || "Import job unavailable. Check holdings before retrying." });
      }
    } catch {
      publish({ ...state, message: "Could not refresh progress. Retrying…" });
    } finally {
      polling = false;
      schedule();
    }
  }

  return {
    snapshot: () => state,
    subscribe(notify: () => void) {
      listeners.add(notify);
      return () => { listeners.delete(notify); };
    },
    open(complete: Handoff) {
      const controller = new AbortController();
      owner = { complete, controller };
      schedule();
      void handoff();
      return () => {
        controller.abort();
        owner = undefined;
        clearTimeout(timer);
        timer = undefined;
      };
    },
    retryHandoff() {
      if (state.status !== "handoffFailed") return;
      publish({ ...state, status: "completed" });
      void handoff();
    },
    async upload(body: FormData) {
      if (state.status !== "idle" && state.status !== "failed") return;
      publish({ status: "uploading", message: "Uploading CSV…" });
      try {
        const res = await fetch("/csv-upload", {
          method: "POST", body, credentials: "include", headers: { Accept: "application/json" },
        });
        const data = await res.json();
        if (!res.ok || !data.success) throw new Error(data.error || data.message || "Upload failed");
        jobId = data.data?.job_id ?? data.job_id;
        if (!jobId) throw new Error("Missing tracking ID. Check holdings before retrying.");
        publish({ status: "processing", message: "Processing CSV…" });
        schedule();
      } catch (error) {
        publish({ status: "failed", message: error instanceof Error ? error.message : "Upload failed" });
      }
    },
  };
}
