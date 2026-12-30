export type RouteTarget = "aws" | "gcp" | "quarantine" | "blocked";

export interface CohortRule {
  tenant: string;
  endpoint?: string | null;
  cohort: "trusted" | "untrusted" | "all";
  mode: "throttle" | "quarantine" | "block";
  max_rpm?: number | null;
}

export interface RouterConfig {
  policy_version: number;
  weights: { aws: number; gcp: number };
  quarantine_threshold: number;
  hard_block_threshold: number;
  quarantine_max_concurrency: number;
  degraded_endpoints: string[];
  cohort_rules?: CohortRule[];
  canary_pct: number;
  canary_weights?: { aws: number; gcp: number } | null;
}

export interface RouteDecisionInput {
  requestId: string;
  endpoint: string;
  legitimacyScore: number;
  residencyTag?: string;
  tenant?: string;
  identityHash?: string;
  requestsPerMin?: number;
  sampleUnit?: number; // deterministic [0, 1) value for testing / hashing
}

export interface RouteDecision {
  target: RouteTarget;
  degraded: boolean;
  canaryApplied: boolean;
  policyVersion: number;
  reason: string;
}

export const DEFAULT_ROUTER_CONFIG: RouterConfig = {
  policy_version: 1,
  weights: { aws: 50, gcp: 50 },
  quarantine_threshold: 0.45,
  hard_block_threshold: 0.15,
  quarantine_max_concurrency: 5,
  degraded_endpoints: [],
  cohort_rules: [],
  canary_pct: 0,
  canary_weights: null,
};

function deterministicUnit(id: string): number {
  let hash = 2166136261;
  for (let i = 0; i < id.length; i++) {
    hash ^= id.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0) / 4294967296;
}

export class WeightedRouter {
  private config: RouterConfig;
  private trustedIdentities: Set<string> = new Set();

  constructor(initialConfig?: Partial<RouterConfig>) {
    this.config = {
      ...DEFAULT_ROUTER_CONFIG,
      ...initialConfig,
      weights: { ...DEFAULT_ROUTER_CONFIG.weights, ...(initialConfig?.weights ?? {}) },
      cohort_rules: initialConfig?.cohort_rules ? [...initialConfig.cohort_rules] : [],
    };
  }

  public getConfig(): RouterConfig {
    return this.config;
  }

  public updateConfig(next: RouterConfig): void {
    this.config = {
      ...DEFAULT_ROUTER_CONFIG,
      ...next,
      cohort_rules: next.cohort_rules ? [...next.cohort_rules] : [],
    };
  }

  public setTrustedIdentities(hashes: string[]): void {
    this.trustedIdentities = new Set(hashes);
  }

  public trustedCount(): number {
    return this.trustedIdentities.size;
  }

  private matchCohortRule(input: RouteDecisionInput, isTrusted: boolean): CohortRule | undefined {
    const rules = this.config.cohort_rules ?? [];
    const cohort = isTrusted ? "trusted" : "untrusted";
    const tenant = input.tenant ?? "anonymous";
    for (const rule of rules) {
      if (rule.tenant !== "*" && rule.tenant !== tenant) continue;
      if (rule.endpoint != null && rule.endpoint !== input.endpoint) continue;
      if (rule.cohort !== "all" && rule.cohort !== cohort) continue;
      return rule;
    }
    return undefined;
  }

  public decide(input: RouteDecisionInput): RouteDecision {
    const score = Math.max(0, Math.min(1, input.legitimacyScore));
    const unit = input.sampleUnit ?? deterministicUnit(input.requestId);

    // Cohort-scoped rules (PARR) take precedence before global score thresholds
    const isTrusted = input.identityHash ? this.trustedIdentities.has(input.identityHash) : false;
    const matchedRule = this.matchCohortRule(input, isTrusted);
    if (matchedRule) {
      if (matchedRule.mode === "block") {
        return {
          target: "blocked",
          degraded: false,
          canaryApplied: false,
          policyVersion: this.config.policy_version,
          reason: `cohort_rule_block_${matchedRule.cohort}`,
        };
      }
      if (matchedRule.mode === "throttle") {
        const cap = matchedRule.max_rpm ?? 60;
        if ((input.requestsPerMin ?? 0) > cap) {
          return {
            target: "blocked",
            degraded: false,
            canaryApplied: false,
            policyVersion: this.config.policy_version,
            reason: `cohort_rule_throttle_${matchedRule.cohort}_rpm_gt_${cap}`,
          };
        }
      }
      if (matchedRule.mode === "quarantine") {
        return {
          target: "quarantine",
          degraded: true,
          canaryApplied: false,
          policyVersion: this.config.policy_version,
          reason: `cohort_rule_quarantine_${matchedRule.cohort}`,
        };
      }
    }

    if (score < this.config.hard_block_threshold) {
      return {
        target: "blocked",
        degraded: false,
        canaryApplied: false,
        policyVersion: this.config.policy_version,
        reason: `score_${score.toFixed(2)}_below_hard_block_${this.config.hard_block_threshold}`,
      };
    }

    if (score < this.config.quarantine_threshold) {
      return {
        target: "quarantine",
        degraded: true,
        canaryApplied: false,
        policyVersion: this.config.policy_version,
        reason: `score_${score.toFixed(2)}_below_quarantine_${this.config.quarantine_threshold}`,
      };
    }

    // Residency constraint enforcement (e.g. "eu-gcp" or "in-aws" or "gcp-only")
    const residency = (input.residencyTag ?? "global").toLowerCase();
    if (residency === "gcp-only" || residency === "eu") {
      return {
        target: "gcp",
        degraded: this.config.degraded_endpoints.includes(input.endpoint),
        canaryApplied: false,
        policyVersion: this.config.policy_version,
        reason: `residency_${residency}`,
      };
    }
    if (residency === "aws-only") {
      return {
        target: "aws",
        degraded: this.config.degraded_endpoints.includes(input.endpoint),
        canaryApplied: false,
        policyVersion: this.config.policy_version,
        reason: `residency_${residency}`,
      };
    }

    // Staged canary slice routing
    let activeWeights = this.config.weights;
    let canaryApplied = false;
    if (this.config.canary_pct > 0 && this.config.canary_weights) {
      const canaryUnit = deterministicUnit(`canary:${input.requestId}`);
      if (canaryUnit * 100 < this.config.canary_pct) {
        activeWeights = this.config.canary_weights;
        canaryApplied = true;
      }
    }

    const total = Math.max(0.0001, activeWeights.aws + activeWeights.gcp);
    const awsShare = activeWeights.aws / total;
    const target: RouteTarget = unit < awsShare ? "aws" : "gcp";

    return {
      target,
      degraded: this.config.degraded_endpoints.includes(input.endpoint),
      canaryApplied,
      policyVersion: this.config.policy_version,
      reason: canaryApplied ? "canary_weighted_route" : "weighted_route",
    };
  }
}
