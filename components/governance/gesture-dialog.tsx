"use client";

import { useId, useState } from "react";
import { KeyRound } from "lucide-react";
import { isApiError } from "@/lib/api/client";
import { GESTURE_REFUSALS } from "@/lib/gestures/gesture";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

interface Refusal {
  code: string;
  message: string;
}

function refusalOf(error: unknown): Refusal {
  if (isApiError(error)) {
    return { code: error.code, message: error.message };
  }
  return { code: "client_error", message: error instanceof Error ? error.message : String(error) };
}

/**
 * The strengthened gesture's dialog (docs/strategy-platform/18 §6.3, ADR 0052, lot H0).
 *
 * It shows the act in plain words (`act`, one line each: operation, target, content), asks for the passphrase and hands it to `run`,
 * which makes the gesture and sends the act (`sendWithGesture`). The field is masked, never prefilled (`autoComplete="off"`, not named
 * `password`), and emptied as soon as the passphrase is handed over: it is not kept after the send. Nothing is sent while it is empty.
 * A refusal is shown with the core's code and message, never retried. There is no such dialog for a brake (halt, stop, revoke).
 */
export function GestureDialog({
  open,
  onOpenChange,
  title,
  act,
  confirmLabel = "Confirmer avec la phrase",
  run,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  /** The act, exactly: what, on what, with which content. */
  act: string[];
  confirmLabel?: string;
  run: (passphrase: string) => Promise<void>;
}) {
  const fieldId = useId();
  const [passphrase, setPassphrase] = useState("");
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);

  function close(next: boolean) {
    if (!next) {
      setPassphrase("");
      setRefusal(null);
    }
    onOpenChange(next);
  }

  async function submit() {
    if (busy || passphrase.length === 0) {
      return;
    }
    const phrase = passphrase;
    setPassphrase(""); // not kept once handed over, whatever the answer
    setBusy(true);
    setRefusal(null);
    try {
      await run(phrase);
      close(false);
    } catch (error) {
      setRefusal(refusalOf(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <KeyRound className="size-4" aria-hidden="true" />
            {title}
          </DialogTitle>
          <DialogDescription>Geste renforcé : la phrase secrète vaut pour cet acte seul, pendant 120 secondes.</DialogDescription>
        </DialogHeader>

        <ul className="flex flex-col gap-1 rounded-lg border bg-muted/40 px-3.5 py-3 text-sm" data-testid="gesture-act">
          {act.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>

        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <label htmlFor={fieldId} className="text-sm font-medium">
            Phrase secrète
          </label>
          <input
            id={fieldId}
            name="gesture-phrase"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={passphrase}
            onChange={(event) => setPassphrase(event.target.value)}
            disabled={busy}
            className="h-9 rounded-md border bg-background px-3 text-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40"
          />

          {refusal && (
            <div role="alert" className="rounded-lg border border-destructive/40 px-3.5 py-3 text-sm">
              <p>
                <code className="font-mono text-xs">{refusal.code}</code> — {refusal.message}
              </p>
              {GESTURE_REFUSALS[refusal.code] && <p className="mt-1 text-muted-foreground">{GESTURE_REFUSALS[refusal.code]}</p>}
            </div>
          )}

          <DialogFooter>
            <button
              type="button"
              onClick={() => close(false)}
              className="h-9 rounded-md border px-3 text-sm hover:bg-muted"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={busy || passphrase.length === 0}
              className="h-9 rounded-md bg-primary px-3 text-sm font-medium text-primary-foreground disabled:opacity-50"
            >
              {busy ? "Envoi…" : confirmLabel}
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
