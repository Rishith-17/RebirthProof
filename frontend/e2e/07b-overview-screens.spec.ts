import { expect, test } from "@playwright/test";
import { demoProject, fileId, openApp, setField, shot } from "./helpers";

// Runs after the evidence-producing specs: screenshots show real recorded data, no mocks.
test("Resurrection theme: command center, studio, lab, dependency map, guardian", async ({ page, request }) => {
  const p = await demoProject(request, "wholesale");
  await openApp(page, p, "#/command");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "resurrection");
  await expect(page.getByRole("heading", { name: "Command Center" })).toBeVisible();
  await expect(page.getByText("Recorded runs")).toBeVisible();
  await page.waitForLoadState("networkidle");
  await shot(page, "07b-command-center-engineering");
  await page.getByRole("tab", { name: "Business" }).click();
  await page.waitForLoadState("networkidle");
  await shot(page, "07b-command-center-business");

  await page.keyboard.press("Control+k");
  await page.keyboard.type("ghost");
  await shot(page, "07b-command-palette");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#\/lab\/vl-coverage/);

  // Studio: chamber shows the recorded (cached) evidence for the faulty candidate, labelled as recorded
  await page.goto("/#/studio");
  await page.getByTestId("studio-candidate").selectOption(`file:${fileId(p, "faulty_migration_whlbill.py")}`);
  await expect(page.getByTestId("stage-verdict")).toHaveAttribute("data-state", "cached");
  await expect(page.getByTestId("chamber-recorded")).toContainText("Recorded evidence (not re-run)");
  await page.getByTestId("resurrect").click();
  await expect(page.getByTestId("modern-code")).toBeVisible();
  await setField(page, "IN-QTY", "100");
  await setField(page, "IN-UNIT-PRICE", "100.00");
  await page.getByTestId("run-both").click();
  await expect(page.getByTestId("chamber")).toHaveAttribute("data-verdict", "bad");
  await page.getByTestId("cobol-source").locator("[data-line]", { hasText: "COMPUTE" }).first().click();
  await page.evaluate(() => document.querySelector("main")!.scrollTo(0, 0));
  await shot(page, "07b-resurrection-studio");

  // Verification Lab: ghost rules (real coverage states) for the faulty candidate
  await page.goto("/#/lab/vl-coverage");
  await page.getByTestId("lab-candidate").selectOption(`file:${fileId(p, "faulty_migration_whlbill.py")}`);
  await page.getByRole("button", { name: "Analyse rule coverage" }).click();
  await expect(page.locator("td > [data-ev]").first()).toBeVisible();
  await page.locator("#vl-coverage").scrollIntoViewIfNeeded();
  await shot(page, "07b-verification-lab");

  // Dependency Map (lazy chunk): click a node, impact set lights up
  await page.goto("/#/depmap");
  const graph = page.getByTestId("dep-graph");
  await expect(graph.locator(".react-flow__node").first()).toBeVisible();
  await graph.locator(".rp-node-paragraph").nth(1).click();
  await expect(page.getByText("Change impact (downstream)")).toBeVisible();
  await expect(graph.locator(".rp-node-sel")).toHaveCount(1);
  await shot(page, "07b-dependency-map");

  // Deployment Guardian: containment gate with real gate states
  await page.goto("/#/guardian");
  await page.getByRole("button", { name: "Evaluate release gates" }).click();
  const gate = page.getByTestId("containment");
  await expect(gate).toHaveAttribute("data-ready", /yes|no/);
  await expect(gate.locator("[data-ev]").first()).toBeVisible();
  await shot(page, "07b-deployment-guardian");

  // Migration History time machine: real versions, ancestry only where recorded, inspector and comparison
  await page.goto("/#/history");
  const graphH = page.getByTestId("branch-graph");
  await expect(graphH.locator(".rp-vnode").first()).toBeVisible();
  const child = graphH.locator(".rp-ancestry");
  await graphH.locator(".rp-vnode .rp-vdot").last().click();
  await expect(page.getByTestId("version-inspector")).toContainText("sha256");
  if (await child.count()) { await page.getByTestId("compare-parent").click(); await expect(page.getByTestId("version-compare")).toBeVisible(); }
  await shot(page, "07b-migration-history");
  await page.getByTestId("history-evidence").click();
  await expect(page.getByText(/events checked/)).toBeVisible();

  // wide layouts
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto("/#/studio");
  await page.getByTestId("resurrect").click();
  await expect(page.getByTestId("modern-code")).toBeVisible();
  await expect(page.getByTestId("chamber").locator("[data-cube]")).toHaveAttribute("data-cube", "assembled"); // generation succeeded, not yet executed
  await shot(page, "07b-resurrection-studio-1920");
  await page.goto("/#/lab/vl-hunt");
  await page.getByTestId("lab-candidate").selectOption(`file:${fileId(p, "faulty_migration_whlbill.py")}`);
  await expect(page.getByTestId("case-file")).toHaveAttribute("data-anomaly-case", "yes"); // recorded hunt from the repair spec
  await expect(page.getByTestId("case-diff")).toContainText("TOTAL");
  await page.evaluate(() => document.querySelector("main")!.scrollTo(0, 0));
  await shot(page, "07b-verification-lab-1920");
});

test("themes persist; dark and light still work; reduced motion and narrow layouts", async ({ page, request }) => {
  const p = await demoProject(request, "wholesale");
  await openApp(page, p, "#/studio", "light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.getByTestId("resurrect").click();
  await expect(page.getByTestId("modern-code")).toBeVisible();
  await shot(page, "07b-studio-light");

  // switch through Settings; the choice persists across reloads
  for (const t of ["dark", "resurrection"]) {
    await page.getByRole("button", { name: "Settings" }).click();
    await page.getByTestId(`theme-${t}`).click();
    await page.keyboard.press("Escape");
    await expect(page.locator("html")).toHaveAttribute("data-theme", t);
    expect(await page.evaluate(() => localStorage.getItem("rp.theme"))).toBe(t);
  }
  await page.addInitScript(() => localStorage.removeItem("rp.theme")); // fall back to the default on reload
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "resurrection");

  // narrow viewport: chamber stacks between the panes, nothing overflows horizontally
  await page.setViewportSize({ width: 900, height: 900 });
  await expect(page.getByTestId("chamber")).toBeVisible();
  expect(await page.evaluate(() => { const m = document.querySelector("main")!; return m.scrollWidth - m.clientWidth; })).toBeLessThanOrEqual(1);
  await shot(page, "07b-studio-narrow");

  // reduced motion: the intro rings (the only continuous decoration) stop animating
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.keyboard.press("Control+k");
  await page.keyboard.type("play intro");
  await page.keyboard.press("Enter");
  const ring = page.getByTestId("intro").locator(".rp-ring-1");
  await expect(ring).toBeVisible();
  expect(await ring.evaluate((e) => getComputedStyle(e).animationName)).toBe("rp-spin");
  await page.getByTestId("intro-skip").click();
  await expect(page.getByTestId("intro")).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.keyboard.press("Control+k");
  await page.keyboard.type("play intro");
  await page.keyboard.press("Enter");
  expect(await page.getByTestId("intro").locator(".rp-ring-1").evaluate((e) => getComputedStyle(e).animationName)).toBe("none");
  await page.getByTestId("intro-skip").click();
});
