import { ChevronRight } from "lucide-react";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RUN_COPY } from "@/copy";
import type { CatalogModel, RunSpec } from "@/types";

interface AdvancedProps {
  spec: RunSpec;
  models: CatalogModel[];
  scaffolds: string[];
  initialOpen: boolean;
  onChange: (patch: Partial<RunSpec>) => void;
}

export function Advanced({ spec, models, scaffolds, initialOpen, onChange }: AdvancedProps) {
  const selfGrading = spec.engine === "llm" && spec.grader === spec.model;
  const missingGrader = spec.engine === "llm" && !spec.grader;
  const selectClass =
    "h-9 rounded-md border border-input bg-panel px-3 text-sm text-foreground outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/25";

  return (
    <Collapsible className="mt-7" defaultOpen={initialOpen}>
      <CollapsibleTrigger className="group flex items-center gap-1.5 rounded-sm text-xs font-medium text-faint outline-none transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/30">
        <ChevronRight className="size-3.5 transition-transform group-data-[panel-open]:rotate-90" />
        {RUN_COPY.advanced}
      </CollapsibleTrigger>
      <CollapsibleContent className="mt-4 grid max-w-md gap-5 border-l border-line py-1 pl-5">
        <fieldset className="grid gap-2">
          <legend className="text-xs font-medium text-muted-foreground">{RUN_COPY.engine}</legend>
          <div className="flex flex-wrap gap-5">
            {(["deterministic", "llm"] as const).map((engine) => (
              <Label key={engine} className="flex items-center gap-2 text-sm font-normal">
                <input
                  type="radio"
                  name="engine"
                  className="accent-primary"
                  value={engine}
                  checked={spec.engine === engine}
                  onChange={() => onChange({ engine })}
                />
                {engine === "deterministic" ? RUN_COPY.deterministic : RUN_COPY.llm}
              </Label>
            ))}
          </div>
        </fieldset>
        {spec.engine === "llm" && (
          <div className="grid gap-1.5">
            <Label htmlFor="grader-model" className="text-xs text-muted-foreground">{RUN_COPY.grader}</Label>
            <select
              id="grader-model"
              className={selectClass}
              value={spec.grader ?? ""}
              onChange={(event) => onChange({ grader: event.target.value || null })}
            >
              <option value="">{RUN_COPY.chooseGrader}</option>
              {models.map((model) => <option key={model.id} value={model.id}>{model.label}</option>)}
            </select>
            {(selfGrading || missingGrader) && (
              <p className="text-xs text-verdict-unreliable">
                {selfGrading ? RUN_COPY.selfGrading : RUN_COPY.graderRequired}
              </p>
            )}
          </div>
        )}
        <div className="grid gap-1.5">
          <Label htmlFor="scaffold" className="text-xs text-muted-foreground">{RUN_COPY.scaffold}</Label>
          <select
            id="scaffold"
            className={selectClass}
            value={spec.scaffold}
            onChange={(event) => onChange({ scaffold: event.target.value })}
          >
            {scaffolds.map((scaffold) => <option key={scaffold}>{scaffold}</option>)}
          </select>
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="seed" className="text-xs text-muted-foreground">{RUN_COPY.seed}</Label>
          <Input
            id="seed"
            type="number"
            min={0}
            className="w-28 font-mono tabular-nums"
            value={spec.seed}
            onChange={(event) => onChange({ seed: Math.max(0, Number(event.target.value) || 0) })}
          />
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}
