"use client";

import { useState } from "react";
import Link from "next/link";
import { CircleCheck, CircleX, ExternalLink, Loader2, OctagonPause, Play, ShieldCheck, Wallet } from "lucide-react";
import { cn } from "cn";
import { call } from "@/lib/api/client";
import { useApi } from "@/lib/api/use-api";
import type { StartupStatus } from "@/lib/api/generated";
import { sendWithGesture } from "@/lib/gestures/gesture";
import {
  accountStateTone,
  checkLabel,
  REAL_ACCOUNT_BANNER,
  runLine,
  START_LABEL,
  STATE_LABELS,
  STATE_NAMES,
  STATE_RIGHTS,
  stateTone,
  verdictLine,
} from "@/lib/cockpit/startup";
import { GestureDialog } from "@/components/governance/gesture-dialog";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/panel";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusPill } from "@/components/ui/status-pill";

const POLL_MS = 1500;
const messageOf = (error: unknown): string => (error instanceof Error ? error.message : "Opération impossible.");

/** The core's picture of the start-up, kept fresh. `null` until the first answer. */
function useStartup() {
  return useApi("system_startup_status", {}, { pollMs: POLL_MS });
}

function RealAccountBanner() {
  return (
    <p role="alert" className="rounded-lg bg-destructive px-4 py-2.5 text-sm font-semibold text-destructive-foreground">
      {REAL_ACCOUNT_BANNER}
    </p>
  );
}

// ----------------------------------------------------------------------------------------------------- the start button

/**
 * « DÉMARRER LE SYSTÈME » — starts the trading system: verifies each component and reconciles with MT5. It sends no order itself; the
 * account is AUTONOMOUS (ADR 0044) and its entries wait for every condition to be green. A halted system is resumed by a person, with
 * the passphrase, on the Démarrage screen.
 */
