export type FileRow = { id: number; path: string; language: string; sha256: string; size: number };
export type Project = { id: string; name: string; created_at: number; trusted: number; files: FileRow[] };
export type Rule = {
  rule_id: string; file_id: number; kind: string; category: string; paragraph: string | null;
  condition: string | null; condition_english: string | null; precedence: string[]; formula: string | null;
  actions: string[]; else_actions: string[]; fields: string[]; criticality: string;
  evidence: { file: string; start_line: number; end_line: number; snippet: string };
  review_status: string; review_note: string;
};
export type Mapping = { cobol: [number, number]; python: [number, number]; target?: [number, number]; kind: string };
export type Target = { id: string; name: string; status: string; available: boolean; translator_version?: string; numeric_model?: string };
export type ExecResult = { stdout: string; stderr?: string; exit_code: number; timed_out: boolean };
export type Diff = { key: string; original: string | null; candidate: string | null };
export type Field = { name: string; category: string; length: number; scale: number; pic: string; values: string[] };
export type Domain = { kind: string; values: string[]; invalid: string[]; baseline: string };

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers = { "Content-Type": "application/json" };
  }
  const r = await fetch(url, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const err = data.error ? ` (line ${data.error.line}: ${data.error.message})` : "";
    throw new Error(`${data.detail ?? r.statusText}${err}`);
  }
  return data as T;
}

export const api = {
  get: <T,>(u: string) => req<T>("GET", u),
  post: <T,>(u: string, b?: unknown) => req<T>("POST", u, b ?? {}),
  patch: <T,>(u: string, b: unknown) => req<T>("PATCH", u, b),
  upload: <T,>(u: string, f: FormData) => req<T>("POST", u, f),
};
