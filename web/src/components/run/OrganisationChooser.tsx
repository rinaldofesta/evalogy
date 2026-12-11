import { Link } from "react-router-dom";
import { CONDITIONS, LAYERS, FAMILIES } from "@/components/organisation/families";
import { cn } from "@/lib/utils";
import type { Condition, OrganisationSummary } from "@/types";

interface OrganisationChooserProps {
  organisations: OrganisationSummary[];
  value: string;
  onChange: (name: string) => void;
}

/** One card per organisation: what it is, how many questions per ontology layer, whether it is ready. */
export function OrganisationChooser({ organisations, value, onChange }: OrganisationChooserProps) {
  return (
    <div role="radiogroup" aria-label="organisation" className="grid gap-3">
      {organisations.map((organisation) => {
        const selected = organisation.name === value;
        const perLayer = LAYERS.map((layer) => ({
          ...layer,
          count: Object.entries(organisation.families)
            .filter(([family]) => FAMILIES[family]?.layer === layer.id)
            .reduce((sum, [, n]) => sum + n, 0),
        }));
        return (
          <button
            key={organisation.name}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(organisation.name)}
            className={cn(
              "rounded-lg border bg-panel p-4 text-left transition-colors",
              selected ? "border-foreground ring-1 ring-foreground" : "border-line hover:border-faint",
            )}
          >
            <span className="flex items-baseline justify-between gap-4">
              <span className="text-[15px] font-semibold tracking-tight">{organisation.label}</span>
              <span className="font-mono text-[12px] text-muted-foreground">
                {organisation.state === "ready" ? `${organisation.questions} questions` : "prepared on first use"}
              </span>
            </span>
            <span className="mt-1.5 block text-[13px] leading-relaxed text-muted-foreground">
              A fictional company with its records and rules. Every question is derived from its ontology, so each
              one has a known answer and a known reason.
            </span>
            {organisation.state === "ready" && (
              <span className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted-foreground">
                {perLayer.map((layer) => (
                  <span key={layer.id}><span className="font-mono text-foreground">{layer.count}</span> {layer.label}</span>
                ))}
                <span className="text-faint">{Object.keys(organisation.families).length} kinds of question · {Object.keys(organisation.levels).length} levels</span>
              </span>
            )}
          </button>
        );
      })}
      <Link to="/organisations" className="text-[12px] text-muted-foreground hover:text-foreground">
        See the ontology and an example of every kind of question →
      </Link>
    </div>
  );
}

interface ConditionPickerProps {
  value: Condition[];
  onChange: (next: Condition[]) => void;
}

/** The run conditions of one launch: each ticked condition becomes its own run. */
export function ConditionPicker({ value, onChange }: ConditionPickerProps) {
  function toggle(id: Condition) {
    const next = value.includes(id) ? value.filter((c) => c !== id) : [...value, id];
    onChange(CONDITIONS.map((c) => c.id).filter((c) => next.includes(c)));
  }
  return (
    <fieldset className="grid gap-2">
      <legend className="text-[12px] text-faint">Run conditions, one run each</legend>
      {CONDITIONS.map((condition) => (
        <label key={condition.id} className="mt-1.5 flex cursor-pointer items-start gap-3 rounded-md border border-line bg-panel px-3 py-2.5">
          <input
            type="checkbox"
            className="mt-1"
            checked={value.includes(condition.id)}
            onChange={() => toggle(condition.id)}
          />
          <span>
            <span className="block text-[13px] font-medium">{condition.label}</span>
            <span className="block text-[12px] leading-relaxed text-muted-foreground">{condition.blurb}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}
