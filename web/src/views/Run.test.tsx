import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Catalog, Plan, RunSpec } from "@/types";
import { runFixture } from "@/test/fixtures";

vi.mock("@/api", () => ({ api: { catalog: vi.fn(), dryRun: vi.fn(), startRun: vi.fn(), watchRun: vi.fn(), getRun: vi.fn(), saveProvider: vi.fn(), listRuns: vi.fn(), providerModels: vi.fn(), prepareOrganisation: vi.fn(), startLaunch: vi.fn() } }));
import { api } from "@/api";
import Run from "./Run";

const catalog: Catalog = {
  defaults: { engine: "deterministic", suite: "starter", k: 3, scaffold: "baseline", seed: 0 },
  suites: [{ name: "starter", label: "Starter", org: "starter", kind: "builtin", questions: 2, claims: 4, editable: false, kinds: {}, sources: [] }],
  models: [
    { id: "x/model", label: "Model", provider: "x", connected: true },
    { id: "grader/model", label: "Grader", provider: "x", connected: true },
  ],
  providers: [{ id: "x", label: "Provider X", connected: true, fields: [{ id: "api_key", env_var: "X_KEY", required: true }] }],
  scorers: [{ engine: "deterministic", version: "det-4" }], scaffolds: ["baseline"],
};
const ready = (request: RunSpec = runFixture().request): Plan => ({ blockers: [], diagnostics: [], provider: "x", ready: true, request: { ...request, grader: request.grader ?? null }, scorer_version: "det-4", suite: catalog.suites[0] });

afterEach(() => { cleanup(); vi.clearAllMocks(); });
beforeEach(() => {
  vi.mocked(api.catalog).mockResolvedValue(catalog);
  vi.mocked(api.dryRun).mockImplementation(async (spec) => ready(spec));
  vi.mocked(api.startRun).mockResolvedValue(runFixture({ status: "queued", report: null, verdict: null }));
  vi.mocked(api.listRuns).mockResolvedValue([runFixture()]);
  vi.mocked(api.providerModels).mockResolvedValue({ provider: "x", error: null, models: [
    { id: "x/model", label: "Model" }, { id: "grader/model", label: "Grader" },
  ] });
  vi.mocked(api.watchRun).mockReturnValue({ close: vi.fn(), onmessage: null, onerror: null } as unknown as EventSource);
});

const pick = async (label: string) => userEvent.click(await screen.findByRole("option", { name: new RegExp(`^${label}`) }));

describe("Run readiness", () => {
  it("lists the models the connected provider offers and plans a run for the one picked", async () => {
    render(<MemoryRouter><Run /></MemoryRouter>);
    expect(await screen.findByText("Provider X", { selector: "li" })).toBeInTheDocument();
    expect(api.dryRun).not.toHaveBeenCalled();
    await pick("Model");
    await waitFor(() => expect(api.dryRun).toHaveBeenCalledWith(expect.objectContaining({ model: "x/model" })));
    expect(await screen.findByRole("button", { name: "Start run" })).toBeEnabled();
  });

  it("asks for a provider first when none is connected", async () => {
    vi.mocked(api.catalog).mockResolvedValue({ ...catalog, providers: [{ ...catalog.providers[0], connected: false }] });
    render(<MemoryRouter><Run /></MemoryRouter>);
    expect(await screen.findByLabelText("API key — Provider X")).toHaveAttribute("type", "password");
    expect(screen.getByText("Connect a provider first.")).toBeInTheDocument();
    expect(api.providerModels).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Start run" })).toBeDisabled();
  });

  it("initializes from rerun query params and gates launch on the server Plan", async () => {
    render(<MemoryRouter initialEntries={["/?model=x%2Fmodel&suite=starter&k=2&engine=deterministic&grader=&scaffold=baseline&seed=4"]}><Run /></MemoryRouter>);
    expect(await screen.findByRole("combobox", { name: "times each" })).toHaveValue("2");
    await waitFor(() => expect(api.dryRun).toHaveBeenCalledWith(expect.objectContaining({ model: "x/model", k: 2, seed: 4 })));
    expect(await screen.findByRole("button", { name: "Start run" })).toBeEnabled();
  });

  it("opens Advanced for a rerun whose grading settings differ from the defaults, with discovered graders", async () => {
    render(<MemoryRouter initialEntries={["/?model=x%2Fmodel&engine=llm&grader=grader%2Fmodel"]}><Run /></MemoryRouter>);
    const grader = await screen.findByLabelText("grader model");
    await waitFor(() => expect(grader).toHaveValue("grader/model"));
  });

  it("keeps Advanced closed when the initial grading settings match the defaults", async () => {
    render(<MemoryRouter><Run /></MemoryRouter>);
    await screen.findByRole("button", { name: /Advanced/ });
    expect(screen.queryByLabelText("scaffold")).not.toBeInTheDocument();
  });

  it("renders blockers from the dry-run response", async () => {
    vi.mocked(api.dryRun).mockResolvedValue({ ...ready(), ready: false, blockers: [{ code: "empty_suite", message: "That suite has no questions.", fix: "pick another" }] });
    render(<MemoryRouter initialEntries={["/?model=x%2Fmodel"]}><Run /></MemoryRouter>);
    expect(await screen.findByText("That suite has no questions.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start run" })).toBeDisabled();
  });

  it("launches with the planned spec and opens the run's report page", async () => {
    render(
      <MemoryRouter initialEntries={["/?model=x%2Fmodel"]}>
        <Routes>
          <Route path="/" element={<Run />} />
          <Route path="/reports/:id" element={<p>report page</p>} />
        </Routes>
      </MemoryRouter>,
    );
    const button = await screen.findByRole("button", { name: "Start run" });
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);
    expect(api.startRun).toHaveBeenCalledWith(expect.objectContaining({ model: "x/model", suite: "starter" }));
    expect(await screen.findByText("report page")).toBeInTheDocument();
  });

  it("lists recent reports under the form", async () => {
    render(<MemoryRouter><Run /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Recent reports" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "claude-sonnet-4" })).toHaveAttribute("href", `/reports/${runFixture().id}`);
  });

  it("explains each suite: description, questions per kind and sources", async () => {
    vi.mocked(api.catalog).mockResolvedValue({ ...catalog, suites: [
      { ...catalog.suites[0], description: "A toy company.", kinds: { none: 1, void: 1 }, sources: ["crm", "docs"] },
      { name: "meridian", label: "Meridian — 22 questions", org: "meridian", kind: "builtin", questions: 22, claims: 47, editable: false, kinds: { unresolvable: 5 }, sources: ["crm"] },
    ] });
    render(<MemoryRouter initialEntries={["/?model=x%2Fmodel"]}><Run /></MemoryRouter>);
    const starter = await screen.findByRole("radio", { name: /^Starter/ });
    expect(starter).toHaveAttribute("aria-checked", "true");
    expect(starter).toHaveTextContent("A toy company.");
    expect(starter).toHaveTextContent("1 sources agree (answer)");
    expect(starter).toHaveTextContent("1 fact missing (refuse)");
    expect(starter).toHaveTextContent("Facts spread over: CRM, documents · 4 facts");
    await userEvent.click(screen.getByRole("radio", { name: /^Meridian/ }));
    await waitFor(() => expect(api.dryRun).toHaveBeenLastCalledWith(expect.objectContaining({ suite: "meridian" })));
    expect(screen.getByText(/22 questions × 3 attempts = 66 answers/)).toBeInTheDocument();
  });
});

