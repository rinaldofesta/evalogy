import { ConnectCard } from "@/components/run/ConnectCard";
import { Skeleton } from "@/components/ui/skeleton";
import { CONNECT_COPY } from "@/copy";
import { useCatalog } from "@/hooks";

export default function Connect() {
  const { catalog, error, reload } = useCatalog();

  return (
    <div className="max-w-2xl">
      <h1 className="text-2xl font-semibold tracking-tight text-foreground md:text-3xl">{CONNECT_COPY.title}</h1>
      <p className="mt-2 mb-8 text-sm leading-relaxed text-muted-foreground">{CONNECT_COPY.subtitle}</p>
      {!catalog && !error && <Skeleton className="h-48 w-full" />}
      {error && <p className="text-sm text-verdict-unreliable">{error}</p>}
      {catalog && (
        <div className="grid gap-4">
          {catalog.providers.map((provider) => (
            <ConnectCard key={provider.id} provider={provider} onConnected={reload} />
          ))}
        </div>
      )}
    </div>
  );
}
