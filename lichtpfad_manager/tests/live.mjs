import { chromium } from "playwright";
import assert from "node:assert/strict";

const baseURL = "http://127.0.0.1:18100/";
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({ locale: "de", baseURL });
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("response", (response) => {
    if (response.status() >= 400)
      errors.push([response.status(), response.url()]);
  });
  page.on("request", (request) => {
    if (request.method() !== "GET") errors.push(request.method());
  });
  const health = async () => {
    const r = await page.request.get("api/0/health");
    assert.equal(r.headers()["x-lichtpfad-read-only"], "1");
    assert.ok(r.ok());
    return (await r.json()).uptimeMs;
  };
  for (let retry = 0; retry < 30; retry++) {
    const r = await page.request
      .get("api/projects", { timeout: 1500 })
      .catch(() => undefined);
    if (r?.ok()) break;
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  const initial = await health();
  await page.goto(baseURL);
  await page.getByText("Live · Nur lesen", { exact: true }).waitFor();
  const product = page.locator("[data-product]").first();
  await product.waitFor();
  const linked = (await (await page.request.get("api/projects")).json())[0]
    .reference;
  if (linked) await page.locator("[data-zone]").first().waitFor();
  const stamp = await page.locator(".summary").first().innerText();
  const refreshed = page.waitForResponse(
    (r) => /\/api\/0\/(devices|areas)$/.test(r.url()),
    { timeout: 45000 },
  );
  assert.ok((await refreshed).ok());
  await page.waitForFunction(
    (old) => document.querySelector(".summary")?.innerText !== old,
    stamp,
  );
  await product.waitFor();
  assert.equal(await page.getByRole("status").count(), 0);
  const tabs = page.locator("nav button");
  assert.equal(await tabs.count(), 11);
  for (let i = 0; i < 11; i++) {
    await tabs.nth(i).click();
    await page.locator("nav button:enabled").first().waitFor();
    assert.deepEqual(errors, []);
    assert.equal(
      await page.locator("h1").innerText(),
      await tabs.nth(i).innerText(),
    );
    assert.equal(await page.getByRole("status").count(), 0);
    assert.equal(
      await page.locator("fieldset:enabled:not([data-simulation])").count(),
      0,
    );
    if (linked && [0, 2, 3, 4, 5].includes(i)) {
      assert.ok((await page.locator("[data-zone]").count()) > 0);
      assert.equal(await page.getByRole("alert").count(), 0);
      if (i === 4)
        assert.ok((await page.locator("[data-profile]").count()) > 0);
    }
    if (linked && i === 4) {
      const editor = page.locator("[data-editor]");
      await editor.locator("summary").click();
      const light = editor.locator("[data-edit=main]").first();
      if (await light.count()) {
        const before = await light.inputValue();
        await light.fill(before === "70" ? "75" : "70");
        assert.equal(await editor.locator("[data-change]").count(), 1);
        await page
          .getByRole("button", { name: "Rückgängig", exact: true })
          .click();
        assert.equal(await light.inputValue(), before);
      }
      assert.equal(await page.locator("[data-save]").count(), 0);
    }
    if (i === 2) assert.ok((await page.locator("main article").count()) > 0);
  }
  assert.ok((await health()) > initial);
  for (const path of [
    "api/0/configuration",
    "api/portable/login",
    "api/portable/revise",
    "api/0/profile-review",
    "api/0/profile-confirm",
    "api/0/commission",
    "api/portable/gateway/0/stage",
    "api/portable/gateway/0/stage-profiles",
  ]) {
    const r = await page.request.post(path, { headers: { "X-Steinel": "1" } });
    assert.equal(r.status(), 403);
  }
  console.log(
    "Live read-only mode: all 11 tabs, increasing ESP uptime and write rejection passed",
  );
} finally {
  await browser.close();
}
