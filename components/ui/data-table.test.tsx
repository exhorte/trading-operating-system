// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DataTable, type Column } from "./data-table";

afterEach(cleanup);

type Row = { id: string; pnl: number };
const COLUMNS: Column<Row>[] = [
  { id: "id", header: "Identifiant", cell: (r) => r.id },
  { id: "pnl", header: "Résultat", cell: (r) => r.pnl.toFixed(2), numeric: true },
];

function table(props: Partial<Parameters<typeof DataTable<Row>>[0]> = {}) {
  const onLoadMore = vi.fn();
  const onRetry = vi.fn();
  render(
    <DataTable<Row>
      columns={COLUMNS}
      rows={[
        { id: "b", pnl: 2 },
        { id: "a", pnl: 1 },
      ]}
      rowKey={(r) => r.id}
      status="idle"
      error={null}
      hasMore
      onLoadMore={onLoadMore}
      onRetry={onRetry}
      empty={<p>Aucun jeu : importez-en un.</p>}
      {...props}
    />,
  );
  return { onLoadMore, onRetry };
}

describe("the cursor-paged table (18 §4.3)", () => {
  it("keeps the core's order and aligns numbers right", () => {
    table();
    const cells = screen.getAllByRole("cell");
    expect(cells.map((c) => c.textContent)).toEqual(["b", "2.00", "a", "1.00"]);
    expect(cells[1].className).toContain("text-right");
  });

  it("offers « charger plus » only while the core has a next cursor", () => {
    const { onLoadMore } = table();
    fireEvent.click(screen.getByRole("button", { name: "Charger plus" }));
    expect(onLoadMore).toHaveBeenCalledTimes(1);
    cleanup();
    table({ hasMore: false });
    expect(screen.queryByRole("button", { name: "Charger plus" })).toBeNull();
  });

  it("says what to do when the list is empty, and shows the core's refusal with « réessayer »", () => {
    table({ rows: [], hasMore: false });
    expect(screen.getByText("Aucun jeu : importez-en un.")).toBeTruthy();
    cleanup();
    const { onRetry } = table({ rows: [], status: "failed", error: { code: "unreachable", message: "le cœur ne répond pas" } });
    expect(screen.getByRole("alert").textContent).toContain("unreachable");
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
