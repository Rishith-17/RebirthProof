import { APIRequestContext, expect, Page } from "@playwright/test";
import path from "node:path";

export const SHOTS = path.resolve(process.cwd(), "..", "docs", "screenshots");
export const shot = (page: Page, name: string) => page.screenshot({ path: path.join(SHOTS, `${name}.png`) });

const NAMES = {
  wholesale: "Wholesale billing demo (bundled)", payroll: "Payroll policy demo (bundled)",
  inventory: "Inventory control demo (bundled)",
} as const;
const URLS = { wholesale: "/api/demo", payroll: "/api/demo/payroll", inventory: "/api/demo/inventory" } as const;
export type Kind = keyof typeof NAMES;
export type Proj = { id: string; name: string; files: { id: number; path: string; language: string }[] };

/** Same reuse rule as the UI: open the existing bundled demo project, or create it once. */
export async function demoProject(request: APIRequestContext, kind: Kind): Promise<Proj> {
  const list: Proj[] = await (await request.get("/api/projects")).json();
  let id = list.find((p) => p.name === NAMES[kind])?.id;
  if (!id) id = (await (await request.post(URLS[kind])).json()).project_id;
  return (await request.get(`/api/projects/${id}`)).json();
}
export const fileId = (p: Proj, name: string) => p.files.find((f) => f.path.endsWith(name))!.id;

export async function openApp(page: Page, p: Proj | null, hash = "#/command", theme = "resurrection", intro = false) {
  await page.addInitScript(([id, t, i]) => {
    if (id) localStorage.setItem("rp.project", id);
    localStorage.setItem("rp.theme", t);
    localStorage.setItem("rp.demo", "off");
    localStorage.setItem("rp.entered", "1"); // returning user: the Project Lazarus entry screen is covered by 00-entry
    if (i !== "show") sessionStorage.setItem("rp.intro", "seen"); // the intro is covered by the primary demo spec only
  }, [p?.id ?? "", theme, intro ? "show" : "skip"]);
  await page.goto("/" + hash);
  if (p) await expect(page.getByTestId("project-switcher")).toContainText(p.name.slice(0, 20));
}

/** Accept the in-app confirmation dialog (ConfirmHost). */
export async function confirmDialog(page: Page, label: string | RegExp) {
  const d = page.getByRole("dialog");
  await expect(d).toBeVisible();
  await d.getByRole("button", { name: label }).click();
  await expect(d).toBeHidden();
}

export async function setField(page: Page, name: string, value: string) {
  const el = page.getByTestId(`in-${name}`);
  if ((await el.evaluate((e) => e.tagName)) === "SELECT") await el.selectOption(value);
  else await el.fill(value);
}
