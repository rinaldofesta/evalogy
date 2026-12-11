import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runFixture } from "@/test/fixtures";

vi.mock("@/api", () => ({ api: { catalog: vi.fn(), getRun: vi.fn(), watchRun: vi.fn(), listRuns: vi.fn(), setRunArchived: vi.fn(), compareRuns: vi.fn() } }));
vi.mock("@/lib/exportReport", () => ({ downloadReport: vi.fn(), exportReportHtml: vi.fn() }));
import { api } from "@/api";
import { downloadReport } from "@/lib/exportReport";
import Report from "./Report";

class FakeSource { onmessage: ((event: { data: string }) => void) | null = null; onerror: (() => void) | null = null; close = vi.fn(); }
const view = (entry = "/reports/run-1") => render(<MemoryRouter initialEntries={[entry]}><Routes><Route path="/reports/:id" element={<Report />} /></Routes></MemoryRouter>);

afterEach(() => { cleanup(); vi.clearAllMocks(); });
beforeEach(() => {
  vi.mocked(api.catalog).mockResolvedValue({ defaults: { engine: "deterministic", suite: "starter", k: 3, scaffold: "baseline", seed: 0 }, suites: [{ name: "starter", label: "Starter", org: "starter", kind: "builtin", questions: 2, claims: 4, editable: false, kinds: {}, sources: [] }], models: [], providers: [], scorers: [], scaffolds: ["baseline"] });
  vi.mocked(api.getRun).mockResolvedValue(runFixture());
  vi.mocked(api.watchRun).mockReturnValue(new FakeSource() as unknown as EventSource);
  vi.mocked(api.listRuns).mockResolvedValue([]);
});

describe("Report", () => {
  it("shows the void run diagnostic without a verdict or report details", async () => {
    vi.mocked(api.getRun).mockResolvedValue(runFixture({ status: "void", error: "Void run: output truncated", report: null, verdict: null }));
    view();
    expect(await screen.findByText("Void run: output truncated")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Run again" })).toBeInTheDocument();
    expect(screen.queryByText("Details")).not.toBeInTheDocument();
    expect(screen.queryByText("Not reliable.")).not.toBeInTheDocument();
  });

  it("leads with the verdict, pass^k with its interval, and the server sentence", async () => {
    view();
    expect(await screen.findByText("Inconsistent")).toBeInTheDocument();
    expect(screen.getByText("Some answers change from one attempt to the next, so you cannot count on them.")).toBeInTheDocument();
    expect(screen.getByText("Right every time on 1 of 2 questions.")).toBeInTheDocument();
    expect(screen.getByText("pass^3", { selector: "dt" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /^50%, 95% interval 9–91%$/ })).toBeInTheDocument();
  });

  it("names the run condition in the header", async () => {
    vi.mocked(api.getRun).mockResolvedValue(runFixture({ request: { ...runFixture().request, condition: "ontology" } }));
    view();
    expect(await screen.findByRole("heading", { level: 1, name: /3 attempts per question · Ontology given to the agent$/ })).toBeInTheDocument();
  });

  it("draws pass^1 to pass^k from per-question attempt counts", async () => {
    view();
    // p1 passed 1 of 3, p2 passed 3 of 3: pass^1 = (1/3 + 1) / 2, pass^2 = (0 + 1) / 2, pass^3 = 1/2.
    expect(await screen.findByRole("img", { name: "pass^1 67%, pass^2 50%, pass^3 50%" })).toBeInTheDocument();
  });

  it("lists mixed questions first and filters them with counted chips kept in the URL", async () => {
    view();
    await screen.findByText("Inconsistent");
    const rows = screen.getAllByRole("row").filter((row) => row.getAttribute("tabindex") === "0");
    expect(rows.map((row) => row.textContent)).toEqual([expect.stringContaining("p1"), expect.stringContaining("p2")]);
    await userEvent.click(screen.getByRole("button", { name: "Never 0" }));
    expect(screen.getByText("No questions in this group.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Sometimes 1" }));
    expect(screen.getByText("p1")).toBeInTheDocument();
    expect(screen.queryByText("p2")).not.toBeInTheDocument();
  });

  it("opens a question from the URL, shows the failed attempt's evidence, and steps with j and Escape", async () => {
    view("/reports/run-1?q=p1");
    const panel = await screen.findByRole("dialog", { name: "question p1" });
    expect(panel).toHaveTextContent("Attempt 2 failed: committed to an answer when it should have refused");
    expect(panel).toHaveTextContent("The first value.");
    expect(panel).toHaveTextContent("wiki");
    await userEvent.keyboard("j");
    expect(await screen.findByRole("dialog", { name: "question p2" })).toHaveTextContent("Attempt 1 passed.");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("reopens the attempt named in the URL and names each attempt by its outcome", async () => {
    view("/reports/run-1?q=p1&a=1");
    const panel = await screen.findByRole("dialog", { name: "question p1" });
    expect(panel).toHaveTextContent("Attempt 1 passed.");
    expect(screen.getByRole("tab", { name: "Attempt 2: failed" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Attempt 2: failed" }));
    expect(panel).toHaveTextContent("Attempt 2 failed");
  });

  it("saves HTML and copies the exact three-line summary", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Save HTML" }));
    expect(downloadReport).toHaveBeenCalledWith(expect.objectContaining({ id: "run-1" }), "html");
    await userEvent.click(screen.getByRole("button", { name: "Copy summary" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledOnce());
    expect(writeText.mock.calls[0][0].split("\n")).toHaveLength(3);
  });

  it("names each candidate's condition in the Compare picker, so two runs of one model are told apart", async () => {
    vi.mocked(api.listRuns).mockResolvedValue([
      runFixture({ id: "run-2", request: { ...runFixture().request, condition: "none" } }),
      runFixture({ id: "run-3", request: { ...runFixture().request, condition: "ontology" } }),
    ]);
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Compare…" }));
    expect(await screen.findByText("starter · No help · k=3")).toBeInTheDocument();
    expect(screen.getByText("starter · Ontology given to the agent · k=3")).toBeInTheDocument();
  });

  it("hides Archive for bundled reports", async () => {
    vi.mocked(api.getRun).mockResolvedValue(runFixture({ source: "bundled" }));
    view();
    await screen.findByText("Inconsistent");
    expect(screen.queryByRole("button", { name: "Archive" })).not.toBeInTheDocument();
  });

  it("shows the live panel for a queued run", async () => {
    vi.mocked(api.getRun).mockResolvedValue(runFixture({ status: "queued", report: null, verdict: null, receipt: null }));
    view();
    expect(await screen.findByText("claude-sonnet-4 on starter")).toBeInTheDocument();
    expect(screen.getByText(/2 questions × 3 attempts = 6 answers/)).toBeInTheDocument();
    expect(screen.getByText("running…")).toBeInTheDocument();
  });
});
