import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { demoProject, fileId, openApp, shot } from "./helpers";

test("Proof Passport export: build for the faulty candidate, download JSON + report, verify hashes offline", async ({ page, request }, info) => {
  const p = await demoProject(request, "wholesale");
  const faulty = `file:${fileId(p, "faulty_migration_whlbill.py")}`;
  await openApp(page, p, "#/passport");
  await page.getByTestId("passport-candidate").selectOption(faulty);
  await page.getByTestId("build-passport").click();
  const view = page.getByTestId("passport-view");
  await expect(view).toBeVisible();
  await expect(view).toContainText("It is not a safety certificate.");
  await expect(view).toContainText("A hash proves the bundle was not altered");
  await expect(page.getByTestId("passport-risks").locator("li").first()).toBeVisible();
  await shot(page, "04-proof-passport");

  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId("download-json").click()]);
  const file = path.join(info.outputDir, "passport.json");
  await dl.saveAs(file);
  const pp = JSON.parse(fs.readFileSync(file, "utf8"));
  expect(pp.subject.candidate).toBe("file:faulty_migration_whlbill.py");
  expect(pp.unresolved_risks.length).toBeGreaterThan(0);
  await expect(view).toContainText(pp.integrity.content_sha256);

  const [md] = await Promise.all([page.waitForEvent("download"), page.getByTestId("download-md").click()]);
  expect(md.suggestedFilename()).toMatch(/^passport-\d+\.md$/);

  // independent offline check of the exported bundle (hashes only; --rerun needs Docker and is slower)
  const out = execFileSync("python", [path.resolve(process.cwd(), "..", "scripts", "verify_passport.py"), file], { encoding: "utf8" });
  expect(out).toContain("RESULT: PASS");
  expect(out).toContain("not a correctness certificate");
});
