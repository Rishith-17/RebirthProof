import { expect, test } from "@playwright/test";
import { openApp, shot } from "./helpers";

// Primary demo story through the guide drawer. Every step hits the real API and real isolated workers.
test("primary wholesale demo: load, rules, target, live defect, repair step, passport", async ({ page }) => {
  await openApp(page, null, "#/command", "dark", true);
  await expect(page.getByTestId("intro")).toHaveCount(0); // ordinary startup never shows the intro
  await page.getByTestId("demo-toggle").click();
  // demo mode: Resurrection theme automatically, intro once per session, skippable
  await expect(page.locator("html")).toHaveAttribute("data-theme", "resurrection");
  const intro = page.getByTestId("intro");
  await expect(intro).toContainText("Resurrect the code. Preserve the intelligence. Prove the correctness.");
  await expect(intro.locator(".rp-intro-tag")).toHaveCSS("opacity", "1"); // fade-in finished (well before the 4.2 s auto-close)
  await shot(page, "01-intro");
  await page.getByTestId("intro-skip").click();
  await expect(intro).toHaveCount(0);
  const guide = page.getByTestId("demo-guide");
  await expect(guide).toBeVisible();

  // 1. load wholesale billing -> Studio with the legacy source
  await guide.getByTestId("demo-load").click();
  await expect(page.getByRole("heading", { name: "Resurrection Studio" })).toBeVisible();
  await expect(page.getByTestId("cobol-source")).toContainText("PROGRAM-ID. WHLBILL.");
  await expect(page.getByTestId("project-switcher")).toContainText("Wholesale billing demo");
  await expect(page.getByTestId("stage-source")).toHaveAttribute("data-state", "done");
  await expect(page.getByTestId("stage-rules")).toContainText(/\d+ business rules/);

  // 2. rules extracted from the COBOL (deterministic parser), including the quantity threshold rule
  await expect(guide.getByTestId("demo-step-2")).toContainText(/\d+ rules extracted/);
  await expect(guide.getByTestId("demo-step-2")).toContainText("IN-QTY");

  // 3 + 4. Python: live execution of the faulty migration exposes the quantity-100 defect
  await guide.getByTestId("demo-target-python").click();
  await expect(guide.getByTestId("demo-step-3")).toContainText("faulty_migration_whlbill.py");
  await guide.getByTestId("demo-run").click();
  const live = guide.getByTestId("demo-live-result");
  await expect(live).toContainText("MISMATCH");
  await expect(live).toContainText(/COBOL\s+TOTAL=\s*9000\.00/);
  await expect(live).toContainText(/candidate TOTAL=\s*10000\.00/);
  await shot(page, "01-demo-guide-live-defect");

  // the intro is shown once per session only
  await page.getByTestId("demo-toggle").click();
  await page.getByTestId("demo-toggle").click();
  await expect(page.getByTestId("intro")).toHaveCount(0);
  // same defect through the Java fixture
  await guide.getByTestId("demo-target-java").click();
  await expect(guide.getByTestId("demo-step-3")).toContainText("FaultyMigrationWhlbill.java");
  await guide.getByTestId("demo-run").click();
  await expect(guide.getByTestId("demo-live-result")).toContainText("MISMATCH");
  await expect(guide.getByTestId("demo-live-result")).toContainText(/COBOL\s+TOTAL=\s*9000\.00/);
  // the live run is persisted as evidence and is shown as recorded with a timestamp
  await expect(guide.getByTestId("demo-step-4")).toContainText(/Recorded|No differential/);

  // 5. repair step offers a real proposal or shows recorded repairs; 6. passport opens
  await expect(guide.getByTestId("demo-step-5")).toContainText(/Propose repair|Repair #\d+/);
  await guide.getByTestId("demo-step-6").getByRole("button", { name: "Open Proof Passport" }).click();
  await expect(page.getByRole("heading", { name: "Proof Passport" })).toBeVisible();
  await expect(page.getByText("It is not a safety certificate.").first()).toBeVisible();

  // 7. secondary stories are reachable
  await expect(guide.getByTestId("demo-payroll")).toBeEnabled();
  await guide.getByRole("button", { name: "Adaptive tests" }).click();
  await expect(page.getByRole("heading", { name: "Adaptive Tests" })).toBeVisible();
});
