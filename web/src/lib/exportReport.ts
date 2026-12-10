import { tilesFrom } from "@/components/VerdictMosaic";
import { gapPoints } from "@/components/viz/GapBar";
import { whyFailed } from "@/components/viz/VerdictBadge";
import { GAP_COPY, REPORT_COPY, conflictLabel } from "@/copy";
import type { Report, Run } from "@/types";
import { downloadText } from "./download";
import { escapeHtml } from "./escapeHtml";
import { fmtTs, pct, shortModel } from "./format";

export { escapeHtml as esc } from "./escapeHtml";
const e = (value: unknown) => escapeHtml(String(value ?? "—"));

export function filenameSegment(value: string): string {
  return value.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/\.{2,}/g, "-").replace(/^-+|-+$/g, "");
}

export function reportFilename(report: Report, ext: "html" | "json"): string {
  const date = filenameSegment(report.header.created.slice(0, 10)) || "undated";
  return `evalogy-${filenameSegment(report.header.org ?? "run")}-${filenameSegment(shortModel(report.header.model))}-${date}.${ext}`;
}

export const exportReportJson = (report: Report): string => JSON.stringify(report, null, 2);

export function downloadReport(run: Run, format: "html" | "json" = "html"): void {
  if (!run.report) throw new Error("This run has no report to export.");
  const text = format === "html" ? exportReportHtml(run) : exportReportJson(run.report);
  downloadText(reportFilename(run.report, format), text, format === "html" ? "text/html" : "application/json");
}

const CSS = `
  :root{color-scheme:dark;--m:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}*{box-sizing:border-box}body{margin:0 auto;max-width:900px;padding:48px 24px;background:#0e0f11;color:#f2f3f5;font:14px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-variant-numeric:tabular-nums}h1{font-size:32px;line-height:1.15;letter-spacing:-.02em;margin:8px 0 12px}h2{font:500 11px/1.3 var(--m);text-transform:uppercase;letter-spacing:.1em;color:#8e95a3;margin:32px 0 12px}.muted{color:#a6acb8}.faint{color:#8e95a3;font-size:12px}.card{border-top:1px solid #282b32;padding:14px 0}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;margin-top:20px}.stat b{display:block;font:600 24px/1.2 var(--m);margin-top:4px}.mosaic{display:grid;gap:4px;margin:20px 0}.mosaic i{aspect-ratio:1;border:1px solid;border-radius:3px}.mosaic .pass{background:#1b382a;border-color:#3dd68c}.mosaic .fail{background:#3a1d1f;border-color:#f67872}.bar{height:8px;background:#1f2126;border-radius:999px;overflow:hidden;display:flex}.bar div:first-child{background:#5c9eff}.bar .gap{background:repeating-linear-gradient(45deg,#b5881e 0 2.5px,transparent 2.5px 5.5px)}.legend{display:flex;gap:20px;flex-wrap:wrap;margin-top:8px;font-size:12px;color:#a6acb8}.legend i{display:inline-block;width:12px;height:7px;margin-right:6px;border-radius:999px;vertical-align:middle}.legend .every{background:#5c9eff}.legend .sometimes{background:repeating-linear-gradient(45deg,#b5881e 0 2.5px,transparent 2.5px 5.5px);border:1px solid #8a6a1a}.legend .never{background:#1f2126;border:1px solid #383c46}table{border-collapse:collapse;width:100%}td,th{padding:8px 6px;text-align:left;border-bottom:1px solid #282b32;vertical-align:top}blockquote{margin:6px 0;padding-left:12px;border-left:2px solid #f67872;color:#a6acb8}.receipt{word-break:break-word;font:12px/1.5 var(--m)}@media print{:root{color-scheme:light}body{background:#fff;color:#111317;padding:20px}.card,td,th{border-color:#e3e5e9}.muted,.faint,h2{color:#4b515e}.bar{background:#eff1f4}.bar div:first-child,.legend .every{background:#0a5bd3}.mosaic .pass{background:#dcfce7;border-color:#13733d}.mosaic .fail{background:#fee2e2;border-color:#bd1e24}details>*{display:block!important}}
`;

function bar(passK: number, mean: number): string {
  const p = Math.min(1, Math.max(0, passK));
  const m = Math.max(p, Math.min(1, Math.max(0, mean)));
  return `<div class="bar"><div style="width:${e((p * 100).toFixed(2))}%"></div><div class="gap" style="width:${e(((m - p) * 100).toFixed(2))}%"></div></div>`;
}

