import { StatusPill } from "@/components/ui/status-pill";
import type { StrategyVersionStatus } from "@/lib/api/generated";
import {
  authorBadge,
  authorizationBadge,
  BARS_MODE_BADGE,
  environmentBadge,
  sampleBadge,
  SYNTHETIC_BADGE,
  versionStatusBadge,
  type AuthorizationState,
  type BadgeView,
  type Environment,
} from "@/lib/badges/badges";

/**
 * The cockpit's badges (docs/strategy-platform/18 §4.3, lot H0). Words and tones come from `lib/badges/badges.ts`; these only draw them.
 * `EnvironmentBadge` and `AuthorizationBadge` are two components, used together wherever a deployment appears — use
 * `DeploymentBadges`, which draws both; `components/badges/badges.test.ts` refuses a file that draws one without the other.
 */
function Drawn({ view, kind }: { view: BadgeView; kind: string }) {
  return (
    <StatusPill tone={view.tone} className="whitespace-nowrap">
      <span title={view.title} data-badge={kind}>
        {view.label}
      </span>
    </StatusPill>
  );
}

export function EnvironmentBadge({ environment }: { environment: Environment }) {
  return <Drawn view={environmentBadge(environment)} kind="environment" />;
}

export function AuthorizationBadge({ authorization }: { authorization: AuthorizationState | null }) {
  return <Drawn view={authorizationBadge(authorization)} kind="authorization" />;
}

/** The two badges of a deployment, side by side (ADR 0049: environment and authorization are two dimensions). */
export function DeploymentBadges({
  environment,
  authorization,
}: {
  environment: Environment;
  authorization: AuthorizationState | null;
}) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <EnvironmentBadge environment={environment} />
      <AuthorizationBadge authorization={authorization} />
    </span>
  );
}

export function VersionStatusBadge({ status }: { status: StrategyVersionStatus }) {
  return <Drawn view={versionStatusBadge(status)} kind="version-status" />;
}

export function AuthorBadge({ author }: { author: string }) {
  return <Drawn view={authorBadge(author)} kind="author" />;
}

export function SampleBadge({ n, lowSample }: { n: number; lowSample: boolean }) {
  return <Drawn view={sampleBadge(n, lowSample)} kind="sample" />;
}

export function SyntheticBadge() {
  return <Drawn view={SYNTHETIC_BADGE} kind="synthetic" />;
}

export function BarsModeBadge() {
  return <Drawn view={BARS_MODE_BADGE} kind="bars-mode" />;
}
