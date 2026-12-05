import { createHash } from "node:crypto";
import { describe, expect, it, vi } from "vitest";
import { ApiError, createClient, serializeBody } from "@/lib/api/client";
import { actOf, sendWithGesture, sha256Hex } from "./gesture";

const RULES = { riskProfile: { configured: true, riskPercent: 0.5 }, note: "é" };

describe("the act a gesture is made for", () => {
  it("is the route template, the real path and the SHA-256 of the exact body bytes the client sends", async () => {
    const act = await actOf("accounts_request_rules", { account_id: "acc/1" }, RULES);
    expect(act.op).toBe("POST /api/accounts/{account_id}/rules");
    expect(act.target).toBe("/api/accounts/acc%2F1/rules");
    expect(act.payloadSha256).toBe(createHash("sha256").update(Buffer.from(serializeBody(RULES), "utf8")).digest("hex"));
  });

  it("fingerprints an absent body as the empty string, as the core does", async () => {
    expect(await sha256Hex("")).toBe("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  });
});

describe("sending an act with a gesture", () => {
  it("asks for the proof first, then sends the act with the proof in the header and the very bytes it fingerprinted", async () => {
    const seen: { url: string; headers: Record<string, string>; body: string | undefined }[] = [];
    const fetchImpl = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
      seen.push({ url: String(url), headers: init?.headers as Record<string, string>, body: init?.body as string | undefined });
      if (String(url).endsWith("/api/governance/gestures")) {
        return new Response(JSON.stringify({ gestureId: "ges_1", expiresAt: "2026-12-05T10:00:00Z" }), { status: 201 });
      }
      return new Response(JSON.stringify({ versionId: "v2", deferred: false }), { status: 201 });
    });
    const client = createClient({ baseUrl: "http://core", fetchImpl, getToken: async () => "tok" });

    await sendWithGesture(client.call, "accounts_request_rules", { path: { account_id: "a1" }, body: RULES as never }, "phrase");

    expect(seen.map((s) => s.url)).toEqual(["http://core/api/governance/gestures", "http://core/api/accounts/a1/rules"]);
    const gesture = JSON.parse(seen[0].body ?? "{}");
    expect(gesture).toMatchObject({ op: "POST /api/accounts/{account_id}/rules", target: "/api/accounts/a1/rules", passphrase: "phrase" });
    expect(gesture.payloadSha256).toBe(createHash("sha256").update(seen[1].body ?? "").digest("hex"));
    expect(seen[1].headers["X-TradingOS-Gesture"]).toBe("ges_1");
    expect(seen[1].body).not.toContain("phrase"); // the passphrase never travels with the act
    expect(seen[0].headers["X-TradingOS-Gesture"]).toBeUndefined();
  });

  it("never sends the act when the gesture is refused, and does not retry it", async () => {
    const call = vi.fn(async (operation: string) => {
      if (operation === "governance_make_gesture") {
        throw new ApiError(403, "gesture_invalid", "phrase refusée");
      }
      return {};
    });
    await expect(
      sendWithGesture(call as never, "accounts_request_rules", { path: { account_id: "a1" }, body: RULES as never }, "wrong"),
    ).rejects.toMatchObject({ code: "gesture_invalid" });
    expect(call).toHaveBeenCalledTimes(1);
  });
});
