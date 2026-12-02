/* Navigation registry: every existing capability appears exactly once (anchors point into a page, not a copy). */
export type RouteId =
  | "projects" | "command" | "intelligence"
  | "autopsy" | "dna" | "ask" | "depmap" | "docs" | "planner" | "security"
  | "studio" | "targets" | "api" | "app" | "datamig"
  | "lab" | "twin" | "adaptive" | "jobs"
  | "timemachine" | "impact" | "policies" | "inventory" | "history"
  | "passport" | "guardian" | "runs";

export type Route = { id: RouteId; label: string; group: string; anchor?: string; parent?: RouteId; keywords?: string; needsProject?: boolean; advanced?: boolean };

export const GROUPS = ["Overview", "Understand", "Modernize", "Verify", "Business", "Release"] as const;
export type Group = (typeof GROUPS)[number];
/** Rail metadata: icon name (ui.tsx Icon) and a one-line purpose shown in the contextual navigation. */
export const GROUP_META: Record<Group, { icon: string; blurb: string }> = {
  Overview: { icon: "overview", blurb: "Recorded state of the open project" },
  Understand: { icon: "understand", blurb: "Examine the legacy system and its rules" },
  Modernize: { icon: "modernize", blurb: "Reconstruct it in Python or Java" },
  Verify: { icon: "verify", blurb: "Investigate behaviour against GnuCOBOL" },
  Business: { icon: "business", blurb: "Replay history and measure consequences" },
  Release: { icon: "release", blurb: "Evidence, gates and controlled releases" },
};

export const ROUTES: Route[] = [
  { id: "intelligence", label: "Lazarus Intelligence", group: "Overview", keywords: "ai agent autonomous investigate objective hypotheses evidence court" },
  { id: "command", label: "Command Center", group: "Overview", keywords: "dashboard metrics readiness risks activity" },
  { id: "projects", label: "Projects", group: "Overview", keywords: "upload zip demo switch", needsProject: false },
  { id: "autopsy", label: "Legacy Autopsy", group: "Understand", keywords: "inventory metrics complexity supported syntax" },
  { id: "dna", label: "Business DNA", group: "Understand", keywords: "rules evidence review criticality" },
  { id: "ask", label: "Ask Your Legacy", group: "Understand", keywords: "question search rag citation" },
  { id: "depmap", label: "Dependency Map", group: "Understand", keywords: "graph impact upstream downstream" },
  { id: "docs", label: "Documentation", advanced: true, group: "Understand", keywords: "knowledge onboarding contract architecture" },
  { id: "planner", label: "Modernization Planner", advanced: true, group: "Understand", keywords: "plan replace repair review retire" },
  { id: "security", label: "Security Autopsy", advanced: true, group: "Understand", keywords: "secrets credentials scan findings" },
  { id: "studio", label: "Resurrection Studio", group: "Modernize", keywords: "convert execute terminal side by side benchmark" },
  { id: "targets", label: "Code & Mappings", group: "Modernize", keywords: "target python java recommend download mapping" },
  { id: "api", label: "API Playground", advanced: true, group: "Modernize", keywords: "openapi contract invoke" },
  { id: "app", label: "Generated App", group: "Modernize", keywords: "form ui preview legacy modern" },
  { id: "datamig", label: "Database Migration", advanced: true, group: "Modernize", keywords: "csv sqlite reconcile dataset" },
  { id: "lab", label: "Verification Lab", group: "Verify", keywords: "investigation evidence" },
  { id: "twin", label: "Digital Twin", group: "Verify", keywords: "differential side by side run both benchmark" },
  { id: "lab", label: "Mathematical Verification", advanced: true, group: "Verify", anchor: "vl-formal", keywords: "z3 smt formal sat unsat" },
  { id: "lab", label: "Bug Hunting", advanced: true, group: "Verify", anchor: "vl-hunt", keywords: "hypothesis counterexample minimise" },
  { id: "lab", label: "Ghost Rules", advanced: true, group: "Verify", anchor: "vl-coverage", keywords: "coverage missing rules" },
  { id: "lab", label: "Repair Review", advanced: true, group: "Verify", anchor: "vl-repair", keywords: "self healing patch approve" },
  { id: "lab", label: "Mutation Testing", advanced: true, group: "Verify", anchor: "vl-mutation", keywords: "mutants score" },
  { id: "adaptive", label: "Adaptive Tests", advanced: true, group: "Verify", keywords: "surviving mutants investigation" },
  { id: "jobs", label: "Jobs & Modes", advanced: true, group: "Verify", keywords: "quick investigation full verification cancel ai" },
  { id: "timemachine", label: "Time Machine", group: "Business", keywords: "replay history transactions" },
  { id: "impact", label: "Financial Impact", group: "Business", keywords: "exposure overcharge projection" },
  { id: "policies", label: "Policy Manager", group: "Business", keywords: "policy versions approval" },
  { id: "lab", label: "Legacy Policy Defects", advanced: true, group: "Business", anchor: "vl-policy", keywords: "inherited defect payroll" },
  { id: "inventory", label: "Inventory Demo", advanced: true, group: "Business", keywords: "stock reorder state adapter" },
  { id: "history", label: "Migration History", group: "Business", keywords: "versions audit compare" },
  { id: "passport", label: "Proof Passport", group: "Release", keywords: "evidence export hashes reproducible" },
  { id: "guardian", label: "Deployment Guardian", group: "Release", keywords: "gates waiver approval release" },
  { id: "history", label: "Releases & Rollback", group: "Release", anchor: "releases", keywords: "rollback release" },
  { id: "runs", label: "Evidence Log", advanced: true, group: "Release", keywords: "runs freshness stale" },
];

export const routeKey = (r: Route) => r.id + (r.anchor ? `#${r.anchor}` : "");

export function parseHash(h: string): { id: RouteId; anchor?: string; q?: string } {
  const [path, query] = h.replace(/^#\/?/, "").split("?");
  const [id, anchor] = path.split("/");
  const valid = ROUTES.some((r) => r.id === id);
  const q = query ? new URLSearchParams(query).get("q") ?? undefined : undefined;
  return { id: (valid ? id : "command") as RouteId, anchor: anchor || undefined, q };
}

export const hashFor = (id: RouteId, anchor?: string, q?: string) =>
  `#/${id}${anchor ? `/${anchor}` : ""}${q ? `?q=${encodeURIComponent(q)}` : ""}`;
