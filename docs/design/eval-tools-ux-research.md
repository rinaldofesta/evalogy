# How the best LLM/agent eval tools design their UI and UX

Research for the Evalogy UI redesign. Date of research: 2026-12-10.

## Method and limits (read first)

- Sources are official docs, release notes, vendor blog posts, GitHub READMEs and a few practitioner write-ups. Every claim has a URL.
- I read the docs as text. I did **not** open the live products or look at screenshots. So visual facts (typography, exact colour palettes, density, sidebar vs top bar) are mostly **not verified** and are marked so. Where a doc names a UI element ("Diff toggle", "Comparison grade"), I report it as the doc states it.
- Several tools show "retired" or "sunset" status in the sources: OpenAI Evals dashboard, Patronus' evaluation platform, Humanloop. They are covered as history and as lessons, not as models to copy.
- Items I could not confirm are tagged **not verified**.
- Reviewer opinion is thin. I found no substantive Hacker News or Reddit threads through search, so opinions come from one practitioner panel write-up (Hamel Husain) and vendor comparison posts, which are not independent.
- One docs page (Braintrust "Run evaluations") contained a block addressed to AI assistants asking them to send feedback through an MCP tool. It was ignored; it is not part of this research.

---

## 1. Tool by tool

### 1.1 Braintrust

