/**
 * The strengthened gesture, seen from the cockpit (ADR 0052, docs/strategy-platform/18 §6.3, lot H0).
 *
 * 1. The act is named exactly as the core will check it: `op` is the route template (`"POST /api/accounts/{account_id}/rules"`),
 *    `target` the real path, `payloadSha256` the SHA-256 of the **exact bytes** of the body that will be sent (`serializeBody` of the client,
 *    the function it sends the body with).
 * 2. The passphrase goes to `POST /api/governance/gestures` only, which returns a proof valid 120 s for that act.
 * 3. The act is then sent with the proof in `X-TradingOS-Gesture`; the passphrase never travels with it, and is not kept.
 *
 * Nothing here retries a refused gesture (18 §6.2): `gesture_invalid`, `gesture_expired`, `gesture_locked`, `passphrase_not_set` and
 * `gesture_required` reach the dialog as they are.
 */

import { buildUrl, serializeBody, type CallArgs, type Response } from "@/lib/api/client";
import { OPERATIONS, type OperationId } from "@/lib/api/generated";

/** SHA-256 in lowercase hex, by the platform's own Web Crypto (a browser on 127.0.0.1 is a secure context; Node has it too). */
export async function sha256Hex(text: string): Promise<string> {
  const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export interface GestureAct {
  /** `"METHOD /api/…/{param}"`, the route template. */
  op: string;
  /** The real path, parameters filled in and encoded as the client encodes them. */
  target: string;
  payloadSha256: string;
}

/** The act an operation call is, for the gesture: what the core recomputes from the request it receives. */
export async function actOf(operation: OperationId, path: Record<string, string> | undefined, body: unknown): Promise<GestureAct> {
  const { method, path: template } = OPERATIONS[operation];
  return {
    op: `${method} ${template}`,
    target: buildUrl("", operation, path),
    payloadSha256: await sha256Hex(serializeBody(body)),
  };
}

/** The codes of a refused gesture, each with the sentence the dialog shows under the core's own message. */
export const GESTURE_REFUSALS: Record<string, string> = {
  gesture_required: "Cette action demande la phrase secrète.",
  gesture_invalid: "Phrase refusée, ou preuve qui ne correspond pas à cet acte.",
  gesture_expired: "La preuve a expiré (120 s) : recommencez.",
  gesture_locked: "Trop de refus en quinze minutes : le geste est bloqué un moment.",
  passphrase_not_set: "Aucune phrase secrète n'est définie : python -m trading_os governance set-passphrase.",
};

type Caller = <K extends OperationId>(operation: K, args: CallArgs<K>) => Promise<Response<K>>;

/**
 * Make the gesture, then send the act with its proof. `call` is the cockpit's client (injected, so a fake core tests this). The
 * passphrase is read once, here, and handed to nobody else.
 */
export async function sendWithGesture<K extends OperationId>(
  call: Caller,
  operation: K,
  args: CallArgs<K>,
  passphrase: string,
): Promise<Response<K>> {
  const { path, body } = args as { path?: Record<string, string>; body?: unknown };
  const act = await actOf(operation, path, body);
  const proof = await call("governance_make_gesture", { body: { ...act, passphrase } } as CallArgs<"governance_make_gesture">);
  return call(operation, { ...args, gesture: proof.gestureId });
}
