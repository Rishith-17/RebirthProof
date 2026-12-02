import { expect, test } from "@playwright/test";
import { demoProject, openApp, shot } from "./helpers";

test("payroll policy investigation: legacy defect inherited by a faithful migration is not called a migration bug", async ({ page }) => {
  await openApp(page, null, "#/command");
  await page.getByTestId("demo-toggle").click();
  await page.getByTestId("demo-payroll").click(); // loads the bundled payroll project, opens the Lab policy section
  await expect(page.getByTestId("project-switcher")).toContainText("Payroll policy demo");
  await expect(page.getByRole("heading", { name: "Verification Lab" })).toBeVisible();
  await page.getByTestId("demo-guide").getByRole("button", { name: "Close demo guide" }).click();

  await page.getByTestId("lab-candidate").selectOption("generated:python");
  const evalBtn = page.getByRole("button", { name: "Evaluate against policy" });
  await expect(evalBtn).toBeEnabled();
  await evalBtn.click();
  const section = page.locator("div", { has: page.locator("#vl-policy") }).last();
  await expect(section).toContainText("inherited-legacy-defect");
  await expect(section).toContainText(/original violations: /);
  await section.scrollIntoViewIfNeeded();
  await shot(page, "05-payroll-inherited-defect");
});

test("payroll: policy versions are visible in the Policy Manager", async ({ page, request }) => {
  const p = await demoProject(request, "payroll");
  await openApp(page, p, "#/policies");
  await expect(page.getByRole("heading", { name: "Policy Manager" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Register demo payroll policy/ })).toBeVisible();
});
