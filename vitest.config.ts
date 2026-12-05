import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Mirrors the tsconfig `@/*` path alias so tests import the same way app code does.
export default defineConfig({
  resolve: {
    alias: {
      "@": fileURLToPath(new URL(".", import.meta.url)),
    },
  },
  test: {
    // Pure logic in `lib/` and `components/**/*.test.ts` runs under node; the few critical components (18 §9.1: the gesture dialog,
    // the badges, the data table) are rendered under jsdom, chosen by each file's `// @vitest-environment jsdom`, never as a general rendering suite.
    include: ["lib/**/*.test.ts", "components/**/*.test.ts", "components/**/*.test.tsx"],
    environment: "node",
  },
});
