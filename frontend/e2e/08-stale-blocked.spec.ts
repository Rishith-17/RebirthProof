import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { demoProject, fileId, openApp, shot } from "./helpers";

// Simulates a translator/worker upgrade after evidence was recorded by changing the stored configuration hash of
// this project's runs (the same field the backend compares against the current toolchain).
const TAMPER = `import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
n = c.execute("UPDATE runs SET config_hash = 'e2e-simulated-upgrade' WHERE project_id = ?", (sys.argv[2],)).rowcount
c.commit()
print(n)`;

test("stale evidence blocks release: evidence recorded under an older toolchain is stale and the release stays blocked", async ({ page, request }) => {
  const p = await demoProject(request, "wholesale");
  const fid = fileId(p, "WHLBILL.cbl");
  await request.post(`/api/projects/${p.id}/convert`, { data: { file_id: fid, target: "python" } });
  const diff = await (await request.post(`/api/projects/${p.id}/twin/differential`, { data: { file_id: fid, candidate: "generated:python", random_cases: 20 }, timeout: 300_000 })).json();
  expect(diff.summary.verdict).toBe("EQUIVALENT-ON-TESTED-INPUTS");

  await openApp(page, p, "#/guardian");
  await page.getByRole("button", { name: "Evaluate release gates" }).click();
  const diffRow = page.locator("tbody tr", { has: page.locator("td.font-mono", { hasText: /^differential/ }) }).first();
  await expect(diffRow).toBeVisible();
  await expect(diffRow).not.toContainText("stale");

  const n = execFileSync("python", ["-c", TAMPER, path.join(process.env.RP_E2E_DATA_DIR!, "rebirthproof.db"), p.id], { encoding: "utf8" });
  expect(Number(n)).toBeGreaterThan(0);

  await page.reload();
  await page.getByRole("button", { name: "Evaluate release gates" }).click();
  await expect(diffRow).toContainText("stale");
  await expect(page.getByText(/BLOCKED by: .*differential/)).toBeVisible();
  await page.getByPlaceholder("your name").first().fill("Demo Owner");
  await expect(page.getByRole("button", { name: "Controlled demo release" })).toBeDisabled();
  await shot(page, "08-stale-evidence-blocked");

  await page.goto("/#/runs");
  await expect(page.getByText("translator, generator, worker image or limits changed").first()).toBeVisible();
});
