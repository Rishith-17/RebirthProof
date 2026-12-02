/* Navigation registry: every existing capability appears exactly once (anchors point into a page, not a copy). */
export type RouteId =
  | "projects" | "command"
  | "autopsy" | "dna" | "ask" | "depmap" | "docs" | "planner" | "security"
  | "studio" | "targets" | "api" | "app" | "datamig"
  | "lab" | "twin" | "adaptive" | "jobs"
  | "timemachine" | "impact" | "policies" | "inventory" | "history"
  | "passport" | "guardian" | "runs";

export type Route = { id: RouteId; label: string; group: string; anchor?: string; parent?: RouteId; keywords?: string; needsProject?: boolean };

export const GROUPS = ["Overview", "Understand", "Modernize", "Verify", "Business", "Release"] as const;

export const ROUTES: Route[] = [
  { id: "command", label: "Command Center", group: "Overview", keywords: "dashboard metrics readiness risks activity" },
  { id: "projects", label: "Projects", group: "Overview", keywords: "upload zip demo switch", needsProject: false },
  { id: "autopsy", label: "Legacy Autopsy", group: "Understand", keywords: "inventory metrics complexity supported syntax" },
  { id: "dna", label: "Business DNA", group: "Understand", keywords: "rules evidence review criticality" },
  { id: "ask", label: "Ask Your Legacy", group: "Understand", keywords: "question search rag citation" },
  { id: "depmap", label: "Dependency Map", group: "Understand", keywords: "graph impact upstream downstream" },
  { id: "docs", label: "Documentation", group: "Understand", keywords: "knowledge onboarding contract architecture" },
  { id: "planner", label: "Modernization Planner", group: "Understand", keywords: "plan replace repair review retire" },
  { id: "security", label: "Security Autopsy", group: "Understand", keywords: "secrets credentials scan findings" },
  { id: "studio", label: "Resurrection Studio", group: "Modernize", keywords: "convert execute terminal side by side benchmark" },
  { id: "targets", label: "Code & Mappings", group: "Modernize", keywords: "target python java recommend download mapping" },
  { id: "api", label: "API Playground", group: "Modernize", keywords: "openapi contract invoke" },
  { id: "app", label: "Generated App", group: "Modernize", keywords: "form ui preview legacy modern" },
  { id: "datamig", label: "Database Migration", group: "Modernize", keywords: "csv sqlite reconcile dataset" },
  { id: "lab", label: "Verification Lab", group: "Verify", keywords: "investigation evidence" },
  { id: "twin", label: "Digital Twin", group: "Verify", keywords: "differential side by side run both benchmark" },
  { id: "lab", label: "Mathematical Verification", group: "Verify", anchor: "vl-formal", keywords: "z3 smt formal sat unsat" },
  { id: "lab", label: "Bug Hunting", group: "Verify", anchor: "vl-hunt", keywords: "hypothesis counterexample minimise" },
  { id: "lab", label: "Ghost Rules", group: "Verify", anchor: "vl-coverage", keywords: "coverage missing rules" },
  { id: "lab", label: "Repair Review", group: "Verify", anchor: "vl-repair", keywords: "self healing patch approve" },
  { id: "lab", label: "Mutation Testing", group: "Verify", anchor: "vl-mutation", keywords: "mutants score" },
  { id: "adaptive", label: "Adaptive Tests", group: "Verify", keywords: "surviving mutants investigation" },
  { id: "jobs", label: "Jobs & Modes", group: "Verify", keywords: "quick investigation full verification cancel ai" },
  { id: "timemachine", label: "Time Machine", group: "Business", keywords: "replay history transactions" },
  { id: "impact", label: "Financial Impact", group: "Business", keywords: "exposure overcharge projection" },
  { id: "policies", label: "Policy Manager", group: "Business", keywords: "policy versions approval" },
  { id: "lab", label: "Legacy Policy Defects", group: "Business", anchor: "vl-policy", keywords: "inherited defect payroll" },
  { id: "inventory", label: "Inventory Demo", group: "Business", keywords: "stock reorder state adapter" },
  { id: "history", label: "Migration History", group: "Business", keywords: "versions audit compare" },
  { id: "passport", label: "Proof Passport", group: "Release", keywords: "evidence export hashes reproducible" },
  { id: "guardian", label: "Deployment Guardian", group: "Release", keywords: "gates waiver approval release" },
  { id: "history", label: "Releases & Rollback", group: "Release", anchor: "releases", keywords: "rollback release" },
  { id: "runs", label: "Evidence Log", group: "Release", keywords: "runs freshness stale" },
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
