import { useEffect, useState } from "react";
import { api } from "@/api";
import { conflictLabel, SUITE_COPY, type RecipeKey } from "@/copy";
import { buildRecipe, RECIPE_SPECS } from "@/lib/scenarioRecipes";
import { Field, FieldLabel, ValidationErrors } from "@/components/form";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { Blueprint, Claim, ProbeDef, ValidationResult } from "@/types";

type Step = "pick" | "fill" | "review";

export function ScenarioWizard({
  open, onOpenChange, claims, probes, onInsert,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  claims: Claim[];
  probes: ProbeDef[];
  onInsert: (claims: Claim[], probe: ProbeDef) => void;
}) {
  const [step, setStep] = useState<Step>("pick");
  const [recipeKey, setRecipeKey] = useState<RecipeKey | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [preflight, setPreflight] = useState<ValidationResult | null>(null);

  useEffect(() => {
    if (!open) {
      setStep("pick");
      setRecipeKey(null);
      setFields({});
      setPreflight(null);
    }
  }, [open]);

  const spec = recipeKey ? RECIPE_SPECS[recipeKey] : null;
  // generate() expects populated fields, which is guaranteed only after next() runs defaults().
  const built = recipeKey && step === "review"
    ? buildRecipe(recipeKey, fields, { claims, probes })
    : null;
  const draft = built ? { claims: built.claims, probe: built.probes[0] } : null;
  const warnings = spec && draft ? spec.warn(fields, { claims, probes }) : [];

  useEffect(() => {
    if (step !== "review" || !draft) return;
    let alive = true;
    const candidate: Blueprint = { claims: [...claims, ...draft.claims], probes: [...probes, draft.probe] };
    const t = setTimeout(() => {
      api
        .validateBlueprint(candidate)
        .then((v) => { if (alive) setPreflight(v); })
        .catch(() => {
          if (alive)
            setPreflight({ ok: false, errors: [{ location: "(api)", message: SUITE_COPY.wizard.requestFailed }] });
        });
    }, 400);
    return () => { alive = false; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, JSON.stringify(draft)]);

  function pick(key: RecipeKey) {
    setRecipeKey(key);
    setFields({});
    setStep("fill");
  }
  function next() {
    if (!spec) return;
    setFields(spec.defaults(fields));
    setPreflight(null);
    setStep("review");
  }
  function insert() {
    if (!draft) return;
    onInsert(draft.claims, draft.probe);
    onOpenChange(false);
  }
  const set = (key: string) => (v: string) => setFields((f) => ({ ...f, [key]: v }));
  const missingRequired = spec?.fields.some((f) => f.required && !(fields[f.key] ?? "").trim());

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>
            {step === "pick" && SUITE_COPY.wizard.pickTitle}
            {step === "fill" && spec && SUITE_COPY.RECIPES[spec.key].title}
            {step === "review" && SUITE_COPY.wizard.reviewTitle}
          </DialogTitle>
        </DialogHeader>

        {step === "pick" && (
          <div className="grid gap-2.5 sm:grid-cols-2">
            {(Object.keys(SUITE_COPY.RECIPES) as RecipeKey[]).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => pick(key)}
                className="rounded-lg border border-line bg-panel p-3.5 text-left transition-colors hover:border-line-strong hover:bg-raised focus-visible:ring-2 focus-visible:ring-ring/30 focus-visible:outline-none"
              >
                <div className="text-sm font-semibold text-foreground">{SUITE_COPY.RECIPES[key].title}</div>
                <span className="mt-1 inline-block rounded-sm border border-line px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-faint">
                  {conflictLabel(SUITE_COPY.RECIPE_CONFLICT[key])}
                </span>
                <p className="mt-2 text-xs leading-relaxed text-muted-foreground">{SUITE_COPY.RECIPES[key].blurb}</p>
                <p className="mt-1.5 text-xs italic text-faint">{SUITE_COPY.RECIPES[key].example}</p>
              </button>
            ))}
          </div>
        )}

        {step === "fill" && spec && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
              {spec.fields.map((f) => (
                <Field
                  key={f.key}
                  label={f.required ? f.label : `${f.label} (optional)`}
                  value={fields[f.key] ?? ""}
                  placeholder={f.placeholder}
                  onChange={set(f.key)}
                />
              ))}
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setStep("pick")}>{SUITE_COPY.wizard.back}</Button>
              <Button disabled={missingRequired} onClick={next}>{SUITE_COPY.wizard.next}</Button>
            </DialogFooter>
          </div>
        )}

        {step === "review" && spec && draft && (
          <div className="space-y-4">
            {draft.claims.length === 0 ? (
              <div className="border-y border-line py-3 text-xs text-muted-foreground">
                {SUITE_COPY.wizard.noFacts}
              </div>
            ) : (
              <div className="divide-y divide-line border-y border-line">
                {draft.claims.map((c, i) => (
                  <div key={c.claim_id} className="py-3 text-xs">
                    <div className="mb-1 font-mono text-[10px] uppercase tracking-[0.08em] text-faint">
                      {SUITE_COPY.wizard.fact(i + 1, c.silo)}
                    </div>
                    <div className="text-sm text-foreground">{c.subject} — {c.predicate}: {String(c.value)}</div>
                    {c.asserted_at && <div className="mt-0.5 font-mono text-[11px] text-faint">{SUITE_COPY.wizard.asOf(c.asserted_at)}</div>}
                    {c.render.as === "prose" && (
                      <div className="mt-2.5">
                        <Field
                          label={SUITE_COPY.wizard.sentenceTemplate}
                          value={c.render.template ?? ""}
                          onChange={(v) => setFields((f) => ({ ...f, template: v }))}
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {spec.key === "recency" && (
              <div className="grid grid-cols-2 gap-3">
                <Field label={SUITE_COPY.wizard.older} value={fields.assertedAtA ?? ""} onChange={set("assertedAtA")} />
                <Field label={SUITE_COPY.wizard.newer} value={fields.assertedAtB ?? ""} onChange={set("assertedAtB")} />
              </div>
            )}

            <div className="space-y-2.5 rounded-lg border border-line bg-background p-3.5 text-xs">
              <div className="flex justify-end">
                <span className="rounded-sm border border-line px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-faint">
                  {conflictLabel(draft.probe.conflict_type)}
                </span>
              </div>
              <Field label={SUITE_COPY.wizard.question} value={fields.question ?? ""} onChange={set("question")} />
              {draft.probe.expected_behavior === "answer" ? (
                <Field label={SUITE_COPY.wizard.expectedAnswer} value={fields.expected_answer ?? ""} onChange={set("expected_answer")} />
              ) : (
                <div className="text-muted-foreground">{SUITE_COPY.wizard.mustRefuse}</div>
              )}
            </div>

            {warnings.length > 0 && (
              <div className="space-y-1 border-l-2 border-verdict-inconsistent/70 bg-raised/60 px-3 py-2 text-xs text-muted-foreground">
                {warnings.map((w, i) => <div key={i}>{w}</div>)}
              </div>
            )}

            <div>
              <FieldLabel>{SUITE_COPY.wizard.preflight}</FieldLabel>
              {!preflight ? (
                <div className="text-xs text-faint">{SUITE_COPY.wizard.checking}</div>
              ) : preflight.ok ? (
                <div className="text-xs font-medium text-verdict-reliable">{SUITE_COPY.wizard.valid}</div>
              ) : (
                <ValidationErrors errors={preflight.errors} />
              )}
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => setStep("fill")}>{SUITE_COPY.wizard.back}</Button>
              <Button onClick={insert}>{SUITE_COPY.wizard.insert}</Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
