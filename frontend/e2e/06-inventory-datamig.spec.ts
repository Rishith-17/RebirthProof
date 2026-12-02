import { expect, test } from "@playwright/test";
import { demoProject, fileId, openApp, setField, shot } from "./helpers";

test("inventory: the seeded reorder defect shows at the reorder boundary (stock falls exactly to the level)", async ({ page, request }) => {
  const p = await demoProject(request, "inventory");
  await openApp(page, p, "#/studio");
  await page.getByTestId("studio-candidate").selectOption(`file:${fileId(p, "faulty_migration_invctl.py")}`);
  await expect(page.getByTestId("in-IN-ON-HAND")).toBeVisible();
  for (const [k, v] of Object.entries({ "IN-ITEM-ID": "WID001", "IN-ON-HAND": "50", "IN-REORDER-LEVEL": "20", "IN-REORDER-QTY": "100",
    "IN-UNIT-COST": "2.50", "IN-TXN-TYPE": "S", "IN-TXN-QTY": "30" })) await setField(page, k, v);
  await page.getByTestId("run-both").click();
  const verdict = page.getByTestId("run-verdict");
  await expect(verdict).toContainText("MISMATCH");
  await expect(verdict).toContainText("REORDER Y → N");
  await expect(page.getByTestId("chamber")).toHaveAttribute("data-verdict", "bad");
  await expect(page.getByTestId("stage-verdict")).toContainText(/mismatch: .*REORDER/);
  await shot(page, "06-inventory-reorder-boundary");
});

test("database migration: migrate, reconcile exactly, then detect the corrupted external copy", async ({ page, request }) => {
  const p = await demoProject(request, "inventory");
  await openApp(page, p, "#/datamig");
  await page.getByRole("button", { name: "Load synthetic demo datasets" }).click();
  await page.locator("tr", { hasText: "customer_accounts_legacy.csv" }).click();
  await expect(page.getByText(/Schema: customer_accounts_legacy\.csv/)).toBeVisible();
  await page.getByRole("button", { name: "Execute migration" }).click();
  await expect(page.getByText(/Migration #\d+: succeeded/)).toBeVisible();

  await page.getByRole("button", { name: "Reconcile against migrated target" }).click();
  await expect(page.getByRole("heading", { name: /^RECONCILED/ })).toBeVisible();

  const ext = page.locator("select", { has: page.locator("option", { hasText: "…or an externally migrated dataset" }) });
  await ext.selectOption({ label: "customer_accounts_migrated_corrupted.csv" });
  await page.getByRole("button", { name: "Reconcile external" }).click();
  await expect(page.getByRole("heading", { name: /^DISCREPANCIES-FOUND/ })).toBeVisible();
  await expect(page.getByText("494.53").first()).toBeVisible();
  await expect(page.getByText(/difference/).first()).toBeVisible();
  await shot(page, "06-database-reconciliation");
});