// Falls back to report.header/run.request the same way Details does so exported HTML
// never prints "—" where Details shows a real value.
const receiptRows = (run: Run): [string, unknown][] => run.receipt ? [
  ["scorer version", run.receipt.protocol.scorer_version ?? run.report?.header.scorer_version ?? null],
  ["scaffold", run.receipt.protocol.scaffold ?? run.request.scaffold],
  ["seed", run.receipt.protocol.seed ?? run.request.seed], ["repeats", run.receipt.protocol.epochs], ["protocol hash", run.receipt.protocol_hash], ["execution hash", run.receipt.execution_hash],
  ["artifact path", run.receipt.artifact.path], ["artifact sha256", run.receipt.artifact.sha256], ["blueprint sha256", run.receipt.protocol.blueprint_sha256],
  ["engine", run.receipt.protocol.engine], ["grader", run.receipt.protocol.grader], ["harness", run.receipt.protocol.harness],
  ["suite org", run.receipt.protocol.org], ["requested model", run.receipt.runtime.requested_model], ["reported model", run.receipt.runtime.reported_model],
  ["effective models", run.receipt.runtime.effective_models.join(", ")], ["Evalogy version", run.receipt.runtime.evalogy_version],
  ["Inspect version", run.receipt.runtime.inspect_ai_version], ["git revision", run.receipt.runtime.git_revision], ["git dirty", run.receipt.runtime.git_dirty],
  ["started", run.receipt.timing.started_at], ["completed", run.receipt.timing.completed_at], ["duration seconds", run.receipt.timing.duration_seconds],
  ["input tokens", run.receipt.usage.input_tokens], ["output tokens", run.receipt.usage.output_tokens], ["total tokens", run.receipt.usage.total_tokens],
  ["billed cost", run.receipt.usage.billed_cost], ["log path", run.paths.log],
] : [["log path", run.paths.log]];

/** Standalone, script-free report. All run-derived values pass through `escapeHtml`. */
export function exportReportHtml(run: Run): string {
  const report = run.report;
  const verdict = run.verdict;
  if (!report || !verdict) throw new Error("This run has no completed report.");
  const gap = gapPoints(verdict.pass_k_rate, verdict.mean_rate);
  const tiles = tilesFrom(report).map((tile) => tile === "pass" ? '<i class="pass"></i>' : '<i class="fail"></i>').join("");
  const categories = report.categories.map((category) => `<tr><td>${e(conflictLabel(category.key))}</td><td>${e(pct(category.pass_k_rate))}</td><td>${e(pct(category.mean_rate))}</td></tr>`).join("");
  const axes = [[REPORT_COPY.axisAccuracy, report.axes.accuracy_rate], [REPORT_COPY.axisProvenance, report.axes.provenance_rate], [REPORT_COPY.axisRefusal, report.axes.refusal_rate]]
    .map(([label, value]) => `<div class="card stat"><span class="faint">${e(label)}</span><b>${e(pct(value as number | null))}</b></div>`).join("");
  const failures = report.probes.flatMap((probe) => probe.failures.map((failure) => `<div class="card"><b>${e(probe.probe_id)} · ${e(conflictLabel(probe.conflict_type))} · ${e(whyFailed(probe.expected_behavior, failure))}</b><p>${e(failure.question)}</p><blockquote>${e(failure.answer)}</blockquote><p class="faint">${e(`repeat ${failure.epoch} · consulted: ${failure.consulted.join(", ") || "(none)"} · expected: ${failure.expected_sources.join(", ") || "(none)"} · missing: ${failure.missing.join(", ") || "(none)"}`)}</p></div>`)).join("") || `<p class="muted">${e(REPORT_COPY.noFailures(report.probes.length))}</p>`;
  const diagnostics = run.diagnostics.map((item) => `<li>${e(item.kind)} · ${e(item.signature)} · ${e(item.count)}</li>`).join("") || `<li>${e("none")}</li>`;
  const receipt = receiptRows(run).map(([label, value]) => `<tr><th>${e(label)}</th><td>${e(value)}</td></tr>`).join("");
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Evalogy — ${e(run.request.model)} on ${e(run.request.suite)}</title><style>${CSS}</style></head><body>
<p class="faint">${e(run.request.suite)} · ${e(run.request.model)} · ${e(run.request.k)} repeats · ${e(fmtTs(run.created_at))} · ${e(run.id)}</p><h1>${e(verdict.sentence)}</h1>
<div class="mosaic" style="grid-template-columns:repeat(${e(Math.max(1, report.probes.length))},minmax(0,42px))">${tiles}</div><p class="faint">${e(`${report.probes.length} questions × ${run.request.k} repeats · one square per answer`)}</p>
${bar(verdict.pass_k_rate, verdict.mean_rate)}<div class="legend"><span><i class="every"></i>${e(GAP_COPY.rightEveryTime)} ${e(pct(verdict.pass_k_rate))}</span><span><i class="sometimes"></i>${e(GAP_COPY.onlySometimes)} +${e(gap)} pp</span><span><i class="never"></i>${e(GAP_COPY.never)}</span></div>
<div class="grid"><div class="card stat"><span class="faint">${e(`pass^${run.request.k} — ${GAP_COPY.rightEveryTime}`)}</span><b>${e(pct(verdict.pass_k_rate))}</b></div><div class="card stat"><span class="faint">${e("mean — right on average")}</span><b>${e(pct(verdict.mean_rate))}</b></div></div>
<h2>${e(REPORT_COPY.categories)}</h2><table><thead><tr><th>${e("category")}</th><th>${e(`pass^${run.request.k}`)}</th><th>${e("mean")}</th></tr></thead><tbody>${categories}</tbody></table>
<h2>${e(REPORT_COPY.axes)}</h2><div class="grid">${axes}</div><h2>${e(REPORT_COPY.failures)}</h2>${failures}
<h2>${e(REPORT_COPY.diagnostics)}</h2><ul>${diagnostics}</ul><h2>${e(REPORT_COPY.receipt)}</h2><table class="receipt">${receipt}</table></body></html>`;
}
