import { expect, test } from "@playwright/test";
import { demoProject, fileId, openApp, shot, confirmDialog } from "./helpers";

test("repair approval: propose a repair for the faulty Python, review the patch, approve with confirmation", async ({ page, request }) => {
  test.setTimeout(10 * 60_000); // proposal re-runs failing cases, the 1001-case regression set and Z3 in workers
  const p = await demoProject(request, "wholesale");
  const faulty = `file:${fileId(p, "faulty_migration_whlbill.py")}`;
  await openApp(page, p, "#/lab/vl-repair");
  await page.getByTestId("lab-candidate").selectOption(faulty);
  await page.getByRole("button", { name: "Propose repair" }).click();
  await expect(page.getByText(/^Status /).first()).toBeVisible({ timeout: 8 * 60_000 });

  await expect(page.getByText(/^Status proposed/)).toBeVisible();
  const row = page.locator("tbody tr", { hasText: faulty }).filter({ hasText: "proposed" }).first();
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "review" }).click();
  const diff = page.getByTestId("repair-diff");
  await expect(diff).toContainText("@@"); // before/after diff, revealed line by line
  await expect(diff.locator('[data-diff="add"]').first()).toBeVisible();
  await expect(diff.locator('[data-diff="del"]').first()).toBeVisible();

  const approve = page.getByRole("button", { name: "Approve", exact: true });
  await expect(approve).toBeDisabled(); // typed name required
  await page.getByPlaceholder("Approver name").fill("Demo Reviewer");
  await approve.click();
  await expect(page.getByRole("dialog")).toContainText("local demo identity, not authenticated");
  await confirmDialog(page, "Approve repair");
  await expect(page.getByText(/status: accepted/)).toBeVisible();
  await shot(page, "03-repair-approved");

  // the accepted repair is now an audited event
  const audit = await (await request.get(`/api/projects/${p.id}/history/audit`)).json();
  expect(JSON.stringify(audit)).toContain("repair.approve");
});
