import { ConnectCard } from "@/components/run/ConnectCard";
import { CONNECT_COPY } from "@/copy";
import { useCatalog } from "@/hooks";

export default function Connect() {
  const { catalog, error, reload } = useCatalog();

  return (
    <div className="max-w-4xl">
      <h1 className="text-[28px] font-semibold tracking-tight">Providers</h1>
      <p className="mt-1 max-w-2xl text-[14px] text-muted-foreground">{CONNECT_COPY.subtitle}</p>
      <div className="mt-8 divide-y divide-line border-y border-line">
        {!catalog && !error && <p className="py-4 text-[13px] text-faint">Loading…</p>}
        {error && <p className="py-4 text-[13px] text-verdict-unreliable">{error}</p>}
        {catalog?.providers.map((provider) => (
          <ConnectCard key={provider.id} provider={provider} onConnected={reload} />
        ))}
      </div>
    </div>
  );
}
