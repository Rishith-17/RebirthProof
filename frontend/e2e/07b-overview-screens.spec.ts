import { expect, test } from "@playwright/test";
import { demoProject, openApp, shot } from "./helpers";

// Runs last: captures overview screens over the evidence recorded by the earlier specs (real data, no mocks).
test("command center, verification lab and palette in both themes", async ({ page, request }) => {
  const p = await demoProject(request, "wholesale");
  await openApp(page, p, "#/command");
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

  await page.goto("/#/lab");
  await expect(page.getByRole("heading", { name: "Verification Lab" })).toBeVisible();
  await shot(page, "07b-verification-lab-dark");
});

test("light theme", async ({ page, request }) => {
  const p = await demoProject(request, "wholesale");
  await openApp(page, p, "#/studio", "light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.getByTestId("resurrect").click();
  await expect(page.getByTestId("modern-code")).toBeVisible();
  await shot(page, "07b-studio-light");
});