const organisation = {
  name: "professional-services", label: "Professional services", sector: "professional services", state: "ready" as const,
  questions: 299, families: { lookup_no_link: 68, permission_denied: 23, function_result: 13 }, levels: { "0": 85, "1": 190, "2": 24 },
  ontology_sha256: "o", organisation_sha256: "g", today: "2026-01-01",
};

describe("Run on an organisation", () => {
  it("preselects the organisation, ticks No help and the ontology, and launches one run per condition", async () => {
    vi.mocked(api.catalog).mockResolvedValue({ ...catalog, organisations: [organisation] });
    vi.mocked(api.startLaunch).mockResolvedValue(runFixture({ id: "r-none", status: "queued", report: null, verdict: null }));
    render(<MemoryRouter><Routes><Route path="/" element={<Run />} /><Route path="/reports/:id" element={<p>report page</p>} /></Routes></MemoryRouter>);
    expect(await screen.findByRole("radio", { name: /Professional services/ })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("checkbox", { name: /No help/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Ontology given to the agent/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Refusal procedure/ })).not.toBeChecked();
    await pick("Model");
    await waitFor(() => expect(api.dryRun).toHaveBeenCalledWith(expect.objectContaining({ suite: "professional-services", condition: "ontology" })));
    expect(screen.getByText(/2 runs × 299 questions × 3 attempts = 1794 answers/)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Start 2 runs" }));
    expect(api.startLaunch).toHaveBeenCalledWith(expect.objectContaining({ suite: "professional-services" }), ["none", "ontology"]);
    expect(await screen.findByText("report page")).toBeInTheDocument();
  });

  it("cannot launch with no condition ticked", async () => {
    vi.mocked(api.catalog).mockResolvedValue({ ...catalog, organisations: [organisation] });
    render(<MemoryRouter><Run /></MemoryRouter>);
    await pick("Model");
    await userEvent.click(await screen.findByRole("checkbox", { name: /No help/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Ontology given to the agent/ }));
    expect(screen.getByRole("button", { name: /Start/ })).toBeDisabled();
  });

  it("prepares an organisation that has never been used, once", async () => {
    vi.mocked(api.catalog).mockResolvedValue({ ...catalog, organisations: [{ ...organisation, state: "missing", questions: 0, families: {}, levels: {} }] });
    vi.mocked(api.prepareOrganisation).mockResolvedValue(organisation);
    render(<MemoryRouter><Run /></MemoryRouter>);
    await waitFor(() => expect(api.prepareOrganisation).toHaveBeenCalledWith("professional-services"));
    expect(await screen.findByText("299 questions")).toBeInTheDocument();
    expect(api.prepareOrganisation).toHaveBeenCalledTimes(1);
  });
});
