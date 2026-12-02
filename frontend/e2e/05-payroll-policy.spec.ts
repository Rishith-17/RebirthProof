import { expect, test } from "@playwright/test";
import { demoProject, openApp, shot } from "./helpers";

test("payroll policy investigation: legacy defect inherited by a faithful migration is not called a migration bug", async ({ page, request }) => {
  test.setTimeout(10 * 60_000);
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

  // propose a correction: the result is announced in the in-app dialog (no browser alert)
  let browserDialogs = 0;
  page.on("dialog", (d) => { browserDialogs++; d.dismiss(); });
  await section.getByRole("button", { name: "propose correction" }).first().click();
  const info = page.getByRole("dialog", { name: "Correction proposed" });
  await expect(info).toContainText("unresolved");
  await info.getByRole("button", { name: "OK" }).click();
  await expect(info).toHaveCount(0);

  // evaluate the correction: it needs a business owner; approval uses the in-app form (no browser prompt)
  const p = await demoProject(request, "payroll");
  const repairs = await (await request.get(`/api/projects/${p.id}/repairs`)).json();
  await page.getByTestId("lab-candidate").selectOption(`repair:${repairs[0].id}`);
  await evalBtn.click();
  await expect(section).toContainText("needs business-owner approval");
  await section.getByRole("button", { name: "business-owner approval" }).first().click();
  const form = page.getByRole("dialog", { name: /Business-owner approval for/ });
  const submit = form.getByRole("button", { name: "Record approval" });
  await expect(submit).toBeDisabled(); // both fields are required
  await form.getByLabel("Business owner name").fill("Demo Payroll Owner");
  await form.getByLabel("Justification").fill("Policy HR-PAY-2026-03 requires 1.5x overtime.");
  await submit.click();
  await expect(form).toHaveCount(0);
  await expect(section).toContainText("approved-intentional-change");
  expect(browserDialogs).toBe(0);
});

test("payroll: policy versions are visible in the Policy Manager", async ({ page, request }) => {
  const p = await demoProject(request, "payroll");
  await openApp(page, p, "#/policies");
  await expect(page.getByRole("heading", { name: "Policy Manager" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Register demo payroll policy/ })).toBeVisible();
});
