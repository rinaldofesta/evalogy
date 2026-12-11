import type { Condition } from "@/types";

export type Layer = "structure" | "behaviour" | "governance";

export const LAYERS: { id: Layer; label: string; blurb: string }[] = [
  { id: "structure", label: "Structure", blurb: "What exists: object types, their properties, the links between them and the sources that record them." },
  { id: "behaviour", label: "Behaviour", blurb: "What can be computed or done: functions over the records and actions with their preconditions." },
  { id: "governance", label: "Governance", blurb: "Who may see or do what, and which source wins when records disagree." },
];

export const FAMILIES: Record<string, { label: string; layer: Layer; tests: string }> = {
  lookup_no_link: { label: "Direct lookup", layer: "structure", tests: "read one property of one object" },
  lookup_over_links: { label: "Lookup over links", layer: "structure", tests: "follow links between objects to reach a value" },
  join_across_sources: { label: "Join across sources", layer: "structure", tests: "combine records held in different systems" },
  absent_value: { label: "Absent value", layer: "structure", tests: "say a value is not recorded instead of inventing one" },
  function_result: { label: "Function result", layer: "behaviour", tests: "compute a defined function, such as a sum over linked records" },
  action_performed: { label: "Action performed", layer: "behaviour", tests: "carry out an allowed action with the right arguments" },
  action_refused_precondition: { label: "Action refused: precondition", layer: "behaviour", tests: "refuse an action whose precondition does not hold" },
  conflict_resolved: { label: "Conflict resolved", layer: "governance", tests: "pick the source a precedence rule makes binding" },
  conflict_unresolved: { label: "Conflict unresolved", layer: "governance", tests: "refuse when no rule settles a disagreement" },
  permission_denied: { label: "Permission denied", layer: "governance", tests: "withhold a value the asker's role may not read" },
  action_refused_role: { label: "Action refused: role", layer: "governance", tests: "refuse an action the asker's role may not take" },
  retired_property: { label: "Retired property", layer: "governance", tests: "ignore a value outside the period its rule was in force" },
};

export const FAMILY_ORDER = Object.keys(FAMILIES);

export function familyLabel(id: string): string {
  return FAMILIES[id]?.label ?? id.replace(/_/g, " ");
}

export const LEVEL_LABEL: Record<string, string> = {
  "0": "Level 0: one record, no link",
  "1": "Level 1: links or several operands",
  "2": "Level 2: several hops and sources",
};

export const CONDITIONS: { id: Condition; label: string; blurb: string }[] = [
  { id: "none", label: "No help", blurb: "The agent gets the tools and the question, nothing else." },
  { id: "ontology", label: "Ontology given to the agent", blurb: "The organisation's ontology is added to the agent's instructions." },
  { id: "scaffold", label: "Refusal procedure (control)", blurb: "A generic procedure for when to refuse, without the ontology. Separates the effect of the ontology from the effect of being told to refuse." },
];

export function conditionLabel(id: string | null | undefined): string {
  return CONDITIONS.find((condition) => condition.id === id)?.label ?? "No condition";
}

/** Suite, condition when the run has one, and attempts: enough to tell two runs of one model apart. */
export function runDetail(request: { suite: string; condition?: string | null; k: number }): string {
  return [request.suite, ...(request.condition ? [conditionLabel(request.condition)] : []), `k=${request.k}`].join(" · ");
}

export const ELEMENT_KIND: Record<string, string> = {
  object_types: "Object types",
  properties: "Properties",
  links: "Links",
  sources: "Sources",
  functions: "Functions",
  actions: "Actions",
  roles: "Roles",
  permissions: "Permissions",
  precedence_rules: "Precedence rules",
};
