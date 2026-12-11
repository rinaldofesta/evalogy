import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api";
import { ELEMENT_KIND, FAMILIES, FAMILY_ORDER, LAYERS, LEVEL_LABEL, familyLabel } from "@/components/organisation/families";
import { useAsync } from "@/hooks";
import type { OrganisationDetail } from "@/types";

/** Read-only view of an organisation: its ontology in three layers and what the questions test. */
export default function Organisations() {
  const list = useAsync(() => api.catalog().then((catalog) => catalog.organisations ?? []), []);
  const [name, setName] = useState<string | null>(null);
  const [detail, setDetail] = useState<OrganisationDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const selected = name ?? list.data?.[0]?.name ?? null;

  useEffect(() => {
    if (!selected) return;
    let active = true;
    setDetail(null);
    const summary = list.data?.find((o) => o.name === selected);
    const ready = summary?.state === "missing" ? api.prepareOrganisation(selected) : Promise.resolve(summary);
    ready.then(() => api.getOrganisation(selected))
      .then((next) => { if (active) setDetail(next); })
      .catch((caught) => { if (active) setError(String(caught.message ?? caught)); });
    return () => { active = false; };
  }, [selected, list.data]);

  if (list.loading) return <p className="text-[13px] text-faint">Loading…</p>;
  if (list.error) return <p className="text-[13px] text-verdict-unreliable">{list.error}</p>;
  if (!list.data?.length) return <p className="text-[13px] text-muted-foreground">No organisation is installed.</p>;

  return (
    <div>
      <h1 className="text-[28px] font-semibold tracking-tight">Organisations</h1>
      <p className="mt-1 max-w-2xl text-[14px] leading-relaxed text-muted-foreground">
        An organisation is a fictional company with its data and rules. The rules and the definitions of its objects and
        actions form its ontology. Evalogy generates the company's records from the ontology, then derives every question
        from it, so each question has one known answer and one known reason.
      </p>
      {list.data.length > 1 && (
        <div className="mt-6 flex gap-2" role="tablist" aria-label="organisation">
          {list.data.map((o) => (
            <button key={o.name} role="tab" aria-selected={o.name === selected} onClick={() => setName(o.name)}
              className={o.name === selected ? "rounded-md bg-foreground px-3 py-1 text-[13px] text-background" : "rounded-md px-3 py-1 text-[13px] text-muted-foreground hover:text-foreground"}>
              {o.label}
            </button>
          ))}
        </div>
      )}
      {error && <p className="mt-6 text-[13px] text-verdict-unreliable">{error}</p>}
      {!detail && !error && <p className="mt-6 text-[13px] text-faint">Loading the ontology…</p>}
      {detail && <Detail detail={detail} />}
    </div>
  );
}

function Detail({ detail }: { detail: OrganisationDetail }) {
  const untested = detail.layers.flatMap((layer) => layer.groups.flatMap((group) =>
    group.elements.filter((e) => !e.tested).map((e) => ({ ...e, kind: group.kind }))));
  return (
    <>
      <section className="mt-8 flex flex-wrap items-baseline gap-x-8 gap-y-2 border-y border-line py-4 text-[13px]">
        <span><span className="text-[22px] font-semibold">{detail.questions}</span> questions</span>
        {Object.entries(detail.levels).sort().map(([level, n]) => (
          <span key={level} className="text-muted-foreground"><span className="font-mono text-foreground">{n}</span> {LEVEL_LABEL[level] ?? `level ${level}`}</span>
        ))}
        <Link to={`/?suite=${encodeURIComponent(detail.name)}`} className="ml-auto text-[13px] font-medium underline underline-offset-2">Evaluate a model on it →</Link>
      </section>

      <section className="mt-10 grid gap-10">
        {LAYERS.map((layer) => {
          const data = detail.layers.find((l) => l.layer === layer.id);
          const families = FAMILY_ORDER.filter((family) => FAMILIES[family].layer === layer.id && detail.families[family])
            .map((family) => [family, detail.families[family]] as const);
          return (
            <div key={layer.id} className="grid gap-x-8 gap-y-3 md:grid-cols-[220px_1fr]">
              <div>
                <h2 className="text-[15px] font-semibold tracking-tight">{layer.label}</h2>
                <p className="mt-1 text-[12px] leading-relaxed text-faint">{layer.blurb}</p>
              </div>
              <div>
                <div className="flex flex-wrap gap-x-6 gap-y-1 text-[12px] text-muted-foreground">
                  {data?.groups.map((group) => (
                    <span key={group.kind}><span className="font-mono text-foreground">{group.elements.length}</span> {ELEMENT_KIND[group.kind] ?? group.kind}</span>
                  ))}
                </div>
                <h3 className="mt-4 text-[12px] text-faint">Questions on this layer</h3>
                <ul className="mt-1 grid gap-3">
                  {families.map(([family, n]) => {
                    const example = detail.examples.find((e) => e.family === family);
                    return (
                      <li key={family} className="rounded-md border border-line bg-panel px-4 py-3">
                        <p className="flex items-baseline justify-between gap-4 text-[13px]">
                          <span className="font-medium">{familyLabel(family)}</span>
                          <span className="font-mono text-[12px] text-muted-foreground">{n} {n === 1 ? "question" : "questions"}</span>
                        </p>
                        <p className="text-[12px] text-muted-foreground">Tests that the agent can {FAMILIES[family]?.tests}.</p>
                        {example && (
                          <div className="mt-2 text-[12px] leading-relaxed">
                            <p className="text-foreground">"{example.question}"</p>
                            <p className="text-muted-foreground">
                              Expected: {example.expected_behavior === "answer" ? <span className="font-mono">{example.expected_answer}</span> : example.expected_behavior}
                              {" "}· decided by <span className="font-mono">{example.elements.join(", ")}</span>
                            </p>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
                <details className="mt-3">
                  <summary className="cursor-pointer text-[12px] text-muted-foreground hover:text-foreground">All elements of this layer</summary>
                  {data?.groups.map((group) => (
                    <div key={group.kind} className="mt-3">
                      <p className="text-[12px] text-faint">{ELEMENT_KIND[group.kind] ?? group.kind}</p>
                      <ul className="mt-1 grid gap-0.5 text-[12px]">
                        {group.elements.map((e) => (
                          <li key={e.id}><span className="font-mono">{e.id}</span> <span className="text-muted-foreground">{e.summary}</span>{!e.tested && <span className="ml-2 text-faint">not tested</span>}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </details>
              </div>
            </div>
          );
        })}
      </section>

      <section className="mt-12 border-t border-line pt-6">
        <h2 className="text-[15px] font-semibold tracking-tight">What the questions do not test</h2>
        <p className="mt-1 max-w-2xl text-[13px] leading-relaxed text-muted-foreground">
          {untested.length
            ? `${untested.length} elements of the ontology appear in no question. An agent could get them wrong and this evaluation would not notice.`
            : "Every element of the ontology appears in at least one question."}
        </p>
        {untested.length > 0 && (
          <ul className="mt-2 grid gap-0.5 text-[12px]">
            {untested.map((e) => <li key={`${e.kind}-${e.id}`}><span className="font-mono">{e.id}</span> <span className="text-faint">{ELEMENT_KIND[e.kind] ?? e.kind}</span></li>)}
          </ul>
        )}
        <p className="mt-4 font-mono text-[11px] text-faint">ontology {detail.ontology_sha256.slice(0, 12)} · records {detail.organisation_sha256?.slice(0, 12) ?? "not generated"} · as of {detail.today ?? "n/a"}</p>
      </section>
    </>
  );
}
