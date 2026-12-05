import { describe, expect, it } from "vitest";
import type { AccountState, StartupStageState, StartupStatus } from "@/lib/api/generated";
import {
  autopilotLine,
  CHECK_LABELS,
  checkLabel,
  accountStateTone,
  REAL_ACCOUNT_BANNER,
  runLine,
  START_LABEL,
  STATE_LABELS,
  STATE_NAMES,
  STATE_RIGHTS,
  stateTone,
  verdictLine,
} from "./startup";

const status = (changes: Partial<StartupStatus> = {}): StartupStatus =>
  ({
    evaluatedAt: "2026-11-02T15:00:00Z",
    run: null,
    stages: [],
    checks: [],
    checksGreen: true,
    blockers: [],
    state: "AUTONOMOUS",
    halted: false,
    haltedReason: null,
    entriesAuthorized: false,
    entriesReason: "",
    realAccount: false,
    realAccountBanner: null,
    account: null,
    canStart: true,
    canResume: false,
    ...changes,
  }) as StartupStatus;

describe("the fixed words", () => {
  it("keeps the labels of the mission word for word", () => {
    expect(START_LABEL).toBe("DÉMARRER LE SYSTÈME");
    expect(REAL_ACCOUNT_BANNER).toBe("COMPTE RÉEL — LES ORDRES PEUVENT ENTRAÎNER UNE PERTE FINANCIÈRE");
  });

  it("has a word and a tone for each of the seven states", () => {
    const states: StartupStageState[] = ["STOPPED", "STARTING", "READY", "RUNNING", "DEGRADED", "FAILED", "HALTED"];
    for (const state of states) {
      expect(STATE_LABELS[state]).toBeTruthy();
      expect(stateTone(state)).toBeTruthy();
    }
    expect(stateTone("FAILED")).toBe("loss");
    expect(stateTone("RUNNING")).toBe("profit");
    expect(stateTone("DEGRADED")).toBe("warning");
  });
});

describe("the two states (ADR 0044)", () => {
  const states: AccountState[] = ["AUTONOMOUS", "HALTED"];

  it("names and describes both", () => {
    for (const state of states) {
      expect(STATE_NAMES[state]).toContain(state);
      expect(STATE_RIGHTS[state].length).toBeGreaterThan(10);
    }
  });

  it("paints a halt and real money red", () => {
    expect(accountStateTone("HALTED")).toBe("loss");
    expect(accountStateTone("AUTONOMOUS", true)).toBe("loss");
    expect(accountStateTone("AUTONOMOUS")).toBe("profit");
    expect(STATE_RIGHTS.HALTED).toContain("fermer reste possible");
  });
});

describe("checks", () => {
  it("words the conditions of the mission, and falls back on the core's label", () => {
    expect(checkLabel("market_data_fresh", "x")).toBe("Données de marché fraîches");
    expect(checkLabel("brand_new_check", "From the core")).toBe("From the core");
    for (const id of ["heartbeat", "guardian_running", "no_unknown_commands", "risk_limits_loaded", "account_autonomous"]) {
      expect(CHECK_LABELS[id]).toBeTruthy();
    }
  });
});

describe("verdictLine", () => {
  it("says a position can be taken only when the core says so", () => {
    expect(verdictLine(status({ entriesAuthorized: true }))).toContain("peut prendre des positions");
  });

  it("explains a halt, a real account waiting for a person and a missing condition", () => {
    expect(verdictLine(status({ halted: true, state: "HALTED" }))).toContain("HALTED");
    expect(verdictLine(status({ state: "HALTED", realAccount: true }))).toContain("phrase de passe");
    const blocked = verdictLine(status({ blockers: ["heartbeat", "market_data_fresh"] }));
    expect(blocked).toBe("Aucune position ne sera prise : 2 conditions non remplies.");
  });
});

describe("runLine", () => {
  it("is nothing before a run, and says what happened after", () => {
    expect(runLine(status())).toBeNull();
    const run = {
      runId: "r",
      startedAt: "",
      finishedAt: null,
      currentStage: null,
      accountState: null,
      blockedOn: [] as string[],
    };
    expect(runLine(status({ run: { ...run, state: "RUNNING", message: "" } }))).toBe("Démarrage en cours…");
    expect(runLine(status({ run: { ...run, state: "BLOCKED", message: "no account" } }))).toBe("Démarrage bloqué : no account");
    expect(runLine(status({ run: { ...run, state: "PARTIAL", message: "held back" } }))).toContain("réserve");
    expect(runLine(status({ run: { ...run, state: "DONE", message: "running: AUTONOMOUS" } }))).toBe("running: AUTONOMOUS");
  });
});

describe("autopilotLine", () => {
  const pilot = { active: true, pausedReason: null, lastStep: "attached exness-1", lastStepAt: null };
  it("says what the pilot last did", () => {
    expect(autopilotLine(pilot)).toBe("Pilote automatique · attached exness-1");
  });
  it("says a person paused it, and how to resume", () => {
    expect(autopilotLine({ ...pilot, active: false, pausedReason: "a person halted the system" })).toContain("en pause");
  });
});
