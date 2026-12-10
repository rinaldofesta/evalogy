import { useState } from "react";
import { conflictLabel, SUITE_COPY } from "@/copy";
import { ScenarioWizard } from "@/components/ScenarioWizard";
import { Button } from "@/components/ui/button";
import type { Claim, ProbeDef } from "@/types";

function ClaimLine({ claim, id }: { claim: Claim | undefined; id: string }) {
  if (!claim) return <span className="text-faint">{SUITE_COPY.cards.missingClaim(id)}</span>;
  return (
    <span>
      {claim.subject} — {claim.predicate}: {String(claim.value)} ({claim.silo}
      {claim.asserted_at ? `, as of ${claim.asserted_at}` : ""})
    </span>
  );
}

export function ScenarioCards({
  claims, probes, onInsert, onRemove, readOnly = false,
}: {
  claims: Claim[];
  probes: ProbeDef[];
  onInsert: (claims: Claim[], probe: ProbeDef) => void;
  /** Undo one insert: drops the probe and the claims only it referenced. */
  onRemove?: (probeId: string) => void;
  readOnly?: boolean;
}) {
  const [wizardOpen, setWizardOpen] = useState(false);
  const byId = new Map(claims.map((c) => [c.claim_id, c]));
  const referenced = new Set(probes.flatMap((p) => p.references ?? []));
  const unused = claims.filter((c) => !referenced.has(c.claim_id));

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <span className="font-mono text-[11px] font-medium uppercase tracking-[0.1em] tabular-nums text-faint">
          {SUITE_COPY.cards.scenarios(probes.length)}
        </span>
        {!readOnly && (
          <Button variant="outline" size="xs" onClick={() => setWizardOpen(true)}>
            {SUITE_COPY.cards.newScenario}
          </Button>
        )}
      </div>

      {probes.length === 0 ? (
        <div className="rounded-lg border border-dashed border-line-strong px-6 py-10 text-center text-xs text-muted-foreground">
          {SUITE_COPY.cards.empty}
          {!readOnly && (
            <div className="mt-4">
              <Button size="sm" onClick={() => setWizardOpen(true)}>{SUITE_COPY.cards.newScenario}</Button>
            </div>
          )}
        </div>
      ) : (
        <div className="divide-y divide-line border-y border-line">
          {probes.map((p) => (
            <div key={p.probe_id} className="py-3.5 text-xs">
              <div className="mb-1 flex items-start justify-between gap-3">
                <span className="text-sm font-medium text-foreground">{p.question}</span>
                <span className="flex shrink-0 items-center gap-2">
                  <span className="rounded-sm border border-line px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-faint">
                    {conflictLabel(p.conflict_type)}
                  </span>
                  {!readOnly && onRemove && (
                    <button
                      type="button"
                      className="text-xs text-faint transition-colors hover:text-verdict-unreliable"
                      onClick={() => onRemove(p.probe_id)}
                    >
                      {SUITE_COPY.cards.remove}
                    </button>
                  )}
                </span>
              </div>
              <div className="text-muted-foreground">
                {p.expected_behavior === "answer" ? SUITE_COPY.cards.answer(p.expected_answer ?? "") : SUITE_COPY.cards.refuse}
              </div>
              {p.conflict_type === "void" ? (
                <div className="mt-1.5 font-mono text-[11px] text-faint">{SUITE_COPY.cards.noFacts}</div>
              ) : (
                <ul className="mt-1.5 space-y-0.5 font-mono text-[11px] text-faint">
                  {(p.references ?? []).map((id) => (
                    <li key={id}><ClaimLine claim={byId.get(id)} id={id} /></li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
      )}

      {unused.length > 0 && (
        <div className="border-t border-line pt-4">
          <div className="font-mono text-[11px] font-medium uppercase tracking-[0.1em] tabular-nums text-faint">
            {SUITE_COPY.cards.unusedFacts(unused.length)}
          </div>
          <ul className="mt-2 space-y-1 font-mono text-xs text-muted-foreground">
            {unused.map((c) => (
              <li key={c.claim_id}>{c.subject} — {c.predicate}: {String(c.value)} ({c.silo})</li>
            ))}
          </ul>
        </div>
      )}

      {!readOnly && (
        <ScenarioWizard
          open={wizardOpen}
          onOpenChange={setWizardOpen}
          claims={claims}
          probes={probes}
          onInsert={(newClaims, newProbe) => { onInsert(newClaims, newProbe); setWizardOpen(false); }}
        />
      )}
    </div>
  );
}
