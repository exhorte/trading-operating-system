import { describe, expect, it } from "vitest";
import { followJob, initialJobFollow, isFinished, jobErrorOf, jobStatusLabel, type JobLike } from "./job";

const job = (status: string, attempts = 1, maxAttempts = 2, error: JobLike["error"] = null): JobLike => ({
  jobId: "job_1",
  status,
  attempts,
  maxAttempts,
  error,
});

describe("following a job", () => {
  it("goes on while the job is queued or running, and stops at its end", () => {
    expect(isFinished(job("queued"))).toBe(false);
    expect(isFinished(job("leased"))).toBe(false);
    for (const status of ["succeeded", "cancelled", "dead"]) {
      expect(isFinished(job(status))).toBe(true);
    }
  });

  it("keeps following a failure the queue will retry, and stops once the attempts are spent", () => {
    expect(isFinished(job("failed", 1, 2))).toBe(false);
    expect(isFinished(job("failed", 2, 2))).toBe(true);
  });

  it("keeps the last job read when a read fails, and says so", () => {
    let state = followJob(initialJobFollow<JobLike>(), { type: "read", job: job("leased") });
    state = followJob(state, { type: "read_failed", error: { code: "unreachable", message: "down" } });
    expect(state.job?.status).toBe("leased");
    expect(state.readError?.code).toBe("unreachable");
    state = followJob(state, { type: "read", job: job("succeeded") });
    expect(state).toMatchObject({ readError: null, finished: true });
  });

  it("shows the core's error code and the status in words", () => {
    expect(jobErrorOf(job("dead", 2, 2, { code: "import_file_unreadable", message: "bad csv" }))).toEqual({
      code: "import_file_unreadable",
      message: "bad csv",
    });
    expect(jobErrorOf(job("succeeded"))).toBeNull();
    expect(jobStatusLabel("queued")).toBe("en file");
    expect(jobStatusLabel("something_new")).toBe("something_new");
  });
});
