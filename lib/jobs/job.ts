/**
 * A long job, followed from the cockpit (docs/strategy-platform/18 §5.3, lot H0). Pure: `use-job.ts` runs it.
 *
 * The core's statuses (`runtime/jobs/queue.py`): `queued → leased → succeeded | failed | dead | cancelled` (`failed` may be retried
 * by the queue and become `queued` again; `dead` is out of attempts). The core has no `job.*` events on the socket yet, nor a generic
 * `GET /jobs/{jobId}`: each kind is read by its own route (an import by `data_get_import`) every 2 s until it ends.
 */

export type JobStatus = "queued" | "leased" | "succeeded" | "failed" | "cancelled" | "dead";

/** What every job view of the core has in common (`ImportJob`, and the kinds to come). */
export interface JobLike {
  jobId: string;
  status: string;
  attempts: number;
  maxAttempts: number;
  error: Record<string, unknown> | null;
}

export const JOB_POLL_MS = 2000;

const FINAL: ReadonlySet<string> = new Set(["succeeded", "cancelled", "dead"]);

/**
 * Whether the job has ended. `failed` ends it only once its attempts are spent: before that the queue takes it back (a retryable
 * failure), and the cockpit keeps following it.
 */
export function isFinished(job: JobLike): boolean {
  return FINAL.has(job.status) || (job.status === "failed" && job.attempts >= job.maxAttempts);
}

export const JOB_STATUS_LABELS: Record<JobStatus, string> = {
  queued: "en file",
  leased: "en cours",
  succeeded: "terminé",
  failed: "échoué",
  cancelled: "annulé",
  dead: "abandonné (essais épuisés)",
};

export function jobStatusLabel(status: string): string {
  return JOB_STATUS_LABELS[status as JobStatus] ?? status;
}

/** The error a job ended with, as the core recorded it: its stable `code` and its message. */
export function jobErrorOf(job: JobLike): { code: string; message: string } | null {
  if (job.error === null) {
    return null;
  }
  const code = typeof job.error.code === "string" ? job.error.code : "job_failed";
  const message = typeof job.error.message === "string" ? job.error.message : "";
  return { code, message };
}

export interface JobFollowState<J extends JobLike> {
  job: J | null;
  /** A read that failed (the core did not answer): shown, and the next poll tries again. */
  readError: { code: string; message: string } | null;
  finished: boolean;
}

export function initialJobFollow<J extends JobLike>(): JobFollowState<J> {
  return { job: null, readError: null, finished: false };
}

export function followJob<J extends JobLike>(
  state: JobFollowState<J>,
  event: { type: "read"; job: J } | { type: "read_failed"; error: { code: string; message: string } },
): JobFollowState<J> {
  if (event.type === "read_failed") {
    return { ...state, readError: event.error };
  }
  return { job: event.job, readError: null, finished: isFinished(event.job) };
}
