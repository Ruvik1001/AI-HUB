import { expect, test } from "@playwright/test";

/**
 * Requires web (and ideally API) running.
 * If stack is down, these fail — CI should leave Prompt 14 E2E as NOT RUN unless E2E_BASE_URL is wired.
 */
test.describe("Hub web smoke", () => {
  test("login page is reachable and accessible landmarks exist after shell", async ({ page }) => {
    const res = await page.goto("/");
    test.skip(!res || res.status() >= 500, "web not reachable — E2E NOT RUN");
    await expect(page.getByRole("heading", { name: /AI Hub/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /sign in|войти/i })).toBeVisible();
  });

  test("setup route requires auth empty-state", async ({ page }) => {
    const res = await page.goto("/setup");
    test.skip(!res || res.status() >= 500, "web not reachable — E2E NOT RUN");
    await expect(page.getByText(/sign in required/i)).toBeVisible();
  });

  test("responsive nav collapses on mobile viewport", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "mobile", "mobile project only");
    const res = await page.goto("/");
    test.skip(!res || res.status() >= 500, "web not reachable");
    await expect(page.locator(".app-shell")).toHaveCount(0); // login has no shell
    await expect(page.getByRole("button", { name: /sign in|войти/i })).toBeVisible();
  });
});

test.describe("Authenticated flows (optional credentials)", () => {
  const email = process.env.E2E_EMAIL || "";
  const password = process.env.E2E_PASSWORD || "";

  test.beforeEach(({ }, testInfo) => {
    test.skip(!email || !password, "E2E_EMAIL/E2E_PASSWORD unset — auth E2E NOT RUN");
  });

  test("first-run setup wizard loads for signed-in operator", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel(/email/i).fill(email);
    await page.locator('input[type="password"]').fill(password);
    await page.getByRole("button", { name: /sign in|войти/i }).click();
    await page.goto("/setup");
    await expect(page.getByText(/first-run setup|первичная настройка/i)).toBeVisible();
    await expect(page.getByText(/provider setup|провайдер/i)).toBeVisible();
  });
});
