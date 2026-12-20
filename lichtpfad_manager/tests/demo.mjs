import { readFile } from "node:fs/promises";
import { randomBytes } from "node:crypto";
import { example } from "./example.mjs";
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
  const samples = [example()];
  if (process.env.LICHTPFAD_REFERENCE)
    samples.push(await readFile(process.env.LICHTPFAD_REFERENCE));
  for (const sample of samples) {
    await tabs.nth(9).click();
    await page.locator('input[accept=".json,.lpcfg"]').setInputFiles({
      name: "simulation.json",
      mimeType: "application/json",
      buffer: sample,
    });
    await page
      .getByPlaceholder("Backup passphrase", { exact: false })
      .fill(randomBytes(24).toString("hex"));
    const preview = page.getByRole("button", { name: "Preview", exact: true });
    await preview.click();
    const editor = page.locator("[data-editor]");
    await editor.locator("summary").click();
    await editor.locator("[data-edit=leader]").selectOption("9");
    await editor.locator("[data-edit=lux]").first().fill("30");
    await editor.locator("[data-edit=seconds]").nth(1).fill("180");
    await editor.locator("[data-edit=motion]").first().selectOption("false");
    await editor.locator("[data-advanced]").check();
    await editor
      .locator("[data-edit=operationTime]")
      .first()
      .selectOption("true");
    await editor
      .locator("[data-edit=startOperationTime]")
      .first()
      .fill("08:00:00");
    assert.ok(await editor.locator("[data-save]").isDisabled());
    await editor
      .locator("[data-edit=startOperationTime]")
      .first()
      .fill("18:15:00");
    assert.equal(await editor.locator("[data-change]").count(), 6);
    const saved = page.waitForEvent("download");
    await editor.locator("[data-download]").click();
    await page.getByRole("button", { name: "Reset", exact: true }).click();
    assert.equal(await editor.locator("[data-change]").count(), 0);
    await editor
      .locator("[data-load]")
      .setInputFiles(await (await saved).path());
    await editor.locator("[data-change]").nth(5).waitFor();
    page.once("dialog", (dialog) => dialog.accept());
    const backup = page.waitForEvent("download");
    await editor.locator("[data-save]").click();
    assert.equal((await backup).suggestedFilename(), "lichtpfad-draft.lpcfg");
    await preview.click();
    await editor.locator("summary").click();
    assert.equal(await editor.locator("[data-edit=leader]").inputValue(), "9");
    assert.equal(
      await editor.locator("[data-edit=lux]").first().inputValue(),
      "30",
    );
    assert.equal(
      await editor.locator("[data-edit=motion]").first().inputValue(),
      "false",
    );
    assert.equal(
      await editor
        .locator("[data-edit=startOperationTime]")
        .first()
        .inputValue(),
      "18:15:00",
    );
    await page.locator("[data-rehearsal] button").click();
    await page.locator('[data-runtime="0002"]').waitFor();
    assert.equal(await page.locator("[data-runtime]").count(), 2);
    assert.match(
      await page
        .locator('[data-runtime="0002"] [data-field="leader"]')
        .innerText(),
      /0005.*0009/,
    );
    assert.equal(
      await page
        .locator('[data-runtime="0002"] [data-field="lux"]')
        .innerText(),
      "20 lx",
    );
    assert.equal(
      await page
        .locator('[data-runtime="0006"] [data-field="source"]')
        .innerText(),
      "Device · 0006",
    );
    assert.equal(await page.locator("[data-readback]").count(), 1);
    assert.match(
      await page
        .locator('[data-runtime="0002"] [data-field="seconds"]')
        .innerText(),
      /120 s.*180 s/,
    );
    assert.equal(
      await page
        .locator('[data-runtime="0006"] [data-field="seconds"]')
        .innerText(),
      "120 s",
    );
    const delta = page.locator("[data-differences]");
    await delta.locator("summary").click();
    assert.equal(await delta.locator("p").count(), 6);
    const source = page.waitForEvent("download");
    await page
      .getByRole("button", { name: "Download original (contains keys)" })
      .click();
    const bytes = await readFile(await (await source).path());
    assert.ok(bytes.equals(sample));
    const edited = page.waitForEvent("download");
    await delta.locator("button").click();
    assert.equal((await edited).suggestedFilename(), "steinel-draft.json");
    assert.deepEqual(errors, []);
  }
  for (const action of [
    "api/portable/login",
    "api/portable/gateway/0/stage",
    "api/portable/gateway/0/stage-profiles",
    "api/0/profile-review",
    "api/0/profile-confirm",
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
