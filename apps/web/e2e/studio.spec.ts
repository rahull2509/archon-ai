import { expect, test } from "@playwright/test";

test.describe("ARCHON AI 2D CAD Studio — Route Protection", () => {
  test("unauthenticated navigation to /studio redirects fail-closed to /sign-in", async ({ page }) => {
    await page.goto("/studio/00000000-0000-0000-0000-000000000001/00000000-0000-0000-0000-000000000002");
    await expect(page).toHaveURL(/\/sign-in/);
  });
});
