"use client";

import { useEffect, useReducer, useRef } from "react";
import { isApiError } from "@/lib/api/client";
import { followJob, initialJobFollow, JOB_POLL_MS, type JobFollowState, type JobLike } from "./job";

export type FetchJob<J extends JobLike> = (jobId: string, signal: AbortSignal) => Promise<J>;

/**
 * Follow a job until it ends (18 §5.3): read now, then every `pollMs` while it runs; stop at the end, when `jobId` changes or when the
 * screen goes. `fetchJob` reads the kind's own route, for example
 * `(id, signal) => call("data_get_import", { path: { job_id: id }, signal })`.
 */
export function useJob<J extends JobLike>(
  jobId: string | null,
  fetchJob: FetchJob<J>,
  pollMs: number = JOB_POLL_MS,
): JobFollowState<J> {
  const [state, dispatch] = useReducer(
    (previous: JobFollowState<J>, event: Parameters<typeof followJob<J>>[1] | { type: "reset" }) =>
      event.type === "reset" ? initialJobFollow<J>() : followJob(previous, event),
    undefined,
    initialJobFollow<J>,
  );
  const fetchRef = useRef(fetchJob);

  useEffect(() => {
    fetchRef.current = fetchJob;
  }, [fetchJob]);

  useEffect(() => {
    dispatch({ type: "reset" });
    if (jobId === null) {
      return;
    }
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function read(id: string) {
      try {
        const job = await fetchRef.current(id, controller.signal);
        dispatch({ type: "read", job });
        if (followJob(initialJobFollow<J>(), { type: "read", job }).finished) {
          return;
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        dispatch({
          type: "read_failed",
          error: isApiError(error)
            ? { code: error.code, message: error.message }
            : { code: "client_error", message: String(error) },
        });
      }
      timer = setTimeout(() => void read(id), pollMs);
    }

    void read(jobId);
    return () => {
      controller.abort();
      if (timer !== undefined) {
        clearTimeout(timer);
      }
    };
  }, [jobId, pollMs]);

  return state;
}
