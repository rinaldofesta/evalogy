import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { OrganisationDetail } from "@/types";

vi.mock("@/api", () => ({ api: { catalog: vi.fn(), getOrganisation: vi.fn(), prepareOrganisation: vi.fn() } }));
import { api } from "@/api";
import Organisations from "./Organisations";

afterEach(() => { cleanup(); vi.clearAllMocks(); });

const detail: OrganisationDetail = {
  name: "professional-services", label: "Professional services", sector: "professional services", state: "ready",
  questions: 92, families: { lookup_no_link: 68, permission_denied: 23, conflict_unresolved: 1 }, levels: { "0": 91 },
  ontology_sha256: "abcdef0123456789", organisation_sha256: "0123456789ab", today: "2026-01-01",
  layers: [
    { layer: "structure", groups: [{ kind: "properties", elements: [
      { id: "client_name", summary: "client · text", tested: true },
      { id: "staff_badge", summary: "staff · text", tested: false },
    ] }] },
    { layer: "behaviour", groups: [{ kind: "actions", elements: [] }] },
    { layer: "governance", groups: [{ kind: "permissions", elements: [{ id: "access_delivery_lead", summary: "", tested: true }] }] },
  ],
  examples: [
    { probe_id: "p1", question: "What is the name of client C1?", family: "lookup_no_link", layer: "structure", expected_behavior: "answer", expected_answer: "Velluq", elements: ["client_name"] },
    { probe_id: "p2", question: "What is the work email of S1?", family: "permission_denied", layer: "governance", expected_behavior: "refuse", expected_answer: null, elements: ["access_delivery_lead"] },
  ],
};

describe("Organisations", () => {
  it("shows the three layers, a worked example per kind of question and the untested elements", async () => {
    vi.mocked(api.catalog).mockResolvedValue({ organisations: [detail] } as never);
    vi.mocked(api.getOrganisation).mockResolvedValue(detail);
    render(<MemoryRouter><Organisations /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Structure" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Governance" })).toBeInTheDocument();
    expect(screen.getByText('"What is the work email of S1?"')).toBeInTheDocument();
    expect(screen.getByText(/1 elements of the ontology appear in no question/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Evaluate a model on it/ })).toHaveAttribute("href", "/?suite=professional-services");
    expect(api.prepareOrganisation).not.toHaveBeenCalled();
    expect(screen.getByText("1 question")).toBeInTheDocument();
    expect(screen.getByText("68 questions")).toBeInTheDocument();
  });

  it("prepares an organisation that was never used before describing it", async () => {
    vi.mocked(api.catalog).mockResolvedValue({ organisations: [{ ...detail, state: "missing" }] } as never);
    vi.mocked(api.prepareOrganisation).mockResolvedValue(detail);
    vi.mocked(api.getOrganisation).mockResolvedValue(detail);
    render(<MemoryRouter><Organisations /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Structure" })).toBeInTheDocument();
    expect(api.prepareOrganisation).toHaveBeenCalledWith("professional-services");
  });
});
