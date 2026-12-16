import { expect, test } from "@playwright/test";

test.describe("ARCHON AI Web — Auth & Protected Routes", () => {
  test("landing page renders navigation to sign-in and sign-up", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /empty plot/i })).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/sign-in");
    await expect(page.getByRole("link", { name: "Get started" })).toHaveAttribute("href", "/sign-up");
  });

  test("unauthenticated navigation to protected routes redirects to /sign-in", async ({ page }) => {
    for (const protectedPath of ["/dashboard", "/settings/organization", "/settings/team", "/onboarding"]) {
      await page.goto(protectedPath);
      await expect(page).toHaveURL(/\/sign-in/);
    }
  });

  test("sign-in page renders cleanly", async ({ page }) => {
    await page.goto("/sign-in");
    await expect(page.getByText(/ARCHON AI/i)).toBeVisible();
  });
});
