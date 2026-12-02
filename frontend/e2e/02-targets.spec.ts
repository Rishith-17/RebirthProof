import { expect, test } from "@playwright/test";
import { demoProject, openApp, shot } from "./helpers";

test("Python and Java target selection: resurrect, trace mapping, execute both sides", async ({ page, request }) => {
  const p = await demoProject(request, "wholesale");
  await openApp(page, p, "#/studio");
  await expect(page.getByTestId("target-python")).toBeVisible();
  // planned targets are listed as unavailable, not as buttons
  await expect(page.getByText(/Planned, not implemented:/)).toBeVisible();

  for (const [t, marker, lang] of [["python", "Decimal", "Python"], ["java", "BigDecimal", "Java"]] as const) {
    await page.getByTestId(`target-${t}`).click();
    await page.getByTestId("resurrect").click();
    await expect(page.getByTestId("modern-code")).toContainText(marker);
    // click-to-trace: a COBOL COMPUTE line maps to a highlighted target span
    await page.getByTestId("cobol-source").locator("[data-line]", { hasText: "COMPUTE" }).first().click();
    await expect(page.getByText(/COBOL L\d+–\d+ \(.+\) → /)).toBeVisible();
    await expect(page.getByTestId("studio-candidate")).toHaveValue(`generated:${t}`);
    await page.getByTestId("run-both").click();
    await expect(page.getByTestId("run-verdict")).toContainText("outputs identical");
    // the chamber mirrors the real responses: conversion spans, live run id, verdict, rings at rest once idle
    const chamber = page.getByTestId("chamber");
    await expect(chamber).toHaveAttribute("data-phase", "idle");
    await expect(chamber).toHaveAttribute("data-verdict", "ok");
    await expect(page.getByTestId("stage-code")).toContainText(/\d+ mapped spans/);
    await expect(page.getByTestId("stage-run")).toContainText(/run #\d+, live/);
    await expect(page.getByTestId("stage-verdict")).toContainText("identical on this input only");
    expect(await chamber.locator(".rp-ring-1").evaluate((e) => getComputedStyle(e).animationName)).toBe("none");
    await shot(page, `02-studio-${t}`);
    expect(lang).toBeTruthy();
  }
});
