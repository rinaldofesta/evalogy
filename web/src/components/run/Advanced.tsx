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
  const selectClass = "h-8 rounded-md border border-line bg-panel px-2.5 text-[13px] outline-none focus:border-ring focus:ring-2 focus:ring-ring/25";

  return (
    <Collapsible className="mt-5" defaultOpen={initialOpen}>
      <CollapsibleTrigger className="group flex items-center gap-1 text-[13px] text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
        <ChevronRight className="size-4 transition-transform group-data-[state=open]:rotate-90" />
        {RUN_COPY.advanced}
      </CollapsibleTrigger>
      <CollapsibleContent className="mt-4 grid gap-5 border-l border-line pl-5 sm:grid-cols-2">
        <fieldset className="grid gap-2">
          <legend className="mb-1 text-[12px] text-faint">{RUN_COPY.engine}</legend>
          <div className="flex flex-wrap gap-4">
            {(["deterministic", "llm"] as const).map((engine) => (
              <Label key={engine} className="flex items-center gap-2 font-normal">
                <input type="radio" name="engine" value={engine} checked={spec.engine === engine}
                  onChange={() => onChange({ engine })} />
                {engine === "deterministic" ? RUN_COPY.deterministic : RUN_COPY.llm}
              </Label>
            ))}
          </div>
        </fieldset>
        {spec.engine === "llm" && (
          <div className="grid gap-1.5">
            <Label htmlFor="grader-model">{RUN_COPY.grader}</Label>
            <select id="grader-model" className={selectClass} value={spec.grader ?? ""}
              onChange={(event) => onChange({ grader: event.target.value || null })}>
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
          <Label htmlFor="scaffold">{RUN_COPY.scaffold}</Label>
          <select id="scaffold" className={selectClass} value={spec.scaffold}
            onChange={(event) => onChange({ scaffold: event.target.value })}>
            {scaffolds.map((scaffold) => <option key={scaffold}>{scaffold}</option>)}
          </select>
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="seed">{RUN_COPY.seed}</Label>
          <Input id="seed" type="number" min={0} className="h-8 w-28 bg-panel" value={spec.seed}
            onChange={(event) => onChange({ seed: Math.max(0, Number(event.target.value) || 0) })} />
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}
