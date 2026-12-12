import { afterEach, describe, expect, it, vi } from "vitest";
import { classifyUploadPollStatus, createUploadTracker, reviewHandoffUrl } from "@/lib/csv-upload-state";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("keeps a late POST result while away and resumes after a transient progress error", async () => {
  vi.useFakeTimers();
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ success: true, job_id: "delayed" }))
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(Response.json({ status: "processing", percentage: 51 }))
    .mockResolvedValueOnce(Response.json({ status: "completed", receipt: { price_stage_failed: true } }));
  vi.stubGlobal("fetch", fetch);
  const tracker = createUploadTracker();
  const close = tracker.open(vi.fn());
  const pending = tracker.upload(new FormData());
  close();
  await pending;
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetch).toHaveBeenCalledTimes(1);
  const leave = tracker.open(vi.fn());
  await vi.advanceTimersByTimeAsync(2100);
  expect(tracker.snapshot().progress).toBe(51);
  leave();
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetch).toHaveBeenCalledTimes(3);
  const navigate = vi.fn();
  const detach = tracker.open(navigate);
  await vi.advanceTimersByTimeAsync(5000);
  expect(navigate).toHaveBeenCalledTimes(1);
  expect(navigate.mock.calls[0][0]).toBe("/review?job=delayed");
  expect(fetch).toHaveBeenCalledTimes(4);
  detach();
});

it("resumes a single delayed job and retries only a failed review handoff", async () => {
  vi.useFakeTimers();
  let finish!: (response: Response) => void;
  const delayed = new Promise<Response>((resolve) => { finish = resolve; });
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ success: true, data: { job_id: "one" } }))
    .mockReturnValueOnce(delayed);
  vi.stubGlobal("fetch", fetch);
  const tracker = createUploadTracker();
  const stale = vi.fn();
  const close = tracker.open(stale);
  await tracker.upload(new FormData());
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetch).toHaveBeenCalledTimes(2);
  expect(fetch.mock.calls[1][0]).toBe("/api/simple_upload_progress?job_id=one");
  close();
  finish(Response.json({ status: "completed", receipt: { review_id: 7 } }));
  await vi.advanceTimersByTimeAsync(2000);
  expect(stale).not.toHaveBeenCalled();
  const handoff = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue(undefined);
  const leave = tracker.open(handoff);
  await vi.advanceTimersByTimeAsync(2000);
  expect(tracker.snapshot().status).toBe("handoffFailed");
  expect(handoff).toHaveBeenCalledTimes(1);
  tracker.retryHandoff();
  tracker.retryHandoff();
  await vi.advanceTimersByTimeAsync(5000);
  expect(handoff.mock.calls.map(([url]) => url)).toEqual(["/review?review=7", "/review?review=7"]);
  expect(fetch).toHaveBeenCalledTimes(2);
  leave();
});

describe("classifyUploadPollStatus", () => {
  it("never interprets idle as completion", () => {
    expect(classifyUploadPollStatus("idle")).toBe("failed");
    expect(classifyUploadPollStatus("not_found")).toBe("failed");
  });

  it("only reports explicit completion", () => {
    expect(classifyUploadPollStatus("processing")).toBe("processing");
    expect(classifyUploadPollStatus("completed")).toBe("completed");
  });

  it("hands completed imports to the created review or recovery state", () => {
    expect(reviewHandoffUrl({ review_id: 42 }, "job-1")).toBe("/review?review=42");
    expect(reviewHandoffUrl({ review_creation: { status: "failed" } }, "job-2"))
      .toBe("/review?job=job-2");
  });
});
