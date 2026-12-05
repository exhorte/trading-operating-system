import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const ROOT = fileURLToPath(new URL("../..", import.meta.url));

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) {
      return sources(path);
    }
    return /\.tsx$/.test(name) && !/\.test\.tsx$/.test(name) ? [path] : [];
  });
}

describe("environment and authorization badges (18 §4.3, ADR 0049)", () => {
  it("are never drawn one without the other on a screen", () => {
    const offenders = [...sources(join(ROOT, "app")), ...sources(join(ROOT, "components"))]
      .filter((path) => !path.replace(/\\/g, "/").endsWith("components/badges/badges.tsx"))
      .filter((path) => {
        const text = readFileSync(path, "utf8");
        return /<EnvironmentBadge\b/.test(text) !== /<AuthorizationBadge\b/.test(text);
      });
    expect(offenders).toEqual([]);
  });
});
