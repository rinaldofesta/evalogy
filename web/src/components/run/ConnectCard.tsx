import { useState, type FormEvent } from "react";
import { api } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { CONNECT_COPY } from "@/copy";
import { messageOf } from "@/lib/format";
import type { CatalogProvider } from "@/types";

interface ConnectCardProps {
  provider: CatalogProvider;
  onConnected: () => void | Promise<void>;
}

export function ConnectCard({ provider, onConnected }: ConnectCardProps) {
  const field = provider.fields[0];
  const fieldId = field?.id ?? "api_key";
  const isUrl = fieldId === "base_url";
  const noKeyNeeded = provider.connected && !field?.required;
  const hint = CONNECT_COPY.hints[provider.id];
  const urlPlaceholder = CONNECT_COPY.urlPlaceholders[provider.id];
  const envVar = field?.env_var;  // shown only as a tooltip — a name, never a value
  const [value, setValue] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!value.trim()) return;
    setSaving(true);
    setError(null);
    try {
      await api.saveProvider(provider.id, { [fieldId]: value.trim() });
      setValue("");
      await onConnected();
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="grid gap-x-8 gap-y-2 py-4 md:grid-cols-[220px_1fr]">
      <div>
        <p className="text-[14px] font-medium">{provider.label}</p>
        <p className={provider.connected ? "mt-0.5 flex items-center gap-1.5 text-[12px] text-verdict-reliable" : "mt-0.5 flex items-center gap-1.5 text-[12px] text-faint"}>
          <span aria-hidden="true" className={provider.connected ? "size-1.5 rounded-full bg-verdict-reliable" : "size-1.5 rounded-full border border-faint"} />
          {noKeyNeeded ? CONNECT_COPY.noKeyNeeded : provider.connected ? CONNECT_COPY.connected : isUrl ? CONNECT_COPY.url : CONNECT_COPY.pasteKey}
        </p>
      </div>
      <div>
      <form className="flex flex-col gap-2 sm:flex-row" onSubmit={save}>
        <div className="grid flex-1 gap-1.5">
          <Label htmlFor={`connect-${provider.id}`} className="sr-only">
            {isUrl ? CONNECT_COPY.baseUrl : CONNECT_COPY.apiKey} — {provider.label}
          </Label>
          <Input
            id={`connect-${provider.id}`}
            type={isUrl ? "url" : "password"}
            autoComplete="off"
            title={envVar}
            placeholder={isUrl ? urlPlaceholder : CONNECT_COPY.keyPlaceholder}
            value={value}
            onChange={(event) => setValue(event.target.value)}
            className="h-8 bg-panel font-mono text-[13px]"
          />
        </div>
        <Button type="submit" disabled={saving || !value.trim()}>
          {saving ? CONNECT_COPY.saving : CONNECT_COPY.save}
        </Button>
      </form>
      {hint && <p className="mt-1.5 text-[12px] text-faint">{hint}</p>}
      {error && <p className="mt-1.5 text-[12px] text-verdict-unreliable">{error}</p>}
      </div>
    </div>
  );
}
