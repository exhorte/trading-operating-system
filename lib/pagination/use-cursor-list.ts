"use client";

import { useCallback, useEffect, useReducer, useRef } from "react";
import { isApiError } from "@/lib/api/client";
import { cursorListReducer, initialCursorList, type CursorListState, type Page } from "./cursor-list";

export type FetchPage<T> = (cursor: string | null, signal: AbortSignal) => Promise<Page<T>>;

function errorOf(error: unknown): { code: string; message: string } {
  if (isApiError(error)) {
    return { code: error.code, message: error.message };
  }
  return { code: "client_error", message: error instanceof Error ? error.message : String(error) };
}

/**
 * A cursor-paged list from the core (18 §5.2). `fetchPage` reads one page (filters and sort are its business: sent to the core, never
 * applied to a partial page here); `key` names what makes it a different list — when it changes, the list starts over.
 */
export function useCursorList<T>(fetchPage: FetchPage<T>, key: string) {
  const [state, dispatch] = useReducer(cursorListReducer<T>, undefined, initialCursorList<T>);
  const fetchRef = useRef(fetchPage);
  const requestRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    fetchRef.current = fetchPage;
  }, [fetchPage]);

  const run = useCallback((cursor: string | null, kind: "reload" | "more") => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const requestId = ++requestRef.current;
    dispatch({ type: kind, requestId });
    fetchRef.current(cursor, controller.signal).then(
      (page) => dispatch({ type: "page", requestId, page, at: new Date().toISOString() }),
      (error: unknown) => {
        if (!controller.signal.aborted) {
          dispatch({ type: "failed", requestId, error: errorOf(error) });
        }
      },
    );
  }, []);

  const reload = useCallback(() => run(null, "reload"), [run]);

  useEffect(() => {
    reload();
    return () => abortRef.current?.abort();
  }, [key, reload]);

  const loadMore = useCallback(() => {
    if (state.nextCursor !== null && (state.status === "idle" || state.status === "failed")) {
      run(state.nextCursor, "more");
    }
  }, [run, state.nextCursor, state.status]);

  const prepend = useCallback((item: T, itemKey: (item: T) => string) => dispatch({ type: "prepend", item, key: itemKey }), []);

  return { ...(state as CursorListState<T>), reload, loadMore, prepend };
}
