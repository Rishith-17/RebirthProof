import { expect, test } from "@playwright/test";
import { shot } from "./helpers";

test("Project Lazarus entry: first visit only, Begin Resurrection loads the real wholesale sample", async ({ page }) => {
  await page.goto("/");
  const entry = page.getByTestId("entry");
  await expect(entry).toContainText("Dead code.");
  await expect(entry).toContainText("Living business.");
  await expect(entry).toContainText("Project Lazarus");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "resurrection");
  await shot(page, "00-entry-1440");
  await page.setViewportSize({ width: 1920, height: 1080 });
  await shot(page, "00-entry-1920");
  await page.setViewportSize({ width: 1440, height: 900 });

  await page.getByTestId("entry-begin").click();
  await expect(page.getByRole("heading", { name: "Resurrection Studio" })).toBeVisible();
  await expect(page.getByTestId("project-switcher")).toContainText("Wholesale billing demo");
  await expect(page.getByTestId("cobol-source")).toContainText("PROGRAM-ID. WHLBILL.");
  await expect(page.getByTestId("chamber")).toHaveAttribute("data-phase", "idle");
  await expect(page.getByTestId("chamber").locator("[data-cube]")).toHaveAttribute("data-cube", "fragmented"); // nothing generated yet

  // returning visitor goes straight to the workspace; deep links never show the entry
  await page.goto("/");
  await page.reload();
  await expect(page.getByTestId("entry")).toHaveCount(0);
  await page.evaluate(() => localStorage.removeItem("rp.entered"));
  await page.goto("/#/guardian");
  await page.reload();
  await expect(page.getByTestId("entry")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Deployment Guardian" })).toBeVisible();

  // icon rail with progressive disclosure: advanced items stay hidden until asked for
  await page.getByTestId("rail-verify").click();
  await expect(page.getByRole("button", { name: "Verification Lab" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Ghost Rules" })).toHaveCount(0);
  await page.getByRole("button", { name: /Advanced \(\d+\)/ }).click();
  await page.getByRole("button", { name: "Ghost Rules" }).click();
  await expect(page).toHaveURL(/#\/lab\/vl-coverage/);
  await expect(page.getByTestId("inv-vl-coverage")).toHaveAttribute("aria-current", "true");
});
