import { describe, expect, it } from "vitest";
import { authorBadge, authorizationBadge, environmentBadge, sampleBadge, versionStatusBadge } from "./badges";

const NOW = new Date("2026-12-05T12:00:00Z");

describe("badges", () => {
  it("gives LIVE the destructive tone, DEMO the warning one, and every simulated environment info", () => {
    expect(environmentBadge("LIVE").tone).toBe("loss");
    expect(environmentBadge("DEMO").tone).toBe("warning");
    for (const env of ["BACKTEST", "SIMULATION", "PAPER"] as const) {
      expect(environmentBadge(env)).toMatchObject({ label: env, tone: "info" });
    }
  });

  it("says what an authorization is: none, until when, expired, revoked", () => {
    expect(authorizationBadge(null, NOW).label).toBe("aucune autorisation");
    expect(authorizationBadge({ environment: "DEMO", expiresAt: "2026-12-26T00:00:00Z" }, NOW).label).toBe(
      "DEMO jusqu'au 2026-12-26",
    );
    expect(authorizationBadge({ environment: "LIVE", expiresAt: "2026-12-01T00:00:00Z" }, NOW)).toMatchObject({
      label: "LIVE expirée",
      tone: "warning",
    });
    expect(
      authorizationBadge({ environment: "LIVE", expiresAt: "2026-12-26T00:00:00Z", revokedAt: "2026-12-04T00:00:00Z" }, NOW),
    ).toMatchObject({ label: "LIVE révoquée", tone: "loss" });
  });

  it("always shows a measure's n, and marks a small sample", () => {
    expect(sampleBadge(240, false).label).toBe("n = 240");
    expect(sampleBadge(12, true)).toMatchObject({ label: "n = 12 · petit échantillon", tone: "warning" });
  });

  it("names an agent author as such", () => {
    expect(authorBadge("agent:research-01")).toMatchObject({ label: "agent:research-01", tone: "info" });
    expect(authorBadge("human:exhorte").label).toBe("exhorte");
    expect(versionStatusBadge("APPROVED").tone).toBe("profit");
  });
});
