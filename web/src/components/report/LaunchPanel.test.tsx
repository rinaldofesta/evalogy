import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { comparisonFixture, runFixture } from "@/test/fixtures";
import type { ComparisonResult, Run, RunBreakdown } from "@/types";

vi.mock("@/api", () => ({ api: { compareRuns: vi.fn(), getRun: vi.fn(), listRuns: vi.fn() } }));
import { api } from "@/api";
import { CoverageSection, EffectSentence, FamilyBreakdown, LaunchPanel } from "./LaunchPanel";

afterEach(() => { cleanup(); vi.clearAllMocks(); });

const request = { ...runFixture().request, suite: "professional-services", launch: "L1" };
const none = runFixture({ id: "r-none", request: { ...request, condition: "none" } });
const onto = runFixture({ id: "r-onto", request: { ...request, condition: "ontology" } });
const questions = {
  matched: 299, both_pass: 180, a_wins: 4, b_wins: 61, both_fail: 54, discordant: 65, p_value: 1e-12, dropped: [],
  pass_k_a: 184 / 299, pass_k_b: 241 / 299, difference: 57 / 299, ci_low: 0.14, ci_high: 0.24,
};
const comparison: ComparisonResult = { ...comparisonFixture, compatible: true, intervention: "condition", unexpected_dimensions: [], questions };

describe("Launch report", () => {
  it("states the effect of the ontology on strict pass^k, question by question, with its interval and test", () => {
    render(<EffectSentence label="Ontology given to the agent" k={3} comparison={comparison} />);
    expect(screen.getByText(/62% → 81%/)).toBeInTheDocument();
    expect(screen.getByText(/\+19 points \(95% interval \+14 to \+24\)/)).toBeInTheDocument();
    expect(screen.getByText(/61 questions pass every attempt only with this condition, 4 only without it/)).toBeInTheDocument();
    expect(screen.getByText(/p < 0.0001/)).toBeInTheDocument();
  });

  it("says no reliable difference when the paired test does not reject", () => {
    render(<EffectSentence label="Ontology given to the agent" k={3}
      comparison={{ ...comparison, questions: { ...questions, b_wins: 3, a_wins: 2, discordant: 5, p_value: 1 } }} />);
    expect(screen.getByText(/No reliable difference/)).toBeInTheDocument();
  });

  it("refuses to state an effect when more than the condition differs", () => {
    render(<EffectSentence label="Ontology given to the agent" k={3}
      comparison={{ ...comparison, compatible: false, unexpected_dimensions: ["blueprint"] }} />);
    expect(screen.getByText(/not comparable, blueprint also differ/)).toBeInTheDocument();
    expect(screen.queryByText(/→/)).not.toBeInTheDocument();
  });

  it("never pairs a void run, and offers to relaunch its condition", () => {
    const voided: Run = { ...onto, status: "void", verdict: null, report: null };
    render(<MemoryRouter><LaunchPanel run={none} runs={[none, voided]} /></MemoryRouter>);
    expect(screen.getByText("void, not a result")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Relaunch this condition" })).toHaveAttribute("href", expect.stringContaining("suite=professional-services"));
    expect(screen.getByText(/no effect shown, a run is void/)).toBeInTheDocument();
    expect(api.compareRuns).not.toHaveBeenCalled();
  });

  it("compares the ontology run with the No help run of the same launch", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue(comparison);
    render(<MemoryRouter><LaunchPanel run={none} runs={[none, onto]} /></MemoryRouter>);
    await waitFor(() => expect(api.compareRuns).toHaveBeenCalledWith("r-none", "r-onto", "condition"));
    expect(await screen.findByText(/62% → 81%/)).toBeInTheDocument();
  });

  it("breaks results down by kind of question under its ontology layer, one column per condition", async () => {
    const breakdown = (rate: number): RunBreakdown => ({
      families: [
        { key: "lookup_no_link", layer: "structure", questions: 68, pass_k_rate: rate, mean_rate: rate, failure_causes: {} },
        { key: "permission_denied", layer: "governance", questions: 23, pass_k_rate: rate / 2, mean_rate: rate, failure_causes: { leaked_value: 5 } },
      ],
      levels: [{ key: "0", questions: 91, pass_k_rate: rate, mean_rate: rate, failure_causes: {} }],
      probes: [],
    });
    vi.mocked(api.getRun).mockImplementation(async (id) => ({ ...(id === "r-none" ? none : onto), breakdown: breakdown(id === "r-none" ? 0.5 : 0.9) }));
    render(<FamilyBreakdown run={none} runs={[none, onto]} />);
    expect(await screen.findByText("Permission denied")).toBeInTheDocument();
    expect(screen.getByText("Governance")).toBeInTheDocument();
    expect(screen.getAllByRole("columnheader", { name: "Ontology given to the agent" })).toHaveLength(2);
    expect(screen.getByText("leaked value (5)")).toBeInTheDocument();
  });

  it("shows dated questions apart from undated ones, only where a kind or level has dated questions", async () => {
    const stratum = (questions: number, rate: number) => ({ questions, pass_k_rate: rate });
    const breakdown = (rate: number): RunBreakdown => ({
      families: [
        { key: "lookup_no_link", layer: "structure", questions: 68, pass_k_rate: rate, mean_rate: rate, failure_causes: {}, dated: stratum(20, rate / 2), undated: stratum(48, rate) },
        { key: "permission_denied", layer: "governance", questions: 23, pass_k_rate: rate, mean_rate: rate, failure_causes: {}, dated: null, undated: stratum(23, rate) },
      ],
      levels: [{ key: "0", questions: 91, pass_k_rate: rate, mean_rate: rate, failure_causes: {}, dated: stratum(20, 0.25), undated: stratum(71, 0.75) }],
      probes: [],
    });
    vi.mocked(api.getRun).mockImplementation(async (id) => ({ ...(id === "r-none" ? none : onto), breakdown: breakdown(id === "r-none" ? 0.5 : 0.9) }));
    render(<FamilyBreakdown run={none} runs={[none, onto]} />);
    await screen.findByText("Permission denied");
    expect(screen.getAllByText("dated")).toHaveLength(2);
    expect(screen.getAllByText("undated")).toHaveLength(2);
    const dated = screen.getAllByText("dated")[0].closest("tr")!;
    expect(dated).toHaveTextContent("20");
    expect(dated).toHaveTextContent("25%");
    expect(dated).toHaveTextContent("45%");
  });

  it("shows no breakdown for a run on a historical suite", () => {
    render(<FamilyBreakdown run={runFixture()} runs={[]} />);
    expect(api.getRun).not.toHaveBeenCalled();
  });

  it("says which failures each missing class of elements would hide, against random removal", () => {
    const run = { ...onto, breakdown: { families: [], levels: [], probes: [], coverage: [
      { element_class: "periods", removed_questions: 10, failed_questions: 40, lost: 9, expected_lost: 1.3, p: 0.00001 },
      { element_class: "rules", removed_questions: 6, failed_questions: 40, lost: 1, expected_lost: 0.8, p: 0.6 },
    ] } };
    render(<CoverageSection run={run} />);
    expect(screen.getByText(/This run \(Ontology given to the agent\) failed 40 questions/)).toBeInTheDocument();
    expect(screen.getByText("Existence-period boundaries")).toBeInTheDocument();
    expect(screen.getByText("yes, p < 0.0001")).toBeInTheDocument();
    expect(screen.getByText("no, p = 0.6000")).toBeInTheDocument();
  });
});
