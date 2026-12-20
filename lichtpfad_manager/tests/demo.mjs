import { chromium } from "playwright";
import assert from "node:assert/strict";

const base = "http://127.0.0.1:18099/";
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({ locale: "en", baseURL: base });
  page.setDefaultTimeout(7000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("response", (response) => {
    if (response.status() >= 400) errors.push(response.url());
  });
  let projects;
  for (let attempt = 0; attempt < 30; attempt++) {
    projects = await page.request
      .get("api/projects", { timeout: 1500 })
      .catch(() => undefined);
    if (projects?.ok()) break;
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  assert.ok(projects?.ok(), "Offline demo did not start");
  assert.deepEqual(await projects.json(), [
    { project: "Offline-Demo", network: "Garage" },
  ]);
  await page.goto(base);
  const tabs = page.locator("nav button");
  await page.getByText("Timeouts", { exact: false }).first().waitFor();
  assert.equal(await tabs.count(), 11);
  for (let i = 0; i < 11; i++) {
    await tabs.nth(i).click();
    await page.locator("nav button:enabled").first().waitFor();
    assert.equal(
      await page.locator("h1").innerText(),
      await tabs.nth(i).innerText(),
    );
    assert.equal(await page.getByRole("status").count(), 0);
    if (i === 2)
      await page.getByText("Demo rechts", { exact: false }).first().waitFor();
  }
  assert.deepEqual(errors, []);
  const name = "Offline-Test";
  await tabs.nth(4).click();
  await page.locator("nav button:enabled").first().waitFor();
  const config = await (await page.request.get("api/0/configuration")).json();
  if (!config.profiles.length) {
    await page.getByRole("button", { name: "Add", exact: true }).click();
    await page.getByLabel("Name", { exact: true }).fill(name);
    await page.getByRole("button", { name: "Save locally only" }).click();
    await page.getByText("Saved", { exact: true }).waitFor();
    await page.reload();
    await tabs.nth(4).click();
    await page.locator("nav button:enabled").first().waitFor();
    assert.equal(
      await page.getByLabel("Name", { exact: true }).inputValue(),
      name,
    );
  }
  assert.deepEqual(errors, []);
  for (const action of [
    "api/portable/login",
    "api/portable/gateway/0/stage",
    "api/0/commission",
    "api/0/firmware",
  ]) {
    assert.equal(
      (
        await page.request.post(action, { headers: { "X-Steinel": "1" } })
      ).status(),
      403,
    );
  }
  assert.equal((await page.request.post("api/0/configuration")).status(), 403);
  console.log(
    "Docker demo passed for all 11 tabs, local configuration and blocked writes",
  );
} finally {
  await browser.close();
}
