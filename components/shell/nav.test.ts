import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { NAV_ITEMS, navSections, SETTINGS_ITEM, WORKSPACES, type NavItem } from "./nav";

describe("the navigation in four workspaces and a center (18 §2.1, lot H0)", () => {
  it("puts the Command Center first, alone, then the workspaces in their order", () => {
    const sections = navSections().map((block) => block.section);
    expect(sections[0]).toBe("center");
    const order = WORKSPACES.map((w) => w.section);
    const workspaces = sections.slice(1);
    expect(workspaces).toEqual(order.filter((section) => workspaces.includes(section)));
  });

  it("never shows an empty workspace heading", () => {
    for (const block of navSections()) {
      expect(block.items.length).toBeGreaterThan(0);
    }
    const onlyAdmin: NavItem[] = [{ ...SETTINGS_ITEM }];
    expect(navSections(onlyAdmin).map((b) => b.section)).toEqual(["admin"]);
  });

  it("lists only screens that exist, each with its question (no empty screen in the nav)", () => {
    for (const item of [...NAV_ITEMS, SETTINGS_ITEM]) {
      const route = item.href === "/" ? "" : item.href;
      const page = new URL(`../../app/(cockpit)${route}/page.tsx`, import.meta.url);
      expect(existsSync(page), `${item.href} has a page`).toBe(true);
      expect(item.question.length).toBeGreaterThan(0);
    }
  });
});
