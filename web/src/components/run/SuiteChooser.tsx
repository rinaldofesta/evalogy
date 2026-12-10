import { CONFLICT } from "@/copy";
import { cn } from "@/lib/utils";
import type { CatalogSuite } from "@/types";

const KIND_ORDER = ["none", "resolvable", "unresolvable", "void"];
const SOURCE_LABEL: Record<string, string> = { crm: "CRM", docs: "documents" };

interface SuiteChooserProps {
  suites: CatalogSuite[];
  value: string;
  onChange: (name: string) => void;
}

/** One card per suite: what it contains, how many questions of each kind, and what it is good for. */
export function SuiteChooser({ suites, value, onChange }: SuiteChooserProps) {
  return (
    <div role="radiogroup" aria-label="suite" className="grid gap-3">
      {suites.map((suite) => {
        const selected = suite.name === value;
        const kinds = suite.kinds ?? {};
        return (
          <button
            key={suite.name}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(suite.name)}
            className={cn(
              "rounded-lg border bg-panel p-4 text-left transition-colors",
              selected ? "border-foreground ring-1 ring-foreground" : "border-line hover:border-faint",
            )}
          >
            <span className="flex items-baseline justify-between gap-4">
              <span className="text-[15px] font-semibold tracking-tight">{suite.label.split(" — ")[0]}</span>
              <span className="font-mono text-[12px] text-muted-foreground">
                {suite.questions} questions{suite.kind === "user" ? " · your suite" : ""}
              </span>
            </span>
            {suite.description && (
              <span className="mt-1.5 block text-[13px] leading-relaxed text-muted-foreground">{suite.description}</span>
            )}
            <span className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px]">
              {KIND_ORDER.filter((kind) => kinds[kind]).map((kind) => (
                <span key={kind} className="text-muted-foreground">
                  <span className="font-mono text-foreground">{kinds[kind]}</span> {CONFLICT[kind]?.label ?? kind}
                  <span className="text-faint"> ({CONFLICT[kind]?.behavior})</span>
                </span>
              ))}
            </span>
            {(suite.sources?.length ?? 0) > 0 && (
              <span className="mt-1 block text-[12px] text-faint">
                Facts spread over: {suite.sources!.map((source) => SOURCE_LABEL[source] ?? source).join(", ")} · {suite.claims} facts
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
