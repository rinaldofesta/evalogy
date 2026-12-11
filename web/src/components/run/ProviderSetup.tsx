import { useState } from "react";
import { ConnectCard } from "@/components/run/ConnectCard";
import { SELECT_CLASS } from "@/components/run/shared";
import type { CatalogProvider } from "@/types";

interface ProviderSetupProps {
  providers: CatalogProvider[];
  /** Providers in use: keyed providers with a key, and keyless local servers that answered. */
  active: string[];
  onConnected: () => void | Promise<void>;
}

/** Step one: which providers are connected, and a way to add one with its key or URL. */
export function ProviderSetup({ providers, active, onConnected }: ProviderSetupProps) {
  const connected = providers.filter((provider) => active.includes(provider.id));
  const others = providers.filter((provider) => !active.includes(provider.id));
  const [adding, setAdding] = useState(connected.length === 0);
  const [choice, setChoice] = useState(others[0]?.id ?? "");
  const chosen = others.find((provider) => provider.id === choice) ?? others[0];

  return (
    <div>
      {connected.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="connected providers">
          {connected.map((provider) => (
            <li key={provider.id} className="flex items-center gap-1.5 rounded-full border border-line bg-panel px-3 py-1 text-[13px]">
              <span aria-hidden="true" className="size-1.5 rounded-full bg-verdict-reliable" />
              {provider.label}
            </li>
          ))}
          {!adding && others.length > 0 && (
            <li>
              <button type="button" onClick={() => setAdding(true)} className="rounded-full px-3 py-1 text-[13px] text-muted-foreground hover:bg-raised hover:text-foreground">
                + Add a provider
              </button>
            </li>
          )}
        </ul>
      )}
      {adding && chosen && (
        <div className={connected.length > 0 ? "mt-4" : ""}>
          <label className="grid max-w-xs gap-1.5">
            <span className="text-[12px] text-faint">Provider</span>
            <select aria-label="provider" className={SELECT_CLASS} value={chosen.id} onChange={(event) => setChoice(event.target.value)}>
              {others.map((provider) => <option key={provider.id} value={provider.id}>{provider.label}</option>)}
            </select>
          </label>
          <ConnectCard
            key={chosen.id}
            provider={chosen}
            onConnected={async () => {
              await onConnected();
              setAdding(false);
            }}
          />
          <p className="text-[12px] text-faint">The key is saved in ~/.evalogy/.env on this machine and never shown again.</p>
        </div>
      )}
    </div>
  );
}
