/**
 * What each badge says and in which tone (docs/strategy-platform/18 §4.3, lot H0) — pure, so the words are tested once.
 *
 * Environment and authorization are **two** badges, never one (ADR 0049): a deployment shows both, side by side. `LIVE` is
 * `destructive` (shown as `loss`), `DEMO` `warning`, the simulated environments `info`. No new colour of meaning (18 §7).
 */

import type { PillTone } from "@/components/ui/status-pill";
import type { StrategyVersionStatus } from "@/lib/api/generated";

export interface BadgeView {
  label: string;
  tone: PillTone;
  /** The sentence behind the badge, for its title (hover) and for a screen reader. */
  title: string;
}

export type Environment = "BACKTEST" | "SIMULATION" | "PAPER" | "DEMO" | "LIVE";

export function environmentBadge(environment: Environment): BadgeView {
  switch (environment) {
    case "LIVE":
      return { label: "LIVE", tone: "loss", title: "Environnement LIVE : un compte en argent réel" };
    case "DEMO":
      return { label: "DEMO", tone: "warning", title: "Environnement DEMO : un compte de démonstration du courtier" };
    default:
      return { label: environment, tone: "info", title: `Environnement ${environment} : simulé, aucun courtier` };
  }
}

/** An authorization as the core reports it; `null` when there is none. */
export interface AuthorizationState {
  environment: "DEMO" | "LIVE";
  /** ISO time. */
  expiresAt: string;
  revokedAt?: string | null;
}

export function authorizationBadge(authorization: AuthorizationState | null, now: Date = new Date()): BadgeView {
  if (authorization === null) {
    return { label: "aucune autorisation", tone: "muted", title: "Aucune autorisation : ne peut pas tourner sur un compte" };
  }
  const until = authorization.expiresAt.slice(0, 10);
  if (authorization.revokedAt) {
    return { label: `${authorization.environment} révoquée`, tone: "loss", title: `Autorisation ${authorization.environment} révoquée` };
  }
  if (new Date(authorization.expiresAt).getTime() <= now.getTime()) {
    return {
      label: `${authorization.environment} expirée`,
      tone: "warning",
      title: `Autorisation ${authorization.environment} expirée le ${until}`,
    };
  }
  return {
    label: `${authorization.environment} jusqu'au ${until}`,
    tone: authorization.environment === "LIVE" ? "loss" : "warning",
    title: `Autorisation ${authorization.environment} valable jusqu'au ${until}`,
  };
}

const VERSION_TONES: Record<StrategyVersionStatus, PillTone> = {
  DRAFT: "muted",
  INSPECTED: "info",
  BACKTESTED: "info",
  VALIDATED: "info",
  APPROVED: "profit",
  DEPLOYED: "accent",
  RETIRED: "muted",
};

export function versionStatusBadge(status: StrategyVersionStatus): BadgeView {
  return { label: status, tone: VERSION_TONES[status], title: `Statut de la version : ${status}` };
}

/** `human:exhorte`, `agent:<id>`, `system`: who made an object. */
export function authorBadge(author: string): BadgeView {
  if (author.startsWith("agent:")) {
    return { label: author, tone: "info", title: `Fait par l'agent ${author.slice("agent:".length)}` };
  }
  if (author.startsWith("human:")) {
    return { label: author.slice("human:".length), tone: "muted", title: `Fait par ${author.slice("human:".length)}` };
  }
  return { label: author, tone: "muted", title: `Fait par ${author}` };
}

/** A metric's sample (18 §1, principle 6): its `n` is always shown; a small sample says so. */
export function sampleBadge(n: number, lowSample: boolean): BadgeView {
  return lowSample
    ? { label: `n = ${n} · petit échantillon`, tone: "warning", title: `Mesure sur ${n} observations : trop peu pour conclure` }
    : { label: `n = ${n}`, tone: "muted", title: `Mesure sur ${n} observations` };
}

export const SYNTHETIC_BADGE: BadgeView = {
  label: "données synthétiques",
  tone: "warning",
  title: "Données synthétiques : aucune valeur de preuve",
};

export const BARS_MODE_BADGE: BadgeView = {
  label: "barres OHLC",
  tone: "warning",
  title: "Barres OHLC : le chemin à l'intérieur d'une barre est supposé",
};