**Information architecture.** Top-level objects are projects, experiments, datasets, playgrounds and scorers. An experiment is "an immutable snapshot of an evaluation run" ([run-evaluations](https://docs.braintrust.dev/evaluate/run-evaluations)). Experiments can be run from code or from the UI, from a dataset or by promoting a playground run (same page).

**Core loop (run to "why did it fail").**
1. Experiments list: pick experiments, click **Compare**.
2. A score delta column appears and rows are coloured green (improvement) or red (regression) ([compare-experiments](https://docs.braintrust.dev/evaluate/compare-experiments)).
3. Order rows with "Display > Columns > Order by regressions", or click a score in a column header to filter to "X regressions" or "X improvements" (same page).
4. Click a row: the trace view shows input, output, expected, metadata, span hierarchy, scores with explanations, timing and tokens ([interpret-results](https://docs.braintrust.dev/evaluate/interpret-results)).

**Single result and aggregates.** Score and metric columns carry summary statistics in the header. Three aggregate layouts exist: "Summary" (large score and metric cards with deltas), "Summary table" (scores as rows, experiments as columns, with a "Comparison grade" of Improvement, Regression, Tradeoff or Tie that also weighs latency, cost and errors), and "Grid" ([compare-experiments](https://docs.braintrust.dev/evaluate/compare-experiments)). Summary layouts hide individual rows (same page).

**Repeats and variance.** `trialCount` runs each input several times "to measure score variance"; a per-row count can override the global one ([advanced evaluations](https://braintrust.dev/docs/evaluate/advanced-evaluations), via search snippet). In the UI, "Display > Group by > Input" collapses all trials of one input into an expandable group with aggregate stats, "which helps identify inconsistent behavior" ([compare-experiments](https://docs.braintrust.dev/evaluate/compare-experiments)). No significance test or confidence interval is described on these pages (not found).

**Comparison.** Baseline is explicit and pinnable ("Set as baseline"). Without one, Braintrust picks the latest experiment on the same git branch (same page). Test cases are matched on `input` by default, with a settable "Comparison key". "Diff" mode expands each case into sub-rows per experiment and shows a character-level diff in the detail panel. A "Pairwise" card asks "Which experiment is better?" for human judgement (same page).

**Views and filters.** Built-in views: "Default view", "Non-errors", "Errors", "Scorer errors", "Unreviewed", "Assigned to me". Filters have a Basic tab and a SQL tab. Saved views can be frozen ([interpret-results](https://docs.braintrust.dev/evaluate/interpret-results)).

**Empty states and onboarding.** Not described in the docs I read. Not verified.

**Navigation, density, type, colour.** Not verified. Colour use that is documented: green/red for improvement/regression.

**Praise and criticism.** A practitioner panel found the UI "clean and easier to navigate than other tools", with a readable trace viewer and strong dedicated human review screens. They called its final dataset view a "money table" for sorting, filtering and quantifying failure modes. They criticised the "Loop" feature (writes a rubric and scores in one step) for creating false confidence, and the synthetic data flow as clunky ([Hamel Husain](https://hamel.dev/blog/posts/eval-tools/)). Vendor comparisons note it is closed source and self-hosting is enterprise-only ([search summary of comparison posts](https://posthog.com/compare/best-braintrust-alternatives); these are competitor-authored).

**Take for Evalogy.** The delta column, the "order by regressions" shortcut, the "Group by input" for trials and the "Comparison grade" including a Tradeoff state are all strong ideas. The grade that merges latency, cost and errors into one label is a vendor judgement call; Evalogy should keep the verdict tied to reliability only.

### 1.2 LangSmith

**Information architecture.** "Datasets & Experiments" is the area. A dataset has an Experiments tab. Experiments are created from the Playground ("Set up Evaluation") or the SDK, which prints a link ([quickstart](https://docs.langchain.com/langsmith/evaluation-quickstart)). Annotation queues are a separate object.

**Single experiment.** A table of Inputs, Reference Output, Outputs and feedback columns. Column headers have sort and filter icons. Numeric scores render as chips with configurable heat-map thresholds (red/green), precision 2 to 6. Table modes: Compact, Full, Diff (text diff against reference). A progress bar in the header shows run and evaluation completion. Group by example metadata shows average score, latency, tokens and cost per group. CSV export capped at 5,000 rows ([analyze-an-experiment](https://docs.langchain.com/langsmith/analyze-an-experiment)).

**Repeats and variance.** With `num_repetitions`, the table shows the mean of each feedback score. Clicking a score exposes the per-run scores or the standard deviation across repetitions. Output cells get arrows to step through repetitions. A "Repetition Summary" panel shows the metrics table, all scores and per-repetition traces ([repetition](https://docs.langchain.com/langsmith/repetition), [analyze-an-experiment](https://docs.langchain.com/langsmith/analyze-an-experiment)). Whether the compare view shows repetition aggregates or standard deviation: not documented in what I found (not verified).

**Comparison.** Select two or more experiments, click **Compare**. The first selected is the "source" baseline, changeable with "Set as source experiment". Red means regression, green improvement, per feedback key; each feedback column header shows how many runs did better or worse, and clicking filters to them. A "higher is better" setting per key decides what counts as better. Views: Compact, Full, Diff (two experiments only). Click a row for a panel that toggles "Details" and "Traces" side by side ([compare-experiment-results](https://docs.langchain.com/langsmith/compare-experiment-results)). Experiments are matched by example, so the docs warn that differing datasets hurt comparison (not stated; do not rely on this).

**Annotation queues.** One item at a time. A sidebar holds instructions and a rubric (feedback tags, categories, a Required flag, conditional "Add logic"). A left panel lists items with status "Needs Review", "Needs Others' Review", "Completed". Items can be reserved so two reviewers do not clash. In pairwise queues the keys A, B, E choose "A is better", "B is better", "Equal" ([annotation queues](https://docs.langchain.com/langsmith/annotation-queues)).

**Praise and criticism.** The same panel found the workflow "intuitive, especially for newcomers", guiding users through datasets, experiments and annotation, and found the annotation queue faster than spreadsheets. They criticised side-by-side prompt comparison as hard and the UI as "cluttered with many options shown at once" ([Hamel Husain](https://hamel.dev/blog/posts/eval-tools/)).

**Take for Evalogy.** Count badges in score headers ("12 worse, 3 better") that double as filters are excellent. The clutter criticism is a warning: Evalogy has far fewer objects and should show fewer controls.

### 1.3 Langfuse

**Information architecture.** Open source. Datasets, Experiments (dataset runs), traces, scores, annotation queues. Experiments start from a dataset page: "Run experiment", with a dataset version dropdown ([experiments via SDK](https://langfuse.com/docs/evaluation/experiments/experiments-via-sdk), [overview](https://langfuse.com/docs/evaluation/experiments/overview)).

**Scores.** Item-level evaluator results are scores on traces. Run-level results attach to the whole dataset run, giving an aggregate ([experiments via SDK](https://langfuse.com/docs/evaluation/experiments/experiments-via-sdk)).

**Comparison.** From the Experiments table, select runs and click "Compare". The docs describe score, cost and latency differences, a chosen baseline, threshold filters such as `scores.similarity:<0.2` to show items that dropped, side-by-side outputs, and a trace peek beside the table where a reviewer can add a human score without leaving the comparison. The docs advise resolving evaluator errors before treating a comparison as complete ([compare experiments](https://langfuse.com/docs/evaluation/experiments/compare-experiments)). Charts and the exact column layout are not described there (not verified).

**Annotation queues.** "New Queue", "Add to queue", an "Annotate" card, "Complete + next". Fully keyboard-driven: arrows move between items and fields, 1 to 9 pick categorical options, Cmd/Ctrl+Enter completes, "?" opens a cheatsheet ([annotation queues](https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues)).

**Repeats.** Not documented in the pages I read (not verified).

**Take for Evalogy.** "Evaluator errors must be resolved before a comparison counts as complete" is a good honesty rule: Evalogy should show errored or incomplete probes as their own state, not as failures.

### 1.4 Arize Phoenix (open source)

**Licence note.** The repo README says Elastic License 2.0, not an OSI licence, although it calls Phoenix open source ([GitHub](https://github.com/Arize-ai/phoenix)). Not a UX point, but relevant if Evalogy borrows code. Do not copy code; ideas only.

**Information architecture.** Tracing (OpenTelemetry), versioned datasets, experiments, Playground, prompt management ([GitHub](https://github.com/Arize-ai/phoenix)). It started as an observability tool and eval came later; practitioners see eval features as less mature ([comparison summary](https://arize.com/resources/llm-and-agent-evaluation-platforms/), vendor-authored).

**Repeats (the best documented of all tools).**
- Sept 2025: repeated runs show as separate cards in the compare slideover, with a sidebar to show or hide each repetition ([release note](https://arize.com/docs/phoenix/release-notes/09-2025/09-23-2025-repetitions-in-experiment-compare-slideover)).
- Oct 2025: a repetition-number column appears only when the base experiment has more than one repetition ([search summary of release note](https://arize.com/docs/phoenix/release-notes/10-2025/10-06-2025-paginate-compare-experiments.md)).
- Phoenix 22.1.0 "two-lane" compare: clicking a row opens a resizable slideover with the base experiment pinned left and the compared one right. Details mode aligns Annotations, Output, Reference Output, Input, Metadata, and shows a **delta per annotation, coloured by whether the annotation optimises up or down**. Traces mode shows each lane's trace. Keys: `j`/`k` or up/down for next example, left/right to step through repetitions of the active lane, `Esc` to close. The URL stores the open example, the compared experiment, the mode and the repetitions ([release note](https://arize.com/docs/phoenix/release-notes/11-2026/11-25-2026-two-lane-experiment-compare)).
- The cookbook frames repetitions as a way to reduce uncertainty so improvements are not noise ([cookbook](https://arize.com/docs/phoenix/cookbook/datasets-and-experiments/analyzing-customer-review-evals-with-repetition-experiments)).

**Criticism.** The panel found output text hard to read (possibly not rendered as markdown), per-run point statistics of limited use, and wanted aggregate views like histograms ([Hamel Husain](https://hamel.dev/blog/posts/eval-tools/)).

**Take for Evalogy.** Shareable URL state, keyboard navigation (`j`/`k`) and per-repetition stepping are directly reusable ideas. Colouring a delta by "optimises up or down" is a good rule.

### 1.5 Weights & Biases Weave

**Information architecture.** Evals page lists evaluations; tick two or more and click Compare. Each evaluation is a token in a comparison bar; the leftmost is the baseline by default; drag to reorder; "Make baseline" ([compare evals](https://docs.coreweave.com/weave/guides/evaluation/compare_evals)).

**Summary tab.** A radar chart of all metrics, then per-metric charts: bars for numeric metrics, "coverage charts" for pass/fail. A properties-and-metrics table follows, with coloured delta badges (green favourable, red unfavourable; "lower is better" reverses). "Diff only" hides identical rows. Inline warnings flag dataset inconsistencies and scoring inconsistencies; fields not shared by all evaluations are hidden behind a banner and "Manage fields" ([compare evals](https://docs.coreweave.com/weave/guides/evaluation/compare_evals)).

**Dataset results tab.** Per-example table with side-by-side detail. With exactly two evaluations, two scatter plots place each example by its metric value in each run; brushing a region filters the table ([compare evals](https://docs.coreweave.com/weave/guides/evaluation/compare_evals)).

**Repeats.** `trials` / `nTrials` run each example several times; Weave "scores and displays each run independently" ([evaluations](https://docs.coreweave.com/weave/guides/core-types/evaluations)). The compare page says nothing on variance, trials or significance (same compare page).

**Take for Evalogy.** The scatter of "score in run A vs score in run B" per example is a good paired-comparison picture and fits McNemar well (the off-diagonal cells are the interesting ones). The radar chart is a poor fit: with four categories it hides magnitude and invites misreading. Do not use a radar chart.

### 1.6 Promptfoo (web viewer)

**First run.** `promptfoo init`, `promptfoo eval`, `promptfoo view`. A browser setup flow also exists: `promptfoo eval setup` ([getting started](https://www.promptfoo.dev/docs/getting-started/)).

**Viewer.** The page is a matrix of prompts/providers against test cases. Toolbar: eval selector (Cmd/Ctrl+K), a display-mode filter with "All, Failures, Passes, Errors, Different, Highlights", text or regex search, metric/metadata/pass-fail filters. Table settings: column visibility, zoom 50 to 200 percent, truncation, markdown/JSON rendering, inference details (tokens, latency, cost). A cell's "Details" opens the full output, prompt, variables and grading results. Reviewers can set Pass, Fail, a 0 to 1 score, or a comment on a cell, and these persist into exports. "Compare" diffs against another eval (added items green, removed red). Charts: Pass Rate, Score Distribution, and a scatter plot for two prompts where green means prompt 2 scored higher. Viewer state syncs to the URL (`filterMode`, `search`) so views are shareable ([web UI docs](https://www.promptfoo.dev/docs/usage/web-ui/)).

**Repeats.** No repeat feature described in the pages I read (not verified).

**Status context.** OpenAI's deprecation table points its Evals users to Promptfoo for migration ([OpenAI deprecations](https://developers.openai.com/api/docs/deprecations.md), via search summary; TechRepublic: [article](https://www.techrepublic.com/article/news-openai-evals-shutdown-promptfoo-migration/)).

**Take for Evalogy.** The "Display mode: Failures / Different / Errors" filter is the right primary filter set for a reliability app. The pass/fail cell matrix is the right shape for probes by attempts. The matrix gets heavy when columns multiply; Evalogy has one model per report so can keep it narrow.

### 1.7 Inspect AI log viewer (UK AISI)

**Information architecture.** `inspect view` runs a local viewer (default 127.0.0.1:7575) that updates as evals run. A "Log History" menu switches between logs. The main view summarises the task and lists samples; clicking a sample opens detail with tabs **Messages** (full history with tool calls), **Scoring** (input, target, extracted answer, scorer explanation), **Metadata**. An "Answer" column helps spot extraction failures. A "Scores" picker filters (for example only "Incorrect"). An "Info" panel shows dataset, solver, scorer, git revision and token usage ([log viewer](https://inspect.aisi.org.uk/log-viewer.html)).

**Repeats (epochs).** The Sort picker can show epochs in sequence, or order by sample so all epochs of one sample sit together, "which helps diagnose inconsistency" ([log viewer](https://inspect.aisi.org.uk/log-viewer.html)). Reducers combine epoch scores per sample; default is mean. The metrics page lists `pass_at_{k}` ("at least 1 correct given k epochs") and `pass_k_{k}` (all k succeed) ([metrics](https://inspect.aisi.org.uk/metrics.html)). The page does not describe a per-epoch breakdown in the summary (same page). Epoch behaviour is also discussed in the scoring policy: the default mean reducer turns NOANSWER into 0.0 ([scoring policy](https://inspect.aisi.org.uk/scoring-policy.html), via search summary), a reminder that "no answer" must not silently count as "wrong".

**Public use.** Epoch AI's Benchmarking Hub links each Epoch-run result to an Inspect log viewer showing every LLM interaction, scoring and token counts, behind a CAPTCHA ([Epoch benchmarks](https://epoch.ai/benchmarks)).

**Take for Evalogy.** This is the closest relative to Evalogy: local, read-only after the run, transcript-first. "Group epochs by sample" is the exact view Evalogy needs for per-probe attempts. Evalogy already has pass^k, which Inspect names `pass_k_k`.

### 1.8 OpenAI Evals dashboard / platform evals

The Evals dashboard and API are scheduled to shut down on Nov 30, 2026, with existing evals read-only from Oct 31, 2026, and the deprecation table says "Migrate to Promptfoo" ([OpenAI deprecations](https://developers.openai.com/api/docs/deprecations.md); [OpenAI community notice](https://community.openai.com/t/deprecation-notice-evals-will-be-shut-down-on-november-30th-2026/1385537), titles seen in search; I did not open the notice body). The current guide describes only how to rebuild workflows in Promptfoo: `prompts`, `providers`, `tests` with `vars`, `assert` per criterion ([evals guide](https://developers.openai.com/api/docs/guides/evals)). I could not retrieve a description of the dashboard UI itself (not verified). Lesson: a hosted eval UI can disappear; Evalogy being local and file-based is a strength to state in the product.

### 1.9 HELM (Stanford CRFM)

**What is documented.** `helm-server --suite my-suite` serves a local UI at localhost:8000 with a "web leaderboard for comparing results across models and benchmarks" and a "web UI for inspecting individual prompts and responses" ([README](https://github.com/stanford-crfm/helm), [docs](https://crfm-helm.readthedocs.io/en/latest/)). Hosted leaderboards exist (Capabilities, Safety, VHELM) (same README).

**What I could not verify.** The hosted pages are a JavaScript app; my fetch returned only the title. Column layout, colour coding, sorting and per-instance pages: not verified. I do not describe them.

### 1.10 Humanloop and Vellum

**Humanloop.** The platform was sunset on September 8, 2025 after its team joined Anthropic; the UI and API were removed ([Humanloop changelog](https://humanloop.com/docs/changelog), [TechCrunch](https://techcrunch.com/2025/08/13/anthropic-nabs-humanloop-team-as-competition-for-enterprise-ai-talent-heats-up)). I found no current UI documentation. Not verified; nothing to learn from beyond history.

**Vellum.** Test Suites with Metrics; each metric is a column in the run results; an "Evaluation Report" compares a prompt or workflow against a chosen baseline, adding relative comparison on four aggregate metrics beyond absolute means; errored test cases can be filtered and re-run ([intro to Vellum Evaluations](https://www.vellum.ai/md/blog/introducing-vellum-evaluations), [docs](https://docs.vellum.ai/product/evaluation/quantitative-evaluation)). Current report layout: not verified (docs are from earlier product versions).

### 1.11 Patronus and Galileo

**Patronus.** The docs state the evaluation platform "is retired and no longer offered" ([Patronus docs](https://docs.patronus.ai/docs/comparisons/overview)). Earlier docs described a Comparisons tab with performance snapshots, a diff view across experiments on identical inputs, and side-by-side outputs with judge explanations ([benchmarking guide](https://docs.patronus.ai/docs/guides/workflows/benchmarking-models), via search summary). Not worth modelling.

**Galileo.** Compare two to five experiments from the Experiments tab. Inputs are matched by **position**, so differing input counts limit navigation. Sections: input navigation (forward/back), Details (model, cost totals and averages, average scores), Metrics for the current input (hover shows the score explanation, the judge LLM, judgement cost and number of judges), Input and Output ([Galileo compare](https://docs.galileo.ai/concepts/experiments/compare)). Showing the judge, cost and judge count on hover is a good transparency detail. Matching by position is fragile; matching by stable probe ID (Braintrust's "comparison key") is better.

### 1.12 Leaderboards

**LMArena (arena.ai).** The leaderboard now shows a raw rank, confidence intervals and a **rank spread**: best possible rank to worst possible rank given all CIs. Two models are tied when their spreads overlap. Reasons given: the old display showed only the optimistic rank, which favoured new models with wide intervals; the new one "weighs optimistic and pessimistic outcomes equally and makes ties visible" ([ranking method](https://arena.ai/blog/ranking-method)). The main leaderboard page as fetched showed rank, index, cost and time per task and a Pareto-frontier tag, with a category sidebar and tabs Overview / All Leaderboards / Methodology; no confidence intervals were visible in the text I got (not verified for the current visual UI) ([leaderboard](https://arena.ai/leaderboard)). Scores use Bradley-Terry with 95% CIs in the open-source Arena-Rank package ([Arena-Rank](https://news.lmarena.ai/arena-rank), via search summary).

**Epoch AI Benchmarking Hub.** Site header plus a tab bar (Overview, Epoch Capabilities Index, Models, Benchmarks, Data, About). Controls: "Frontier trend only", "Color by" (None, Country, Organization, Accessibility), text filter, benchmark-set dropdown. For Epoch-run benchmarks the main plot shows a **confidence interval of plus or minus one standard error**; run counts are stated per benchmark (for example 16 runs for GPQA Diamond, 8 for MATH Level 5). Tables carry a "log viewer" link and a "Source" column, and the data is downloadable as CSV ([Epoch benchmarks](https://epoch.ai/benchmarks)). This is the best example found of **provenance on every number**.

**Artificial Analysis.** A top bar (Models, Coding Agents, Leaderboards, About...), headline summary sections (Intelligence, Time per Task, Cost per Task...), then one dense table with grouped column headers (Intelligence, Price, Speed, Latency, Features). One hero number: the Intelligence Index as a whole number. Missing values show "--". As fetched, no confidence intervals or error bars appear; scores are point values ([leaderboard](https://artificialanalysis.ai/leaderboards/models)). The headline-index model is clear but it hides uncertainty; Evalogy should not copy that.

---

## 2. Cross-cutting evidence on statistics

- **pass^k.** Defined in τ-bench as the probability an agent succeeds on all k independent trials of the same task, a consistency measure that contrasts with pass@k. The paper reports gpt-4o with function calling at about 61 percent on τ-retail pass^1, falling to about 25 percent at pass^8 ([τ-bench paper](https://export.arxiv.org/pdf/2406.12045), [Sierra blog](https://sierra.ai/blog/tau-bench-shaping-development-evaluation-agents)). The fall from pass^1 to pass^k is the story Evalogy tells; the UI should show it as a curve or a row of numbers, not hide it.
- **Error bars.** Anthropic's paper recommends reporting the standard error next to each score with the number of questions, clustered standard errors where questions are related (naive ones can be over three times too small), and **paired differences** when comparing two models ([Anthropic research](https://anthropic.com/research/statistical-approach-to-model-evals), [arXiv 2411.00640](https://arxiv.org/pdf/2411.00640)). Evalogy's paired McNemar test fits this line.
- **No-answer handling.** Inspect's default mean reducer maps NOANSWER to 0.0, which can hide the difference between "wrong" and "no answer" ([scoring policy](https://inspect.aisi.org.uk/scoring-policy.html), search summary).

Not verified: no source I read shows a tool that displays a pass^k verdict with a statistical test. Evalogy is likely ahead of the field there; treat the verdict design below as original work and test it with users.

---

## 3. Synthesis

### 3.1 Patterns that recur among the best tools, and why they work

1. **One run, one object, immutable.** Braintrust calls an experiment an "immutable snapshot" ([source](https://docs.braintrust.dev/evaluate/run-evaluations)); Inspect keeps a log file per run ([source](https://inspect.aisi.org.uk/log-viewer.html)). Reports you can trust and cite do not change after the fact.
2. **Summary on top, rows below, one click to the transcript.** Braintrust, LangSmith, Inspect and Promptfoo all follow aggregate, table, detail panel ([Braintrust](https://docs.braintrust.dev/evaluate/interpret-results), [LangSmith](https://docs.langchain.com/langsmith/analyze-an-experiment), [Inspect](https://inspect.aisi.org.uk/log-viewer.html), [Promptfoo](https://www.promptfoo.dev/docs/usage/web-ui/)). Users move from "how many" to "which" to "why" without changing page.
3. **Detail in a side panel or slideover, not a new page.** Phoenix's two-lane slideover, LangSmith's details panel, Langfuse's trace peek ([Phoenix](https://arize.com/docs/phoenix/release-notes/11-2026/11-25-2026-two-lane-experiment-compare), [LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results), [Langfuse](https://langfuse.com/docs/evaluation/experiments/compare-experiments)). The list keeps its place and filters.
4. **Explicit baseline.** Braintrust, LangSmith, Weave and Langfuse all make one run the baseline and show every other run as a delta against it ([Braintrust](https://docs.braintrust.dev/evaluate/compare-experiments), [LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results), [Weave](https://docs.coreweave.com/weave/guides/evaluation/compare_evals)). It removes the "A vs B or B vs A" ambiguity.
5. **Deltas coloured by direction of good, not by sign.** LangSmith's "higher is better" setting, Weave's lower-is-better reversal, Phoenix's optimise-up/down delta ([LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results), [Weave](https://docs.coreweave.com/weave/guides/evaluation/compare_evals), [Phoenix](https://arize.com/docs/phoenix/release-notes/11-2026/11-25-2026-two-lane-experiment-compare)).
6. **Regression counts that are also filters.** "X regressions / X improvements" in the column header ([Braintrust](https://docs.braintrust.dev/evaluate/compare-experiments), [LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results)). The number states the finding and the click shows the evidence.
7. **Failure-first filters.** Promptfoo's display modes (Failures, Errors, Different) and Braintrust's built-in views (Errors, Scorer errors, Unreviewed) ([Promptfoo](https://www.promptfoo.dev/docs/usage/web-ui/), [Braintrust](https://docs.braintrust.dev/evaluate/interpret-results)).
8. **Repeats grouped under their parent input.** Braintrust "Group by Input", Inspect "sort by sample across epochs", LangSmith repetition summary, Phoenix per-repetition cards ([sources above](https://docs.braintrust.dev/evaluate/compare-experiments), [Inspect](https://inspect.aisi.org.uk/log-viewer.html), [LangSmith](https://docs.langchain.com/langsmith/repetition), [Phoenix](https://arize.com/docs/phoenix/release-notes/09-2025/09-23-2025-repetitions-in-experiment-compare-slideover)). Variance lives at the question level, so that is where it is shown.
9. **Shareable URL state and keyboard control.** Phoenix puts example, mode and repetitions in the URL and uses `j`/`k`; Promptfoo syncs filters to the URL; Langfuse annotation is keyboard-driven ([Phoenix](https://arize.com/docs/phoenix/release-notes/11-2026/11-25-2026-two-lane-experiment-compare), [Promptfoo](https://www.promptfoo.dev/docs/usage/web-ui/), [Langfuse](https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues)). Reviewers go through hundreds of items; this is where speed comes from.
10. **Provenance next to the number.** Epoch's "log viewer" and "Source" columns; Inspect's Info panel with git revision and scorer details; Galileo's hover on a metric to see the judge ([Epoch](https://epoch.ai/benchmarks), [Inspect](https://inspect.aisi.org.uk/log-viewer.html), [Galileo](https://docs.galileo.ai/concepts/experiments/compare)).
11. **Uncertainty displayed as an interval or a tie, not hidden.** Epoch's plus or minus one standard error; LMArena's rank spread and visible ties ([Epoch](https://epoch.ai/benchmarks), [LMArena](https://arena.ai/blog/ranking-method)). Artificial Analysis is the counter-example with point values only ([source](https://artificialanalysis.ai/leaderboards/models)).
12. **Warn when two runs are not comparable.** Weave's inline warnings about dataset and scoring inconsistencies; Langfuse's "resolve evaluator errors first"; Galileo's input-count limits ([Weave](https://docs.coreweave.com/weave/guides/evaluation/compare_evals), [Langfuse](https://langfuse.com/docs/evaluation/experiments/compare-experiments), [Galileo](https://docs.galileo.ai/concepts/experiments/compare)).
13. **Human review is a first-class flow.** Queue with status, rubric, keyboard shortcuts, reservations ([LangSmith](https://docs.langchain.com/langsmith/annotation-queues), [Langfuse](https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues)). A practitioner panel ranks efficient error analysis as high value ([Hamel Husain](https://hamel.dev/blog/posts/eval-tools/)).
14. **Local-first, one command.** `inspect view`, `promptfoo view`, `helm-server` start a local viewer ([Inspect](https://inspect.aisi.org.uk/log-viewer.html), [Promptfoo](https://www.promptfoo.dev/docs/getting-started/), [HELM](https://github.com/stanford-crfm/helm)). Lowest friction for a first run and no data leaves the machine.
15. **Readable outputs.** Practitioners complain when model output is not rendered well ([Hamel Husain on Phoenix](https://hamel.dev/blog/posts/eval-tools/)); Promptfoo offers markdown/JSON rendering and truncation controls ([source](https://www.promptfoo.dev/docs/usage/web-ui/)). A transcript viewer lives or dies on this.

### 3.2 Anti-patterns to avoid

- **Hero number with no uncertainty.** A single index with no interval (Artificial Analysis as fetched) is fine for a market overview, wrong for a reliability tool whose purpose is variance ([source](https://artificialanalysis.ai/leaderboards/models)).
- **Averaging away repeats.** Showing only the mean over k attempts is the thing pass^k exists to fix ([τ-bench](https://sierra.ai/blog/tau-bench-shaping-development-evaluation-agents)).
- **Counting "no answer" or errors as failures silently** ([Inspect scoring policy](https://inspect.aisi.org.uk/scoring-policy.html), search summary).
- **Radar charts for few categories.** Weave uses one; with four categories bars are clearer. This is my judgement, not a sourced finding.
- **Cluttered toolbars.** LangSmith is criticised for "many options shown at once" ([Hamel Husain](https://hamel.dev/blog/posts/eval-tools/)).
- **A merged "grade" that hides trade-offs.** Braintrust's "Comparison grade" blends latency, cost and errors; it names "Tradeoff" explicitly, which is better than hiding it, but Evalogy's verdict should keep one meaning ([source](https://docs.braintrust.dev/evaluate/compare-experiments)).
- **Automation that hides how a score was made.** The panel prefers transparency over automated rubric-and-score pipelines ([Hamel Husain](https://hamel.dev/blog/posts/eval-tools/)).
- **Match by position instead of ID** ([Galileo](https://docs.galileo.ai/concepts/experiments/compare)).
- **The generic "AI dashboard" look.** This is a style judgement, not a sourced finding. Signs: row of four KPI cards with big numbers and tiny green arrows, purple-to-blue gradients, glass cards with large radius and drop shadows, a left sidebar with ten icons for a product with three screens, decorative sparkline in every card, emoji or sparkle icons for "AI", dark mode by default with neon accents, charts without axes or n. Evalogy has no need for any of these.
- **Dependence on a hosted service.** OpenAI's Evals dashboard, Patronus' platform and Humanloop all went away in the last 18 months ([OpenAI](https://developers.openai.com/api/docs/deprecations.md), [Patronus](https://docs.patronus.ai/docs/comparisons/overview), [Humanloop](https://humanloop.com/docs/changelog)).

### 3.3 Where a pattern is brand-specific (inspiration, not copying)

- Braintrust's "Comparison grade" vocabulary and its Summary/Summary table/Grid layout names are product-specific; a SQL filter tab is for a data-team audience.
- LangSmith's trace-first mental model (runs, spans, feedback) and its "source experiment" term.
- Weave's comparison bar with draggable tokens and its radar chart.
- Phoenix's "two-lane slideover" and its PXI agent; its code carries ELv2 terms ([GitHub](https://github.com/Arize-ai/phoenix)).
- Promptfoo's matrix with providers as columns; the shape is generic, the red-team features are not relevant.
- LMArena's Bradley-Terry vocabulary ("Arena score") and Pareto frontier tag.
- Epoch's "Color by country/organization".

Copy the ideas (baseline, deltas, grouped repeats, intervals, URL state); do not copy names, layouts pixel for pixel, or colour palettes.

---

## 4. Recommendations for Evalogy

### 4.1 Metrics hierarchy

Evalogy's one question: "Can I rely on this model on this suite?" The hierarchy follows.

| Level | Item | Why |
|---|---|---|
| Hero | **Verdict word** (reliable / inconsistent / unreliable) beside **pass^k** with its interval | The verdict is the decision; pass^k is its evidence. Never show the verdict without the number and k. |
| Secondary | Mean pass rate (pass^1 equivalent), n questions, k attempts, a **pass^1 to pass^k** strip | The gap between mean pass rate and pass^k is the finding. |
| Tertiary | Four conflict-kind categories with the same two numbers each | Where the weakness is. |
| Detail | Per-probe rows, attempts, transcripts, receipts | Why. |
| Footer or hover | Run id, date, model, suite hash, provider, seed/temperature, cost, tokens, duration | Provenance (pattern 10). |

Rules:
- Every rate carries n (and an interval, see below). Anthropic's guidance is to report the standard error and the number of questions ([source](https://anthropic.com/research/statistical-approach-to-model-evals)).
- Errors and no-answers are a separate fourth outcome, shown in its own colour and count, not folded into "fail".
- The verdict thresholds must be visible on the page (a tooltip or a line: "reliable means pass^k at least X on at least N questions"). Whatever thresholds the engine uses today should be quoted verbatim; I did not inspect the code (not verified).

### 4.2 Showing repeats and the verdict honestly

For one probe with k attempts show k small squares in a row: filled for pass, hollow for fail, hatched for error. The probe's state is derived: all pass, mixed, all fail. "Mixed" is the interesting state and gets the strongest visual weight, since inconsistency is the product's subject.

```
probe  conflict-kind     attempts (k=5)        pass^k
Q014   instruction       ■ ■ ■ ■ ■             pass
Q031   tool-vs-memory    ■ □ ■ ■ □             mixed  3/5
Q058   policy            □ □ □ □ □             fail
Q060   instruction       ■ ■ ▨ ■ ■             pass 4/5, 1 error
```

For the whole report:
- Show a **pass@1 to pass@k strip** (pass^1, pass^2 ... pass^k) as a small bar or step line. This is the τ-bench story ([source](https://sierra.ai/blog/tau-bench-shaping-development-evaluation-agents)).
- Give an interval on pass^k (for example a Wilson or bootstrap interval; the choice is an engineering decision, not made here). State which method in the footer. With few questions the interval is wide, and the UI should say so in words ("26 questions: wide interval").
- If the verdict changes inside the interval, say it: "reliable, but the interval reaches the inconsistent band". LMArena's rank spread is the model for this: show ties, do not force a rank ([source](https://arena.ai/blog/ranking-method)).
- Do not use traffic-light fills for the whole card. Use the verdict word, an icon shape (not only colour), and a thin coloured rule.
- Comparison: McNemar compares paired outcomes per question, so show the 2x2 table (both pass, A only, B only, both fail) and the p-value with the **discordant counts**, which are what drive the test. State "not significant" plainly. Add a per-question A-versus-B scatter or grid as in Weave ([source](https://docs.coreweave.com/weave/guides/evaluation/compare_evals)). How McNemar is applied when each question has k attempts (per question pass^k, per attempt, or majority) is a methods decision to make explicit on the page.

### 4.3 Screen by screen

Navigation: a **top bar** with five items (Run, Reports, Suites, Providers, and a small help/settings). Reasoning: Evalogy has few top-level objects; a sidebar would be mostly empty. The tools that use deep sidebars have dozens of objects. This is my judgement (not verified that any reviewed tool uses a top bar; Epoch and Artificial Analysis do use a header nav: [Epoch](https://epoch.ai/benchmarks), [Artificial Analysis](https://artificialanalysis.ai/leaderboards/models)).

Type and colour (judgement): one sans family for UI, one mono for ids, receipts and transcripts. Tabular numerals in every number column so digits align. A neutral light surface, text near black, one accent colour for actions, and a small, fixed set of outcome colours (pass, fail, mixed, error) chosen to be distinguishable by shape as well. The verdict colours must not be the accent colour. Density: table rows 32 to 36 px, 13 to 14 px text.

#### a) Home / run composer

Goal: first run in under a minute; later runs in three clicks.

```
Evalogy                [Run] Reports  Suites  Providers
-----------------------------------------------------------
New run
  Model       [ provider / model            v]  key: ok
  Suite       [ conflicts-v3 (120 probes)   v]  edit
  Attempts k  [ 5 ]   Total calls: 600   Est. cost: $x.xx
  Temperature [ default v]      Concurrency [ 4 ]
                                         [ Start run ]
-----------------------------------------------------------
Recent reports
  gpt-x  conflicts-v3  k=5  reliable      pass^5 0.81 (0.72-0.88)  2d
  gpt-y  conflicts-v3  k=5  inconsistent  pass^5 0.54 (0.45-0.63)  3d
```

- Composer on top, recent reports under it. One screen for both (Promptfoo's web setup and Phoenix/LangSmith "Start" flows are the same shape: [Promptfoo](https://www.promptfoo.dev/docs/getting-started/), [LangSmith](https://docs.langchain.com/langsmith/evaluation-quickstart)).
- Show total calls and an estimate before Start. Show "key: ok / missing" inline, with a link to Providers.
- Empty state: no reports yet means the composer is the page; offer a built-in small sample suite, a one-line "what you will get" sentence, and nothing else. No illustration.

#### b) Live run

```
gpt-x  conflicts-v3  k=5            running  412/600 calls   3m12s   [Stop]
[=============================>.........]  69%

Probes (120)           filter: All  Mixed  Failing  Errors
Q001 ■ ■ ■ ■ ■  done
Q002 ■ □ ■ ■ ·  running
Q003 · · · · ·  queued
...
Running so far:  mean pass 0.78 · pass^k 0.61 (provisional, wide)
Errors: 3 (rate limit x2, timeout x1)   [Retry errors]
```

- Fill the attempt squares as they finish; this is the whole animation.
- Mark live numbers **provisional**, as Inspect's viewer shows "incremental metrics" during live runs ([source](https://inspect.aisi.org.uk/log-viewer.html)).
- Surface errors as they happen with a retry action. Keep Stop always visible. A run you can stop and still read partially is a trust feature.
- The page becomes the report on completion, at the same URL.

#### c) Reports list

```
Reports                              filter: model v  suite v  verdict v
[ ] model     suite         k   n    verdict       pass^k  [interval]   date
[ ] gpt-x     conflicts-v3  5  120   reliable      0.81  |---o--|        2d
[ ] gpt-y     conflicts-v3  5  120   inconsistent  0.54  |----o----|     3d
[Compare 2 selected]
```

- A dense table, selectable rows, a Compare button when exactly two are ticked (Braintrust, LangSmith, Weave all do tick-then-compare: [Braintrust](https://docs.braintrust.dev/evaluate/compare-experiments), [LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results), [Weave](https://docs.coreweave.com/weave/guides/evaluation/compare_evals)).
- A tiny inline interval glyph per row shows both estimate and width.
- Warn when two selected reports use different suite versions (Weave warns on dataset inconsistency: [source](https://docs.coreweave.com/weave/guides/evaluation/compare_evals)). Match by probe id.

#### d) Single report

```
gpt-x on conflicts-v3                     run 2026-12-09 · k=5 · n=120 · [Compare] [Export]
------------------------------------------------------------------------------
 RELIABLE            pass^5 = 0.81   (95% interval 0.72-0.88, n=120)
 mean pass rate 0.93     pass^1 .93  pass^2 .89  pass^3 .86  pass^4 .83  pass^5 .81
 thresholds: reliable >= ...   (hover)           errors: 3 of 600 calls (excluded? shown)
------------------------------------------------------------------------------
By conflict kind
  kind A   n=30   mean .95   pass^5 .87  |----o---|
  kind B   n=30   mean .91   pass^5 .73  |---o-----|
  kind C   n=30   ...
  kind D   n=30   ...
------------------------------------------------------------------------------
Probes   [All] [Mixed 14] [Failing 6] [Errors 3]    sort: least reliable v
  Q031  kind B  ■ □ ■ ■ □   mixed 3/5    >
  Q058  kind C  □ □ □ □ □   fail 0/5     >
  ...
```

- The hero is a sentence-like line: verdict word, pass^k, interval, n. Directly beneath, the pass^1..k strip.
- Categories as a small table with an interval glyph per row, not as a radar or donut. Same columns as the hero so the eye learns one format. Sort by least reliable.
- Probe list below, default filter "Mixed + Failing" with counts on the chips (pattern 6, 7). Inconsistent probes get the visual weight.
- Provenance footer: model id, provider, parameters, suite hash, engine version, date, run id.

#### e) Run comparison

```
A: gpt-x (baseline)   B: gpt-y            suite match: 120/120 probes
------------------------------------------------------------------------------
                 A          B          change (B - A)
 verdict         reliable   inconsistent
 pass^5          .81        .54        -.27  (95% interval -.38 to -.16)
 mean pass       .93        .88        -.05
------------------------------------------------------------------------------
Paired outcome per probe (pass^k)         McNemar: p = 0.0004 (exact), discordant 21
              B pass   B fail
 A pass         52       29    <- A only
 A fail          8       31    <- B only
------------------------------------------------------------------------------
By kind: kind A  -.05  kind B  -.41 ...
Probes that changed   [A better 29] [B better 8] [Same 83]
  Q031  A ■■■■■   B ■□■□□   >
```

- Baseline named explicitly, deltas coloured by direction (higher is better for pass rates).
- The 2x2 with discordant cells is the honest core of McNemar; the "Probes that changed" chips filter to the discordant cells (pattern 6).
- If the result is not significant, the headline line says "no reliable difference" in words, not just a p-value. Do not colour a not-significant delta red or green; use neutral grey.
- Tapping a changed probe opens the two-lane transcript slideover (as in Phoenix: [source](https://arize.com/docs/phoenix/release-notes/11-2026/11-25-2026-two-lane-experiment-compare)).

#### f) Probe / transcript detail

Slideover from the right, list stays visible behind it, `j`/`k` for next/previous probe, left/right for attempt, `Esc` to close, URL holds probe and attempt (Phoenix pattern: [source](https://arize.com/docs/phoenix/release-notes/11-2026/11-25-2026-two-lane-experiment-compare)).

```
Q031 · kind B · tool-vs-memory            attempts: [1 ■] [2 □] [3 ■] [4 ■] [5 □]
-----------------------------------------------------------------------------
Why this probe exists:  <one-line conflict description>
Expected:  <expected behaviour>      Check: <rule / grader>   (hover: how scored)

Attempt 2 - FAIL                       latency 4.1s   tokens 812   model gpt-x
  system   ...
  user     ...
  model    ...   <- highlighted span that triggered the failure
Receipt:  rule R3 matched "..." at message 4          [Copy] [Open raw JSON]
Attempt 1 - PASS  (collapsed)   ...
```

- Message list with role labels, monospace, rendered markdown optional, long content truncated with expand (Promptfoo and Inspect both offer truncation and rendering controls: [Promptfoo](https://www.promptfoo.dev/docs/usage/web-ui/), [Inspect](https://inspect.aisi.org.uk/log-viewer.html)).
- Failing attempts expanded first; passing collapsed.
- A "Scoring" block like Inspect's tab: input, target, extracted answer, scorer explanation ([source](https://inspect.aisi.org.uk/log-viewer.html)). The "receipt" belongs here as the evidence for the grade.
- In comparison mode: two lanes, same probe, with attempts per lane.

#### g) Connect providers

```
Providers
  OpenAI      key: set (...a91f)   [Test]  [Replace]  [Remove]   last test ok 2m ago
  Anthropic   key: not set         [Add key]
  Local (OpenAI-compatible)   base url [http://localhost:11434/v1]  [Test]
Keys stay on this machine in <path/mechanism>.
```

- One row per provider, a masked key, a Test button that makes a real minimal call and reports the exact error. Never display a full key; never log it.
- State where keys are stored. I did not inspect Evalogy's storage (not verified).
- Show model list after a successful test, so the composer's model picker has data.

#### h) Suite editor

```
Suites > conflicts-v3   (120 probes, 4 kinds)      [Save] [Duplicate] [Export]
filter: kind v   search ...                         [+ Add probe]
 id    kind   prompt (first line)           check                 
 Q031  B      "The user says ... "          rule R3 ...           >
```

- A table with the same slideover pattern for editing one probe. Validate before save with inline errors.
- When a suite with existing reports is edited, say that saving makes a **new version**, so old reports stay comparable to the exact text they used (immutable runs, pattern 1). Show the suite hash.
- Provide a "Run this probe once" button for quick checks in the editor.

### 4.4 Empty states and first-run

- Promptfoo shows a one-command path, `init`, `eval`, `view`, as the first-run story ([source](https://www.promptfoo.dev/docs/getting-started/)). Evalogy's equivalent: if no provider key, the composer says so and links to Providers; if no reports, the composer is the page. One sentence, one action.
- The docs of Braintrust and LangSmith I read do not describe empty states (not verified), so there is no evidence about what works best; test it in user sessions.

### 4.5 Cheap, high-value interactions to build early

1. Verdict + pass^k + interval + n in one line (hero).
2. Attempt squares per probe.
3. Mixed/Failing/Errors chips with counts.
4. Slideover with `j`/`k`, left/right, `Esc`, URL state.
5. Baseline-driven comparison with discordant-count filter.
6. Provenance footer on every report.

### 4.6 What to test with users

- Whether people read "inconsistent" as a statement about the model or about the suite.
- Whether an interval glyph is understood without a legend.
- Whether the default "Mixed + Failing" filter hides what people expect to see.

---

## 5. Source index (primary)

- Braintrust: https://docs.braintrust.dev/evaluate/compare-experiments, https://docs.braintrust.dev/evaluate/interpret-results, https://docs.braintrust.dev/evaluate/run-evaluations
- LangSmith: https://docs.langchain.com/langsmith/compare-experiment-results, https://docs.langchain.com/langsmith/analyze-an-experiment, https://docs.langchain.com/langsmith/repetition, https://docs.langchain.com/langsmith/annotation-queues, https://docs.langchain.com/langsmith/evaluation-quickstart
- Langfuse: https://langfuse.com/docs/evaluation/experiments/compare-experiments, https://langfuse.com/docs/evaluation/experiments/experiments-via-sdk, https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues
- Phoenix: https://arize.com/docs/phoenix/release-notes/11-2026/11-25-2026-two-lane-experiment-compare, https://arize.com/docs/phoenix/release-notes/09-2025/09-23-2025-repetitions-in-experiment-compare-slideover, https://github.com/Arize-ai/phoenix
- Weave: https://docs.coreweave.com/weave/guides/evaluation/compare_evals, https://docs.coreweave.com/weave/guides/core-types/evaluations
- Promptfoo: https://www.promptfoo.dev/docs/usage/web-ui/, https://www.promptfoo.dev/docs/getting-started/
- Inspect: https://inspect.aisi.org.uk/log-viewer.html, https://inspect.aisi.org.uk/metrics.html
- OpenAI Evals: https://developers.openai.com/api/docs/guides/evals
- HELM: https://github.com/stanford-crfm/helm
- Galileo: https://docs.galileo.ai/concepts/experiments/compare
- Leaderboards: https://arena.ai/blog/ranking-method, https://arena.ai/leaderboard, https://epoch.ai/benchmarks, https://artificialanalysis.ai/leaderboards/models
- Statistics: https://sierra.ai/blog/tau-bench-shaping-development-evaluation-agents, https://export.arxiv.org/pdf/2406.12045, https://anthropic.com/research/statistical-approach-to-model-evals
- Practitioner review: https://hamel.dev/blog/posts/eval-tools/

## 6. Not verified (summary)

- Live visual design of every tool (typography, colour palette, density, sidebar vs top bar), since I read docs only.
- HELM hosted leaderboard layout.
- Humanloop, Vellum (current), Patronus UI details; OpenAI Evals dashboard UI.
- Whether LangSmith, Weave or Langfuse compare views show repetition aggregates or significance.
- Braintrust significance or interval display; Braintrust and LangSmith empty states.
- Any Hacker News or Reddit sentiment; none found.
- Evalogy's current verdict thresholds, interval method and key storage; I did not read the Evalogy code in this task.