export function StartSystemButton({ size = "default", className }: { size?: "default" | "sm" | "lg"; className?: string }) {
  const startup = useStartup();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const status = startup.data;
  const running = status?.run?.state === "RUNNING";
  const alreadyUp = status !== null && status.run !== null && status.run.state !== "BLOCKED" && !status.halted;

  async function start() {
    setOpen(true);
    if (alreadyUp || running) {
      return; // nothing to start: show where things stand
    }
    setBusy(true);
    setError(null);
    try {
      await call("system_startup_begin", { body: {} });
      startup.refresh();
    } catch (failure) {
      setError(messageOf(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button type="button" size={size} className={cn("font-semibold tracking-wide", className)} onClick={() => void start()} disabled={busy}>
        {busy || running ? <Loader2 className="animate-spin" aria-hidden="true" /> : <Play aria-hidden="true" />}
        {alreadyUp ? "SYSTÈME DÉMARRÉ — VOIR L'ÉTAT" : START_LABEL}
      </Button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-xl">
          <SheetHeader>
            <SheetTitle>{START_LABEL}</SheetTitle>
            <SheetDescription>
              Vérifie chaque composant et réconcilie avec MT5. Le compte est AUTONOMOUS : ses entrées attendent que toutes les conditions soient vertes.
            </SheetDescription>
          </SheetHeader>
          <div className="flex flex-col gap-4 px-4 pb-6">
            {error && (
              <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
                {error}
              </p>
            )}
            {status ? <StatusBody status={status} /> : <Skeleton className="h-64 rounded-xl" />}
            <Button asChild variant="outline" size="sm" className="self-start">
              <Link href="/system" onClick={() => setOpen(false)}>
                <ExternalLink aria-hidden="true" />
                Écran Système : conditions, compte, état
              </Link>
            </Button>
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}

// ----------------------------------------------------------------------------------------------------- the pieces

function StateBlock({ status }: { status: StartupStatus }) {
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <StatusPill tone={accountStateTone(status.state, status.realAccount)} pulse={status.state === "HALTED"}>
          {STATE_NAMES[status.state]}
        </StatusPill>
        {status.haltedReason && <span className="text-xs text-muted-foreground [overflow-wrap:anywhere]">{status.haltedReason}</span>}
      </div>
      <p className="text-sm text-muted-foreground">{STATE_RIGHTS[status.state]}</p>
      <p className={cn("text-sm font-medium", status.entriesAuthorized ? "text-success" : "text-foreground")}>{verdictLine(status)}</p>
      {runLine(status) && (
        <p
          className={cn(
            "text-sm",
            status.run?.state === "BLOCKED" ? "text-destructive" : status.run?.state === "PARTIAL" ? "text-warning" : "text-muted-foreground",
          )}
        >
          {runLine(status)}
        </p>
      )}
    </div>
  );
}

function StageList({ status }: { status: StartupStatus }) {
  return (
    <ol className="flex flex-col divide-y rounded-lg border">
      {status.stages.map((stage) => (
        <li key={stage.stageId} className="flex items-start gap-3 px-3 py-2.5">
          <span className="mt-0.5 w-5 shrink-0 text-right text-xs tabular-nums text-muted-foreground">{stage.order}</span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium">{stage.label}</p>
            <p className="text-xs leading-snug text-muted-foreground [overflow-wrap:anywhere]">{stage.detail}</p>
          </div>
          <StatusPill tone={stateTone(stage.state)} pulse={stage.state === "STARTING"}>
            {STATE_LABELS[stage.state]}
          </StatusPill>
        </li>
      ))}
    </ol>
  );
}

function ChecksList({ status }: { status: StartupStatus }) {
  const red = status.checks.filter((c) => !c.ok);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted-foreground">
        {red.length === 0
          ? "Les 22 conditions sont réunies."
          : `${red.length} condition${red.length > 1 ? "s" : ""} sur ${status.checks.length} non remplie${red.length > 1 ? "s" : ""} — tant que l'une manque, aucune position n'est prise.`}
      </p>
      <ul className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
        {[...red, ...status.checks.filter((c) => c.ok)].map((c) => (
          <li key={c.checkId} className="flex items-start gap-2 text-sm">
            {c.ok ? (
              <CircleCheck className="mt-0.5 size-4 shrink-0 text-success" aria-label="Au vert" />
            ) : (
              <CircleX className="mt-0.5 size-4 shrink-0 text-destructive" aria-label="Bloquant" />
            )}
            <span className="min-w-0">
              <span className={cn(!c.ok && "font-medium")}>{checkLabel(c.checkId, c.label)}</span>
              {!c.ok && <span className="block text-xs text-muted-foreground [overflow-wrap:anywhere]">{c.detail}</span>}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AccountCard({ status }: { status: StartupStatus }) {
  const a = status.account;
  if (!a) {
    return (
      <p className="text-sm text-muted-foreground">
        Aucun compte sélectionné. Enregistrez et connectez un compte dans{" "}
        <Link href="/settings" className="underline underline-offset-4">
          Settings
        </Link>{" "}
        (le mot de passe reste dans MT5 : il ne passe jamais par le cockpit).
      </p>
    );
  }
  const rows: [string, React.ReactNode][] = [
    ["Fournisseur", a.provider],
    ["Serveur MT5", a.server],
    ["Compte sélectionné", `${a.name} · ${a.loginMasked}`],
    ["Type", <StatusPill key="env" tone={a.environment === "LIVE" ? "loss" : "info"}>{a.environment === "LIVE" ? "Réel" : a.environment === "DEMO" ? "Démo" : "Simulé"}</StatusPill>],
    ["Devise", a.currency],
    ["Balance", a.balance === null ? "—" : a.balance.toFixed(2)],
    ["Equity", a.equity === null ? "—" : a.equity.toFixed(2)],
    ["Connexion", <StatusPill key="conn" tone={a.connected ? "profit" : "warning"}>{a.connected ? "Connecté" : a.status}</StatusPill>],
    ["Autorisation de trading", a.tradingEnabled ? "Activée" : "Désactivée par vous"],
    ["Agent MQL5", a.agentConnected ? (a.agentTradable === false ? "Connecté — compte non listé pour trader" : "Connecté") : "Non connecté"],
    ["Terminal : trading autorisé", a.terminalTradeAllowed === null ? "—" : a.terminalTradeAllowed ? "Oui" : "Non"],
  ];
  return (
    <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
      {rows.map(([label, value]) => (
        <div key={label} className="flex items-baseline justify-between gap-3 border-b border-dashed pb-1.5">
          <dt className="text-muted-foreground">{label}</dt>
          <dd className="min-w-0 truncate text-right font-medium">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Actions({ status, onChanged }: { status: StartupStatus; onChanged: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const running = status.run?.state === "RUNNING";
  const accountId = status.account?.accountId ?? null;

  async function act(name: string, work: () => Promise<unknown>) {
    setBusy(name);
    setError(null);
    try {
      await work();
      onChanged();
    } catch (failure) {
      setError(messageOf(failure));
    } finally {
      setBusy(null);
    }
  }

  /** Run by the gesture dialog: a refusal stays in the dialog, with the core's code. */
  async function resume(passphrase: string) {
    if (accountId === null) {
      return;
    }
    await sendWithGesture(call, "account_state_resume", { path: { account_id: accountId }, body: { reason: "resumed from the cockpit" } }, passphrase);
    setAsking(false);
    onChanged();
  }

  return (
    <div className="flex flex-col gap-3">
      {error && (
        <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          disabled={!status.canStart || running || busy !== null}
          onClick={() => void act("start", () => call("system_startup_begin", { body: {} }))}
          className="font-semibold tracking-wide"
        >
          {busy === "start" || running ? <Loader2 className="animate-spin" aria-hidden="true" /> : <Play aria-hidden="true" />}
          {START_LABEL}
        </Button>
        {accountId !== null && status.state === "AUTONOMOUS" && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={busy !== null}
            title="Arrêt d'urgence : plus aucune entrée, le kill switch de l'agent est tiré. Rien n'est fermé."
            onClick={() =>
              void act("halt", () => call("account_state_halt", { path: { account_id: accountId }, body: { reason: "halted from the cockpit" } }))
            }
          >
            <OctagonPause aria-hidden="true" />
            Arrêter (HALT)
          </Button>
        )}
        {accountId !== null && status.canResume && (
          <Button type="button" variant={status.realAccount ? "destructive" : "secondary"} size="sm" disabled={busy !== null} onClick={() => setAsking(true)}>
            <ShieldCheck aria-hidden="true" />
            {status.realAccount ? "Reprendre ce compte réel" : "Reprendre (AUTONOMOUS)"}
          </Button>
        )}
      </div>
      <p className="text-xs text-muted-foreground">
        Deux gestes distincts, jamais fusionnés : arrêter les entrées (HALT) et — à part — fermer toutes les positions. Reprendre demande la
        phrase de passe ; un compte réel reste arrêté après chaque redémarrage du cœur, jusqu&apos;à ce qu&apos;une personne le reprenne.
      </p>
      <GestureDialog
        open={asking}
        onOpenChange={setAsking}
        title={status.realAccount ? "Reprendre un compte réel" : "Reprendre le système"}
        act={[
          `Opération : reprendre le compte ${status.account?.name ?? ""} (${accountId ?? "—"}) en AUTONOMOUS`,
          status.realAccount ? "Compte réel : le système pourra engager de l'argent réel, dans les limites du Risk Engine." : "Compte démo.",
        ]}
        confirmLabel="Reprendre avec la phrase"
        run={resume}
      />
    </div>
  );
}

// ----------------------------------------------------------------------------------------------------- compositions

function StatusBody({ status }: { status: StartupStatus }) {
  return (
    <div className="flex flex-col gap-4">
      {status.realAccountBanner && <RealAccountBanner />}
      <StateBlock status={status} />
      <StageList status={status} />
    </div>
  );
}

/** The whole Démarrage screen: where things stand, what blocks, the account, and the gestures that move the system (start, halt, resume). */
export function StartupScreen() {
  const startup = useStartup();
  const status = startup.data;

  if (!status) {
    return startup.error ? (
      <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive">
        {startup.error.message}
      </p>
    ) : (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-40 rounded-xl" />
        <Skeleton className="h-96 rounded-xl" />
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      {status.realAccountBanner && <RealAccountBanner />}
      <Panel title="Où en est le système" description="Treize étapes, chacune vérifiée par le cœur — pas supposée." icon={Play}>
        <div className="flex flex-col gap-4">
          <StateBlock status={status} />
          <Actions status={status} onChanged={startup.refresh} />
        </div>
      </Panel>
      <Panel title="Étapes du démarrage" description="Application, services, base, terminal, compte, agent, réconciliation, moteurs, état du compte.">
        <StageList status={status} />
      </Panel>
      <Panel
        title="Conditions avant toute position"
        description="Seize contrôles de préparation du cœur + six propres au démarrage."
        icon={CircleCheck}
      >
        <ChecksList status={status} />
      </Panel>
      <Panel
        title="Compte et connexion"
        description="Détecté depuis le terminal MT5 : aucun identifiant n'est demandé ici ni affiché en entier."
        icon={Wallet}
      >
        <AccountCard status={status} />
      </Panel>
    </div>
  );
}
