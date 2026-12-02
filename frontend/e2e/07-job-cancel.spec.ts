import { expect, test } from "@playwright/test";
import { demoProject, openApp, shot, confirmDialog } from "./helpers";

test("job cancellation: a running Full Verification is cancelled after confirmation", async ({ page, request }) => {
  const p = await demoProject(request, "wholesale");
  await openApp(page, p, "#/jobs");
  await page.getByRole("button", { name: "Full Verification" }).click();
  await expect(page.getByText(/job #\d+: (queued|running)/)).toBeVisible();
  // notifications pick the active job up (polling only while a job is active)
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("Cancel this job?");
  await confirmDialog(page, "Cancel job");
  await expect(page.getByText(/job #\d+: cancelled/)).toBeVisible();
  await shot(page, "07-job-cancelled");

  const jobs = await (await request.get(`/api/projects/${p.id}/jobs`)).json();
  expect(jobs[0].status).toBe("cancelled");
});
