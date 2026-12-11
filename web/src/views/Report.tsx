import { useCallback, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { api } from "@/api";
import { LiveRunPanel } from "@/components/LiveRunPanel";
import { conditionLabel } from "@/components/organisation/families";
import { CoverageSection, FamilyBreakdown, LaunchPanel, useLaunch } from "@/components/report/LaunchPanel";
import { Hero, ReportBody } from "@/components/report/ReportBody";
import { Button } from "@/components/ui/button";
import { REPORT_COPY, engineLabel } from "@/copy";
import { useAsync, useCatalog } from "@/hooks";
import { downloadReport } from "@/lib/exportReport";
import { fmtTs, shortModel } from "@/lib/format";
import { rerunHref } from "@/lib/rerun";
import { summaryText } from "@/lib/summaryText";
import type { Run } from "@/types";

export default function Report() {
  const { id = "" } = useParams();
  // A new key per id remounts the view, so a previous report's data and timer never show for the next one.
  return <ReportView key={id} id={id} />;
}

function ComparePicker({ current, onPick }: { current: string; onPick: (id: string) => void }) {
  const runs = useAsync(() => api.listRuns(true), []);
  const choices = (runs.data ?? []).filter((run) => run.id !== current && run.status === "completed");
  return (
    <div className="no-print mt-6 rounded-lg border border-line bg-panel p-4">
      <p className="text-[13px] font-medium">Compare against which report? This one is the baseline.</p>
      {runs.loading && <p className="mt-2 text-[12px] text-faint">Loading…</p>}
      {runs.error && <p className="mt-2 text-[12px] text-verdict-unreliable">{runs.error}</p>}
      {!runs.loading && !runs.error && choices.length === 0 && <p className="mt-2 text-[12px] text-faint">No other completed reports.</p>}
      <ul className="mt-2 divide-y divide-line/70">
        {choices.map((run) => (
          <li key={run.id}>
            <button onClick={() => onPick(run.id)} className="flex w-full items-baseline justify-between gap-4 py-2 text-left text-[13px] hover:text-foreground">
              <span><span className="font-medium">{shortModel(run.request.model)}</span> <span className="text-muted-foreground">{run.request.suite} · k={run.request.k}</span></span>
              <span className="font-mono text-[12px] text-faint">{fmtTs(run.created_at)}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ReportView({ id }: { id: string }) {
  const navigate = useNavigate();
  const { catalog } = useCatalog();
  const loaded = useAsync(() => api.getRun(id), [id]);
  const [latest, setLatest] = useState<Run | null>(null);
  const [picking, setPicking] = useState(false);
  const run = latest ?? loaded.data;
  const terminal = useCallback((next: Run) => setLatest(next), []);
  const launchRuns = useLaunch(run?.request.launch, run?.status);

  if (loaded.loading && !run) return <p className="text-[13px] text-faint">Loading…</p>;
  if (loaded.error || !run) return <p className="text-[13px] text-muted-foreground">{loaded.error ?? "Report not found."}</p>;

  const crumbs = (
    <nav className="mb-6 text-[12px] text-faint" aria-label="breadcrumb">
      <Link to="/reports" className="hover:text-foreground">Reports</Link>
      <span className="mx-1.5">/</span>
      <span className="font-mono">{run.id}</span>
    </nav>
  );

  if (run.status === "queued" || run.status === "running") {
    const questions = run.report?.probes.length
      ?? catalog?.suites.find((suite) => suite.name === run.request.suite)?.questions
      ?? 0;
    return (
      <div className="max-w-3xl">
        {crumbs}
        <LaunchPanel run={run} runs={launchRuns} />
        <LiveRunPanel jobId={run.id} questions={questions} repeats={run.request.k} model={run.request.model} suite={run.request.suite} onTerminal={terminal} />
      </div>
    );
  }

  if (run.status === "failed" || run.status === "interrupted" || run.status === "void") {
    return (
      <div className="max-w-3xl">
        {crumbs}
        <LaunchPanel run={run} runs={launchRuns} />
        <h1 className="text-[28px] font-semibold tracking-tight">{run.status === "void" ? "Void run: not a result" : REPORT_COPY.failed}</h1>
        {run.status === "void" && (
          <p className="mt-2 max-w-2xl text-[13px] leading-relaxed text-muted-foreground">
            Something outside the model stopped at least one attempt, such as a time limit or a full context window.
            A void run never counts as a score and is never compared.
          </p>
        )}
        <p className="mt-3 font-mono text-[12px] break-words text-verdict-unreliable">{run.error ?? run.status}</p>
        <p className="mt-3 text-[13px] text-muted-foreground">{run.request.model} · {run.request.suite} · k={run.request.k} · {engineLabel(run.request.engine)}</p>
        <Button className="mt-6" nativeButton={false} render={<Link role="link" to={rerunHref(run)} />}>{REPORT_COPY.runAgain}</Button>
      </div>
    );
  }

  if (!run.report || !run.verdict) return <p className="text-[13px] text-muted-foreground">This completed run has no report.</p>;

  const save = (format: "html" | "json") => {
    try { downloadReport(run, format); } catch { toast.error(REPORT_COPY.exportFailed); }
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(summaryText(run)); toast.success(REPORT_COPY.copied); }
    catch { toast.error(REPORT_COPY.copyFailed); }
  };
  const archive = async () => {
    try { setLatest(await api.setRunArchived(run.id, !run.archived)); }
    catch { toast.error(REPORT_COPY.archiveFailed); }
  };
  const suiteLabel = catalog?.suites.find((suite) => suite.name === run.request.suite)?.label ?? run.request.suite;
  const action = "text-[13px] text-muted-foreground hover:text-foreground";

  return (
    <div>
      {crumbs}
      <header className="flex flex-wrap items-baseline justify-between gap-4">
        <h1 className="text-[15px] text-muted-foreground">
          <span className="font-semibold text-foreground">{shortModel(run.request.model)}</span>
          {" "}on {suiteLabel} · {run.request.k} attempts per question
          {run.request.condition && ` · ${conditionLabel(run.request.condition)}`}
          {run.source === "bundled" && <span className="ml-2 text-[12px] text-faint">example</span>}
          {run.archived && <span className="ml-2 text-[12px] text-faint">archived</span>}
        </h1>
        <div className="report-actions flex flex-wrap items-center gap-5">
          <button className={action} onClick={() => setPicking((open) => !open)}>Compare…</button>
          <Link className={action} to={rerunHref(run)}>{REPORT_COPY.runAgain}</Link>
          <button className={action} onClick={() => void copy()}>{REPORT_COPY.copySummary}</button>
          <button className={action} onClick={() => save("html")}>Save HTML</button>
          <button className={action} onClick={() => save("json")}>JSON</button>
          {run.source !== "bundled" && (
            <button className={action} onClick={() => void archive()}>{run.archived ? REPORT_COPY.restore : REPORT_COPY.archive}</button>
          )}
        </div>
      </header>
      <div className="mt-6"><LaunchPanel run={run} runs={launchRuns} /></div>
      {picking && <ComparePicker current={run.id} onPick={(other) => navigate(`/compare?a=${encodeURIComponent(run.id)}&b=${encodeURIComponent(other)}`)} />}
      <div className="report-headline mt-10">
        <Hero run={run} />
      </div>
      <FamilyBreakdown run={run} runs={launchRuns} />
      <CoverageSection run={run} />
      <ReportBody run={run} />
    </div>
  );
}
