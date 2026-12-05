/**
 * A list paged by cursor (docs/strategy-platform/18 §5.2, lot H0): `{items, nextCursor}` from the core, « charger plus » appends at
 * the end, a reload starts over, an object created at the head is put first without losing the reading position. Pure: the hook
 * (`use-cursor-list.ts`) only runs it.
 *
 * A page that arrives for a request that is no longer the current one (filters changed, reload) is dropped: `requestId` says which.
 */

export interface Page<T> {
  items: T[];
  nextCursor: string | null;
}

export interface CursorListState<T> {
  items: T[];
  nextCursor: string | null;
  /** `loading` = the first page; `more` = a following page. */
  status: "idle" | "loading" | "more" | "failed";
  error: { code: string; message: string } | null;
  /** ISO time of the last page read (18 §1, principle 9: a paged list keeps the time of its last reading). */
  readAt: string | null;
  requestId: number;
}

export type CursorListAction<T> =
  | { type: "reload"; requestId: number }
  | { type: "more"; requestId: number }
  | { type: "page"; requestId: number; page: Page<T>; at: string }
  | { type: "failed"; requestId: number; error: { code: string; message: string } }
  | { type: "prepend"; item: T; key: (item: T) => string };

export function initialCursorList<T>(): CursorListState<T> {
  return { items: [], nextCursor: null, status: "idle", error: null, readAt: null, requestId: 0 };
}

export function cursorListReducer<T>(state: CursorListState<T>, action: CursorListAction<T>): CursorListState<T> {
  switch (action.type) {
    case "reload":
      return { ...state, items: [], nextCursor: null, status: "loading", error: null, requestId: action.requestId };
    case "more":
      if (state.nextCursor === null || state.status === "loading" || state.status === "more") {
        return state;
      }
      return { ...state, status: "more", error: null, requestId: action.requestId };
    case "page": {
      if (action.requestId !== state.requestId) {
        return state; // the answer to a request that is no longer the current one
      }
      const items = state.status === "more" ? [...state.items, ...action.page.items] : action.page.items;
      return { ...state, items, nextCursor: action.page.nextCursor, status: "idle", error: null, readAt: action.at };
    }
    case "failed":
      if (action.requestId !== state.requestId) {
        return state;
      }
      return { ...state, status: "failed", error: action.error };
    case "prepend": {
      const id = action.key(action.item);
      return { ...state, items: [action.item, ...state.items.filter((item) => action.key(item) !== id)] };
    }
  }
}

/** The cursor to ask for next, or null when there is nothing more (or a request is already out). */
export function cursorToFetch<T>(state: CursorListState<T>): string | null {
  return state.status === "more" ? state.nextCursor : null;
}
