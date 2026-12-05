"use client";

import type { ReactNode } from "react";
import { cn } from "cn";
import { Skeleton } from "./skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "./table";

export interface Column<T> {
  id: string;
  header: string;
  cell: (row: T) => ReactNode;
  /** Numbers are aligned right (18 §1, principle 5). */
  numeric?: boolean;
}

/**
 * A table over a cursor-paged list (`useCursorList`, 18 §5.2, lot H0). It draws what it is given: the order is the core's; nothing
 * here sorts a partial page. Loading shows skeletons of the final shape, a refusal shows the core's code and message with « réessayer »,
 * an empty list shows `empty` (a sentence that says what to do), and « charger plus » appears only while the core has a next cursor.
 */
export function DataTable<T>({
  columns,
  rows,
  rowKey,
  status,
  error,
  hasMore,
  onLoadMore,
  onRetry,
  empty,
  readAt,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  status: "idle" | "loading" | "more" | "failed";
  error: { code: string; message: string } | null;
  hasMore: boolean;
  onLoadMore: () => void;
  onRetry: () => void;
  empty: ReactNode;
  /** ISO time of the last read, shown under the table. */
  readAt?: string | null;
}) {
  if (status === "failed" && rows.length === 0 && error) {
    return (
      <div role="alert" className="rounded-lg border border-destructive/40 px-4 py-3 text-sm">
        <p>
          <code className="font-mono text-xs">{error.code}</code> — {error.message}
        </p>
        <button type="button" onClick={onRetry} className="mt-2 text-sm underline underline-offset-4">
          Réessayer
        </button>
      </div>
    );
  }
  if (status === "idle" && rows.length === 0) {
    return <>{empty}</>;
  }
  return (
    <div className="flex flex-col gap-3">
      <Table>
        <TableHeader>
          <TableRow>
            {columns.map((column) => (
              <TableHead key={column.id} className={cn(column.numeric && "text-right")}>
                {column.header}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={rowKey(row)}>
              {columns.map((column) => (
                <TableCell key={column.id} className={cn(column.numeric && "tnum text-right")}>
                  {column.cell(row)}
                </TableCell>
              ))}
            </TableRow>
          ))}
          {(status === "loading" || status === "more") &&
            Array.from({ length: 3 }, (_, index) => (
              <TableRow key={`skeleton-${index}`} aria-hidden="true">
                {columns.map((column) => (
                  <TableCell key={column.id}>
                    <Skeleton className="h-4 w-full" />
                  </TableCell>
                ))}
              </TableRow>
            ))}
        </TableBody>
      </Table>
      <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
        <span>{readAt ? `Lu à ${new Date(readAt).toLocaleTimeString("fr-FR")}` : ""}</span>
        {status === "failed" && error && (
          <span role="alert" className="text-destructive">
            {error.code} — {error.message}
          </span>
        )}
        {hasMore && (
          <button
            type="button"
            onClick={onLoadMore}
            disabled={status === "more"}
            className="rounded-md border px-3 py-1.5 text-sm text-foreground hover:bg-muted disabled:opacity-50"
          >
            {status === "more" ? "Chargement…" : "Charger plus"}
          </button>
        )}
      </div>
    </div>
  );
}
