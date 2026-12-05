import { describe, expect, it } from "vitest";
import { cursorListReducer, cursorToFetch, initialCursorList, type CursorListState } from "./cursor-list";

type Row = { id: string };
const AT = "2026-12-05T09:00:00Z";
const reduce = cursorListReducer<Row>;

function loaded(ids: string[], nextCursor: string | null): CursorListState<Row> {
  const start = reduce(initialCursorList<Row>(), { type: "reload", requestId: 1 });
  return reduce(start, { type: "page", requestId: 1, page: { items: ids.map((id) => ({ id })), nextCursor }, at: AT });
}

describe("a cursor-paged list", () => {
  it("reads its first page and keeps the time of the reading", () => {
    const state = loaded(["a", "b"], "c2");
    expect(state.items.map((r) => r.id)).toEqual(["a", "b"]);
    expect(state).toMatchObject({ nextCursor: "c2", status: "idle", readAt: AT });
  });

  it("appends the next page at the end, and asks for it only while the core has a cursor", () => {
    let state = loaded(["a"], "c2");
    state = reduce(state, { type: "more", requestId: 2 });
    expect(cursorToFetch(state)).toBe("c2");
    state = reduce(state, { type: "page", requestId: 2, page: { items: [{ id: "b" }], nextCursor: null }, at: AT });
    expect(state.items.map((r) => r.id)).toEqual(["a", "b"]);
    expect(reduce(state, { type: "more", requestId: 3 })).toBe(state); // nothing more
  });

  it("drops a page that answers a request no longer current (filters changed, reload)", () => {
    let state = loaded(["a"], "c2");
    state = reduce(state, { type: "reload", requestId: 5 });
    const stale = reduce(state, { type: "page", requestId: 4, page: { items: [{ id: "old" }], nextCursor: null }, at: AT });
    expect(stale.items).toEqual([]);
    expect(stale.status).toBe("loading");
  });

  it("keeps the rows read so far when a following page fails, and can ask again", () => {
    let state = loaded(["a"], "c2");
    state = reduce(state, { type: "more", requestId: 2 });
    state = reduce(state, { type: "failed", requestId: 2, error: { code: "unreachable", message: "down" } });
    expect(state.items.map((r) => r.id)).toEqual(["a"]);
    expect(state.status).toBe("failed");
    expect(reduce(state, { type: "more", requestId: 3 }).status).toBe("more");
  });

  it("puts a new object first without duplicating it", () => {
    const state = reduce(loaded(["a", "b"], null), { type: "prepend", item: { id: "b" }, key: (r) => r.id });
    expect(state.items.map((r) => r.id)).toEqual(["b", "a"]);
  });
});
