export interface QuarantineResult {
  statusCode: number;
  pool: "quarantine";
  degraded: true;
  activeConcurrency: number;
  maxConcurrency: number;
  data: Record<string, unknown>;
}

export class QuarantinePool {
  private active = 0;
  private maxConcurrency: number;

  constructor(maxConcurrency = 5) {
    this.maxConcurrency = Math.max(1, maxConcurrency);
  }

  public setMaxConcurrency(cap: number): void {
    this.maxConcurrency = Math.max(1, Math.min(5, cap)); // hard safety ceiling of 5
  }

  public getActiveCount(): number {
    return this.active;
  }

  public async handle(endpoint: string, workDelayMs = 5): Promise<QuarantineResult> {
    if (this.active >= this.maxConcurrency) {
      return {
        statusCode: 429,
        pool: "quarantine",
        degraded: true,
        activeConcurrency: this.active,
        maxConcurrency: this.maxConcurrency,
        data: { error: "quarantine_pool_saturated", retry_after_sec: 5 },
      };
    }

    this.active += 1;
    try {
      if (workDelayMs > 0) {
        await new Promise((r) => setTimeout(r, workDelayMs));
      }
      return {
        statusCode: 200,
        pool: "quarantine",
        degraded: true,
        activeConcurrency: this.active,
        maxConcurrency: this.maxConcurrency,
        data: {
          endpoint,
          cached: true,
          notice: "served_from_capped_quarantine_pool",
        },
      };
    } finally {
      this.active -= 1;
    }
  }
}
