import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api } from "@/api";
import { RunsTable } from "@/components/RunsTable";
import { Button } from "@/components/ui/button";
import { REPORTS_COPY } from "@/copy";
import { useAsync } from "@/hooks";
import { downloadReport } from "@/lib/exportReport";
import { rerunHref } from "@/lib/rerun";
import type { Run } from "@/types";

export default function Reports() {
  const [showArchived, setShowArchived] = useState(false);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const navigate = useNavigate();
  const state = useAsync(() => api.listRuns(showArchived), [showArchived]);
  const rows = useMemo(() => [...(state.data ?? [])].sort((a, b) => {
    if ((a.source === "bundled") !== (b.source === "bundled")) return a.source === "bundled" ? 1 : -1;
    return Date.parse(b.created_at) - Date.parse(a.created_at);
  }), [state.data]);
  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return needle
      ? rows.filter((run) => run.request.model.toLowerCase().includes(needle) || run.request.suite.toLowerCase().includes(needle))
      : rows;
  }, [query, rows]);

  const save = async (candidate: Run) => {
    // The list omits each report, so export needs the full run.
    try { downloadReport(await api.getRun(candidate.id), "html"); }
    catch { toast.error(REPORTS_COPY.exportFailed); }
  };
  const archive = async (run: Run) => {
    try { await api.setRunArchived(run.id, !run.archived); state.reload(); }
    catch { toast.error(REPORTS_COPY.archiveFailed); }
  };
  const toggle = (id: string) => setSelected((current) => current.includes(id)
    ? current.filter((item) => item !== id)
    : [...current, id].slice(-2));
  const compare = () => {
    const [a, b] = selected;
    navigate(`/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
  };

  const action = "text-[12px] text-muted-foreground hover:text-foreground";

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight">{REPORTS_COPY.title}</h1>
          <p className="mt-1 max-w-2xl text-[13px] text-muted-foreground">Every evaluation run on this machine, one row per model and test. Open one to see which questions it got wrong, or tick two to compare them.</p>
        </div>
        <div className="flex items-center gap-3">
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={REPORTS_COPY.filterPlaceholder}
            aria-label={REPORTS_COPY.filterPlaceholder}
            className="h-8 w-56 rounded-md border border-line bg-panel px-2.5 text-[13px] outline-none placeholder:text-faint focus:border-ring focus:ring-2 focus:ring-ring/25"
          />
          <label className="flex items-center gap-1.5 text-[12px] text-muted-foreground">
            <input type="checkbox" className="size-3.5 accent-foreground" checked={showArchived} onChange={(event) => setShowArchived(event.target.checked)} />
            {REPORTS_COPY.showArchived}
          </label>
          <Button size="sm" disabled={selected.length !== 2} onClick={compare}>
            {selected.length === 2 ? "Compare 2" : "Compare"}
          </Button>
        </div>
      </div>

      <div className="mt-8">
        {state.loading && <p className="text-[13px] text-faint">Loading…</p>}
        {state.error && <p className="text-[13px] text-verdict-unreliable">{state.error}</p>}
        {!state.loading && !state.error && rows.length === 0 && (
          <div className="border-t border-line pt-10">
            <p className="text-[15px]">{REPORTS_COPY.empty}</p>
            <p className="mt-1 text-[13px] text-muted-foreground">A report appears here when a run finishes.</p>
            <Button className="mt-5" nativeButton={false} render={<Link role="link" to="/" />}>{REPORTS_COPY.emptyCta}</Button>
          </div>
        )}
        {!state.loading && !state.error && rows.length > 0 && (shown.length ? (
          <RunsTable
            runs={shown}
            selected={selected}
            onToggle={toggle}
            actions={(run) => (
              <span className="inline-flex gap-4">
                <Link className={action} to={rerunHref(run)}>{REPORTS_COPY.runAgain}</Link>
                {run.status === "completed" && <button className={action} onClick={() => void save(run)}>{REPORTS_COPY.saveHtml}</button>}
                {run.source !== "bundled" && (
                  <button className={action} onClick={() => void archive(run)}>{run.archived ? REPORTS_COPY.restore : REPORTS_COPY.archive}</button>
                )}
              </span>
            )}
          />
        ) : <p className="text-[13px] text-faint">No reports match that filter.</p>)}
      </div>
    </div>
  );
}
