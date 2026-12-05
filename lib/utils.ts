/**
 * The one source of `cn` for the cockpit (18 §4.4, lot H0): `components.json` points shadcn's `utils` alias here, so a component added
 * by `npx shadcn add` imports the same class joiner as the hand-written ones (the `cn` package).
 */
export { cn } from "cn";
