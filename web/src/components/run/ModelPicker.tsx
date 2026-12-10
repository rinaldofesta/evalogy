import { useMemo, useState } from "react";
import type { ProviderModelGroup } from "@/hooks";
import { cn } from "@/lib/utils";

interface ModelPickerProps {
  groups: ProviderModelGroup[];
  value: string;
  onChange: (model: string) => void;
}

/** The models each connected provider offers right now, searchable; any other id can be typed. */
export function ModelPicker({ groups, value, onChange }: ModelPickerProps) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const shown = useMemo(() => groups.map((group) => ({
    ...group,
    models: needle
      ? group.models.filter((model) => model.id.toLowerCase().includes(needle) || model.label.toLowerCase().includes(needle))
      : group.models,
  })), [groups, needle]);
  const total = groups.reduce((sum, group) => sum + group.models.length, 0);
  const known = groups.some((group) => group.models.some((model) => model.id === value));

  return (
    <div>
      <input
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder={total ? `Search ${total} models…` : "Search models…"}
        aria-label="search models"
        className="h-9 w-full rounded-md border border-line bg-panel px-2.5 text-[14px] outline-none placeholder:text-faint focus:border-ring focus:ring-2 focus:ring-ring/25"
      />
      <div role="listbox" aria-label="models" className="mt-2 max-h-72 overflow-y-auto rounded-md border border-line bg-panel">
        {shown.map((group) => (
          <div key={group.provider.id}>
            <p className="sticky top-0 flex items-baseline justify-between border-b border-line/70 bg-raised px-3 py-1.5 text-[12px] font-medium text-muted-foreground">
              {group.provider.label}
              <span className="font-normal text-faint">
                {group.loading ? "asking the provider…" : group.error ? "" : `${group.models.length}`}
              </span>
            </p>
            {group.error && <p className="px-3 py-2 text-[12px] text-verdict-unreliable">{group.error}</p>}
            {!group.loading && !group.error && group.models.length === 0 && (
              <p className="px-3 py-2 text-[12px] text-faint">{needle ? "No match." : "No models offered."}</p>
            )}
            {group.models.map((model) => (
              <button
                key={model.id}
                type="button"
                role="option"
                aria-selected={model.id === value}
                onClick={() => onChange(model.id)}
                className={cn(
                  "flex w-full items-baseline justify-between gap-4 px-3 py-1.5 text-left text-[13px] hover:bg-raised",
                  model.id === value && "bg-foreground text-background hover:bg-foreground",
                )}
              >
                <span className="truncate">{model.label}</span>
                <span className={cn("shrink-0 font-mono text-[11px]", model.id === value ? "opacity-70" : "text-faint")}>{model.id}</span>
              </button>
            ))}
          </div>
        ))}
      </div>
      <label className="mt-3 flex items-center gap-2 text-[12px] text-faint">
        or type a model id
        <input
          value={known ? "" : value}
          onChange={(event) => onChange(event.target.value.trim())}
          placeholder="provider/model"
          aria-label="model id"
          className="h-7 flex-1 rounded-md border border-line bg-panel px-2 font-mono text-[12px] text-foreground outline-none focus:border-ring"
        />
      </label>
    </div>
  );
}
