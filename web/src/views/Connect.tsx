import { ConnectCard } from "@/components/run/ConnectCard";
import { CONNECT_COPY } from "@/copy";
import { useState } from "react";
import { useCatalog, useDiscoveredModels } from "@/hooks";

export default function Connect() {
  const { catalog, error, reload } = useCatalog();
  const [version, setVersion] = useState(0);
  const groups = useDiscoveredModels(catalog?.providers, version);
  const connected = () => { reload(); setVersion((current) => current + 1); };

  return (
    <div className="max-w-4xl">
      <h1 className="text-[28px] font-semibold tracking-tight">Providers</h1>
      <p className="mt-1 max-w-2xl text-[14px] text-foreground">Connect a provider and Evalogy lists the models it offers you; pick one on the Run page.</p>
      <p className="mt-1 max-w-2xl text-[14px] text-muted-foreground">{CONNECT_COPY.subtitle}</p>
      <div className="mt-8 divide-y divide-line border-y border-line">
        {!catalog && !error && <p className="py-4 text-[13px] text-faint">Loading…</p>}
        {error && <p className="py-4 text-[13px] text-verdict-unreliable">{error}</p>}
        {catalog?.providers.map((provider) => {
          const group = groups.find((item) => item.provider.id === provider.id);
          return (
            <div key={provider.id}>
              <ConnectCard provider={provider} onConnected={connected} />
              {group && (group.loading || group.error || group.models.length > 0) && (
                <p className={group.error ? "-mt-2 pb-4 text-[12px] text-verdict-unreliable md:pl-[252px]" : "-mt-2 pb-4 text-[12px] text-faint md:pl-[252px]"}>
                  {group.loading ? "asking for models…" : group.error ?? `${group.models.length} models available`}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
