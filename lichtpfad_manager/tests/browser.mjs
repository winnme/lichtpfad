import { chromium } from "playwright";
import assert from "node:assert/strict";
import { resolve } from "node:path";

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({
    locale: "en",
    viewport: { width: 390, height: 844 },
  });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const base = "http://localhost/api/hassio_ingress/test/";
  let configuration = { profiles: [], neighbors: [] };
  const device = {
    name: "Lamp",
    address: 12,
    uuid: "123",
    verified: true,
    selected: true,
    available: true,
    sensors: [{ address: 13, property: 78 }],
  };
  await page.route("**/*", (route) => {
    const request = route.request();
    assert.ok(request.url().startsWith(base));
    const path = request.url().slice(base.length);
    if (!path || path.startsWith("assets/"))
      return route.fulfill({ path: resolve("dist", path || "index.html") });
    if (request.method() === "POST") {
      assert.equal(request.headers()["x-steinel"], "1");
      assert.equal(path, "api/0/configuration");
      configuration = request.postDataJSON();
    }
    const responses = {
      "api/projects": [{ project: "Lab", network: "West" }],
      "api/0/configuration": configuration,
      "api/0/health": { timeouts: 0 },
      "api/0/devices": [device],
      "api/0/history": [],
      "api/0/groups": { groups: [], definitions: [] },
      "api/0/schedules": [],
      "api/0/commission": { mode: "imported" },
      "api/0/catalog": [],
      "api/0/jobs": { state: "idle" },
      "api/0/properties": { properties: [] },
    };
    assert.ok(path in responses, path);
    return route.fulfill({ json: responses[path] });
  });
  await page.goto(base);
  const tabs = page.locator("nav button");
  await page.getByText("timeouts").waitFor();
  assert.equal(await tabs.count(), 10);
  for (const language of ["de", "pl", "fr", "en"]) {
    await page.locator("header select").last().selectOption(language);
    for (let i = 0; i < 10; i++) {
      await tabs.nth(i).click();
      await page.waitForSelector("fieldset:enabled");
      assert.equal(
        await page.locator("h1").innerText(),
        await tabs.nth(i).innerText(),
      );
      assert.equal(await page.getByRole("status").count(), 0);
      if (i === 7)
        assert.equal(await page.locator("fieldset button").count(), 0);
    }
  }
  await tabs.nth(4).click();
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await page.getByLabel("Name", { exact: true }).fill("Evening");
  await page.getByRole("button", { name: "Save locally only" }).click();
  await page.getByText("Saved", { exact: true }).waitFor();
  assert.deepEqual(configuration.profiles, [
    { name: "Evening", threshold: 0, run_time: 0 },
  ]);
  assert.deepEqual(errors, []);
  console.log(
    "Manager browser passed for 40 Ingress views and local profile save",
  );
} finally {
  await browser.close();
}
