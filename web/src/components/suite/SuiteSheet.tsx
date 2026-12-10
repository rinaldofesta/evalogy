import { useEffect, useRef, useState } from "react";
import { LockKeyhole } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { api } from "@/api";
import { ScenarioCards } from "@/components/ScenarioCards";
import { ValidationErrors } from "@/components/form";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { SUITE_COPY } from "@/copy";
import { useCatalog } from "@/hooks";
import { messageOf } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Artifacts, Blueprint, Claim, ProbeDef, ValidationResult } from "@/types";

const EMPTY_BLUEPRINT: Blueprint = { claims: [], probes: [] };
const VALID_NAME = /^[A-Za-z0-9][A-Za-z0-9_-]*$/;
const ALIASES = new Set(["toy"]);
// "new" is reserved because ?edit=new opens a fresh draft.
const SENTINELS = new Set(["new"]);

function suitePath(name: string) {
  return `~/.evalogy/suites/${name || "<name>"}.json`;
}

export function withSuiteEdit(params: URLSearchParams, next: string | null): URLSearchParams {
  const updated = new URLSearchParams(params);
  if (next === null) updated.delete("edit");
  else updated.set("edit", next);
  return updated;
}

export function SuiteSheet({ onSaved, onDeleted = () => {} }: {
  onSaved: (name: string) => void;
  onDeleted?: (name: string) => void;
}) {
  const { catalog, reload } = useCatalog();
  const [params, setParams] = useSearchParams();
  const selected = params.get("edit");
  const open = selected !== null;
  const isNew = selected === "new";
  const suite = catalog?.suites.find((item) => item.name === selected);
  const builtin = suite?.kind === "builtin";
  const [name, setName] = useState("");
  const [blueprint, setBlueprint] = useState<Blueprint>(EMPTY_BLUEPRINT);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [preview, setPreview] = useState<Artifacts | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [nameTouched, setNameTouched] = useState(false);
  const [pendingNav, setPendingNav] = useState<{ next: string | null } | null>(null);
  const duplicateSeed = useRef<Blueprint | null>(null);
  const loadGeneration = useRef(0);

  function applyChoose(next: string) {
    setParams((current) => withSuiteEdit(current, next));
  }

  function applyClose() {
    setParams((current) => withSuiteEdit(current, null));
  }

  function choose(next: string) {
    if (dirty && next !== selected) setPendingNav({ next });
    else applyChoose(next);
  }

  function close() {
    if (dirty) setPendingNav({ next: null });
    else applyClose();
  }

  function confirmDiscard() {
    if (!pendingNav) return;
    if (pendingNav.next === null) applyClose();
    else applyChoose(pendingNav.next);
    setPendingNav(null);
  }

  useEffect(() => {
    if (!open) return;
    const generation = ++loadGeneration.current;
    setError(null);
    setValidation(null);
    setPreview(null);
    setDirty(false);
    setNameTouched(false);
    if (isNew) {
      setName("");
      setBlueprint(duplicateSeed.current ?? EMPTY_BLUEPRINT);
      duplicateSeed.current = null;
      setLoading(false);
      return;
    }
    if (!selected) return;
    setName(selected);
    setLoading(true);
    api.getBlueprint(selected)
      .then((next) => {
        if (loadGeneration.current === generation) setBlueprint({ claims: next.claims, probes: next.probes ?? [] });
      })
      .catch((caught) => {
        if (loadGeneration.current === generation) {
          setError(messageOf(caught));
          setBlueprint(EMPTY_BLUEPRINT);
        }
      })
      .finally(() => {
        if (loadGeneration.current === generation) setLoading(false);
      });
  }, [isNew, open, selected]);

  useEffect(() => {
    if (!open || loading) return;
    let alive = true;
    const timer = setTimeout(() => {
      api.validateBlueprint(blueprint)
        .then((result) => { if (alive) setValidation(result); })
        .catch((caught) => {
          if (alive) setValidation({ ok: false, errors: [{ location: "(api)", message: messageOf(caught) }] });
        });
      if ((blueprint.probes ?? []).length > 0) {
        api.previewBlueprint(blueprint)
          .then((result) => { if (alive) setPreview(result); })
          .catch(() => { if (alive) setPreview(null); });
      }
    }, 350);
    return () => { alive = false; clearTimeout(timer); };
  }, [blueprint, loading, open]);

  const reserved = new Set([
    ...ALIASES,
    ...SENTINELS,
    ...(catalog?.suites.filter((item) => item.kind === "builtin").map((item) => item.name) ?? []),
  ]);
  const existingUser = catalog?.suites.some((item) => item.kind === "user" && item.name === name);
  const nameError = !name
    ? SUITE_COPY.nameRequired
    : !VALID_NAME.test(name)
      ? SUITE_COPY.nameInvalid
      : reserved.has(name)
        ? SUITE_COPY.nameReserved
        : isNew && existingUser
          ? SUITE_COPY.nameExists
          : null;
  const savedName = isNew ? name : selected ?? name;
  const silos = preview
    ? Array.from(new Set(blueprint.claims.map((claim) => claim.silo))).sort()
    : [];

  function insertScenario(claims: Claim[], probe: ProbeDef) {
    setDirty(true);
    setBlueprint((current) => ({
      claims: [...current.claims, ...claims],
      probes: [...(current.probes ?? []), probe],
    }));
  }

  function removeScenario(probeId: string) {
    setDirty(true);
    setBlueprint((current) => {
      const target = (current.probes ?? []).find((p) => p.probe_id === probeId);
      const remainingProbes = (current.probes ?? []).filter((p) => p.probe_id !== probeId);
      const stillReferenced = new Set(remainingProbes.flatMap((p) => p.references ?? []));
      const orphaned = new Set((target?.references ?? []).filter((id) => !stillReferenced.has(id)));
      return {
        claims: current.claims.filter((c) => !orphaned.has(c.claim_id)),
        probes: remainingProbes,
      };
    });
  }

  async function save() {
    if (nameError || !savedName || loading) return;
    setSaving(true);
    setError(null);
    try {
      if (isNew) await api.createBlueprint(savedName, blueprint);
      else await api.saveBlueprint(savedName, blueprint);
      reload();
      onSaved(savedName);
      setDirty(false);
      applyClose();
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (!selected) return;
    setError(null);
    try {
      await api.deleteBlueprint(selected);
      reload();
      onDeleted(selected);
      setDirty(false);
      applyClose();
    } catch (caught) {
      setError(messageOf(caught));
    }
  }

  function duplicate() {
    duplicateSeed.current = blueprint;
    applyChoose("new");
  }

  return (
    <>
      <Dialog open={open} onOpenChange={(next) => { if (!next) close(); }}>
        <DialogContent className="top-0 right-0 left-auto h-dvh max-w-5xl translate-x-0 translate-y-0 overflow-hidden rounded-none border-l border-line p-0 sm:max-w-5xl">
          <DialogHeader className="sr-only">
            <DialogTitle>{SUITE_COPY.title}</DialogTitle>
            <DialogDescription>{SUITE_COPY.description}</DialogDescription>
          </DialogHeader>
          <div className="grid min-h-0 grid-cols-1 md:grid-cols-[15rem_minmax(0,1fr)]">
            <aside className="border-b border-line bg-sunken p-5 md:border-r md:border-b-0">
              <p className="mb-4 text-base font-semibold tracking-tight text-foreground">{SUITE_COPY.title}</p>
              <nav aria-label={SUITE_COPY.listLabel} className="grid gap-1">
                <button
                  type="button"
                  className={cn(
                    "rounded-md px-3 py-2 text-left text-sm transition-colors",
                    isNew
                      ? "bg-raised font-medium text-foreground"
                      : "text-muted-foreground hover:bg-raised/70 hover:text-foreground",
                  )}
                  onClick={() => choose("new")}
                >
                  {SUITE_COPY.newSuite}
                </button>
                {catalog?.suites.map((item) => (
                  <button
                    key={item.name}
                    type="button"
                    className={cn(
                      "flex items-center gap-2 rounded-md px-3 py-2 text-left text-sm transition-colors",
                      selected === item.name
                        ? "bg-raised font-medium text-foreground"
                        : "text-muted-foreground hover:bg-raised/70 hover:text-foreground",
                    )}
                    onClick={() => choose(item.name)}
                  >
                    {item.kind === "builtin" && <LockKeyhole aria-label={SUITE_COPY.readOnly} className="size-3.5 shrink-0 text-faint" />}
                    <span className="truncate">{item.label}</span>
                  </button>
                ))}
              </nav>
            </aside>

            <main className="flex min-h-0 flex-col bg-panel">
              <div className="flex-1 overflow-y-auto p-6 pr-12 md:p-8 md:pr-14">
                <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
                  <label className="min-w-56 flex-1">
                    <span className="mb-1 block font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-faint">
                      {SUITE_COPY.nameLabel}
                    </span>
                    <Input
                      aria-label={SUITE_COPY.nameLabel}
                      autoFocus={isNew}
                      disabled={!isNew}
                      value={name}
                      placeholder={SUITE_COPY.namePlaceholder}
                      onBlur={() => setNameTouched(true)}
                      onChange={(event) => { setName(event.target.value); setDirty(true); setNameTouched(true); }}
                    />
                  </label>
                  {builtin ? (
                    <Button onClick={duplicate}>{SUITE_COPY.duplicate}</Button>
                  ) : (
                    <div className="flex gap-2">
                      {!isNew && selected && (
                        <AlertDialog>
                          <AlertDialogTrigger render={<Button variant="outline" />}>
                            {SUITE_COPY.delete}
                          </AlertDialogTrigger>
                          <AlertDialogContent>
                            <AlertDialogHeader>
                              <AlertDialogTitle>{SUITE_COPY.deleteTitle(selected)}</AlertDialogTitle>
                              <AlertDialogDescription>{SUITE_COPY.deleteDescription}</AlertDialogDescription>
                            </AlertDialogHeader>
                            <AlertDialogFooter>
                              <AlertDialogCancel>{SUITE_COPY.cancel}</AlertDialogCancel>
                              <AlertDialogAction onClick={remove}>{SUITE_COPY.confirmDelete}</AlertDialogAction>
                            </AlertDialogFooter>
                          </AlertDialogContent>
                        </AlertDialog>
                      )}
                      <Button disabled={loading || saving || !!nameError || validation?.ok === false || (blueprint.probes ?? []).length === 0} onClick={save}>
                        {saving ? SUITE_COPY.saving : SUITE_COPY.save}
                      </Button>
                    </div>
                  )}
                </div>

                {isNew && nameTouched && nameError && <p role="alert" className="mb-4 text-xs text-verdict-unreliable">{nameError}</p>}
                {error && <p role="alert" className="mb-4 text-sm text-verdict-unreliable">{error}</p>}

                {loading ? (
                  <p className="text-sm text-faint">{SUITE_COPY.loading}</p>
                ) : (
                  <>
                    <div className="mb-5 border-b border-line pb-3 font-mono text-xs tabular-nums text-faint">
                      {SUITE_COPY.preview((blueprint.probes ?? []).length, blueprint.claims.length, silos)}
                    </div>
                    <ScenarioCards
                      claims={blueprint.claims}
                      probes={blueprint.probes ?? []}
                      onInsert={insertScenario}
                      onRemove={removeScenario}
                      readOnly={builtin}
                    />
                    {!builtin && validation && !validation.ok && (
                      <div className="mt-5 border-t border-line pt-4">
                        <ValidationErrors errors={validation.errors} />
                      </div>
                    )}
                  </>
                )}
              </div>

              <footer className="border-t border-line bg-sunken px-6 py-3 font-mono text-xs text-faint md:px-8">
                {suitePath(savedName)} — {SUITE_COPY.editAnywhere}
              </footer>
            </main>
          </div>
        </DialogContent>
      </Dialog>

      <AlertDialog open={pendingNav !== null} onOpenChange={(next) => { if (!next) setPendingNav(null); }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{SUITE_COPY.discardTitle}</AlertDialogTitle>
            <AlertDialogDescription>{SUITE_COPY.discardDescription}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{SUITE_COPY.cancel}</AlertDialogCancel>
            <AlertDialogAction onClick={confirmDiscard}>{SUITE_COPY.discardConfirm}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
