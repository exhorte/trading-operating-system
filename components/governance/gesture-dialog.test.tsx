// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { GestureDialog } from "./gesture-dialog";

afterEach(cleanup);

const ACT = ["Opération : enregistrer les règles du compte Démo (acc_1)", "Risque par trade : 0,5 % → 0,4 %"];

function open(run: (passphrase: string) => Promise<void>, onOpenChange = vi.fn()) {
  render(<GestureDialog open onOpenChange={onOpenChange} title="Nouvelles limites" act={ACT} run={run} />);
  const field = screen.getByLabelText("Phrase secrète") as HTMLInputElement;
  const confirm = screen.getByRole("button", { name: "Confirmer avec la phrase" }) as HTMLButtonElement;
  return { field, confirm, onOpenChange };
}

describe("the strengthened gesture dialog (18 §6.3)", () => {
  it("shows the exact act before anything is sent", () => {
    open(vi.fn());
    const shown = screen.getByTestId("gesture-act");
    for (const line of ACT) {
      expect(shown.textContent).toContain(line);
    }
  });

  it("sends nothing without a passphrase", async () => {
    const run = vi.fn(async () => {});
    const { confirm } = open(run);
    expect(confirm.disabled).toBe(true);
    await act(async () => {
      fireEvent.submit(confirm.closest("form") as HTMLFormElement);
    });
    expect(run).not.toHaveBeenCalled();
  });

  it("is masked, never prefilled, and not named like a password field", () => {
    const { field } = open(vi.fn());
    expect(field.type).toBe("password");
    expect(field.getAttribute("autocomplete")).toBe("off");
    expect(field.name).not.toMatch(/password/i);
    expect(field.value).toBe("");
  });

  it("hands the passphrase over once, empties the field, and closes when the act went through", async () => {
    const run = vi.fn(async () => {});
    const { field, confirm, onOpenChange } = open(run);
    fireEvent.change(field, { target: { value: "ma phrase" } });
    await act(async () => {
      fireEvent.click(confirm);
    });
    expect(run).toHaveBeenCalledExactlyOnceWith("ma phrase");
    expect(field.value).toBe("");
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("shows a refusal with the core's code and never retries it", async () => {
    const run = vi.fn(async () => {
      throw new ApiError(403, "gesture_locked", "cinq refus en quinze minutes");
    });
    const { field, confirm, onOpenChange } = open(run);
    fireEvent.change(field, { target: { value: "mauvaise" } });
    await act(async () => {
      fireEvent.click(confirm);
    });
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("gesture_locked");
    expect(alert.textContent).toContain("cinq refus en quinze minutes");
    expect(run).toHaveBeenCalledTimes(1);
    expect(field.value).toBe("");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
  });
});
