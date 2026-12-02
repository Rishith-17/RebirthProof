import { expect, test } from "@playwright/test";
import { demoProject, openApp } from "./helpers";

// The e2e server runs without a model: the workspace must say so and must not pretend to investigate.
// Live behaviour is measured with scripts/rebirthbench.py against Bedrock (docs/live/), never mocked here.
test("Lazarus Intelligence workspace is honest when no live model is configured", async ({ page, request }) => {
  const p = await demoProject(request, "wholesale");
  await openApp(page, p, "#/intelligence");
  await expect(page.getByRole("heading", { name: "Lazarus Intelligence" })).toBeVisible();
  await expect(page.getByText("Lazarus Intelligence is off.")).toBeVisible();
  await expect(page.getByTestId("lz-start")).toBeDisabled();
  await expect(page.getByTestId("lz-objective")).toHaveValue(/discover hidden business risks/);
  const r = await request.post(`/api/projects/${p.id}/lazarus`, { data: { objective: "investigate" } });
  expect(r.status()).toBe(400);
  expect((await r.json()).detail).toContain("disabled");
  await expect(page.locator('aside[aria-label="Overview navigation"]').getByRole("button", { name: "Lazarus Intelligence" })).toBeVisible();
});
