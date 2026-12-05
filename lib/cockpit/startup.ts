/**
 * « Démarrer le système » (ADR 0034) — the words and tones of the thirteen stages, the conditions before a position and the
 * account's state. Pure functions, tested; the screen only lays them out.
 *
 * Since ADR 0044 there are two states, AUTONOMOUS and HALTED: no ladder to climb, no automatic trading to authorise. Starting
 * the trading system checks and reconciles; the entries then wait for every condition to be green. Halting is the emergency
 * stop; resuming is a strengthened gesture (the passphrase).
 */

import type { AccountState, AutopilotStatus, StartupStageState, StartupStatus } from "@/lib/api/generated";
import type { Tone } from "./close-all";

export const START_LABEL = "DÉMARRER LE SYSTÈME";
export const REAL_ACCOUNT_BANNER = "COMPTE RÉEL — LES ORDRES PEUVENT ENTRAÎNER UNE PERTE FINANCIÈRE";

export const STATE_LABELS: Record<StartupStageState, string> = {
  STOPPED: "Arrêté",
  STARTING: "Démarrage…",
  READY: "Prêt",
  RUNNING: "En marche",
  DEGRADED: "Dégradé",
  FAILED: "En échec",
  HALTED: "HALTED",
};

export function stateTone(state: StartupStageState): Tone {
  switch (state) {
    case "RUNNING":
    case "READY":
      return "profit";
    case "STARTING":
      return "info";
    case "DEGRADED":
      return "warning";
    case "FAILED":
    case "HALTED":
      return "loss";
    default:
      return "muted";
  }
}

export const STATE_NAMES: Record<AccountState, string> = {
  AUTONOMOUS: "AUTONOMOUS — le système trade seul",
  HALTED: "HALTED — entrées coupées",
};

export function accountStateTone(state: AccountState, realAccount = false): Tone {
  if (state === "HALTED" || realAccount) {
    return "loss";
  }
  return "profit";
}

/** What each state lets happen, in one line — shown under the current state. */
export const STATE_RIGHTS: Record<AccountState, string> = {
  AUTONOMOUS:
    "Le système prend ses positions seul, par la stratégie configurée et dans les limites du Risk Engine — tant que toutes les conditions sont vertes.",
  HALTED: "Aucune nouvelle entrée. Les positions ouvertes restent surveillées ; fermer reste possible à la main.",
};

/** The checks of § 2.2 by their id: the trader's words (the core's `label` is English). */
export const CHECK_LABELS: Record<string, string> = {
  python_core: "Cœur Python sain",
  database: "Base de données disponible",
  mt5_connected: "Connexion MT5 active",
  correct_account: "Compte identifié (le terminal est sur le bon compte)",
  symbols_available: "Symboles correctement résolus",
  risk_engine: "Risk Engine opérationnel",
  sizing_valid: "Calcul des lots valide",
  reconciliation: "Réconciliation terminée",
  kill_switch_available: "Kill switch disponible (agent)",
  heartbeat: "Agent MQL5 connecté, heartbeat valide",
  supervisor: "Superviseur sain",
  execution_engine: "Moteur d'exécution sain",
  strategy_valid: "Stratégie valide",
  position_management: "Gestion des sorties valide",
  no_critical_incident: "Aucun incident critique ouvert",
  account_limits_configured: "Limites de compte écrites par vous",
  market_data_fresh: "Données de marché fraîches",
  guardian_running: "Account Guardian opérationnel",
  no_unknown_commands: "Aucune commande UNKNOWN non résolue",
  risk_limits_loaded: "Limites jour/semaine et capital initial chargés",
  no_safety_block: "Aucun verrou ni blocage de sécurité",
  account_autonomous: "Compte en AUTONOMOUS (non arrêté, compte réel repris dans ce processus)",
  account_state: "État du compte",
  account: "Compte identifié",
  halted: "Système non arrêté",
};

export function checkLabel(id: string, fallback: string): string {
  return CHECK_LABELS[id] ?? fallback;
}

/** The sentence under the verdict. */
export function verdictLine(status: StartupStatus): string {
  if (status.halted) {
    return "Système arrêté (HALTED) : aucune nouvelle entrée. Reprenez-le (phrase de passe) pour qu'il trade de nouveau.";
  }
  if (status.state === "HALTED") {
    return "Compte réel arrêté dans ce processus : une personne le reprend, avec la phrase de passe.";
  }
  if (status.entriesAuthorized) {
    return "Le système peut prendre des positions (AUTONOMOUS) : toutes les conditions sont réunies.";
  }
  const missing = status.blockers.length;
  return `Aucune position ne sera prise : ${missing} condition${missing > 1 ? "s" : ""} non remplie${missing > 1 ? "s" : ""}.`;
}

export function runLine(status: StartupStatus): string | null {
  const run = status.run;
  if (!run) {
    return null;
  }
  switch (run.state) {
    case "RUNNING":
      return "Démarrage en cours…";
    case "DONE":
      return run.message;
    case "PARTIAL":
      return `Démarré avec réserve : ${run.message}`;
    case "BLOCKED":
      return `Démarrage bloqué : ${run.message}`;
  }
}

/** The pilot in one line (ADR 0043, 0044): it attaches and holds; whether a person paused it, and the last thing it did. */
export function autopilotLine(pilot: AutopilotStatus): string {
  if (pilot.pausedReason) {
    return `Pilote automatique en pause (${pilot.pausedReason}) : « Démarrer le système » le relance.`;
  }
  return `Pilote automatique · ${pilot.lastStep}`;
}
