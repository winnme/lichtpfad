import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { resolve } from "node:path";
import { chromium } from "playwright";

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
const app = spawn("python3", ["tests/vendor_browser.py"], {
  env: { ...process.env, PYTHONPATH: "." },
  stdio: ["pipe", "pipe", "inherit"],
});
const replies = createInterface({ input: app.stdout })[Symbol.asyncIterator]();
try {
  const page = await browser.newPage({
    locale: "en",
    viewport: { width: 390, height: 844 },
  });
  const base = "http://localhost/api/hassio_ingress/test/";
  const errors = [];
  let posts = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  page.setDefaultTimeout(5000);
  await page.route("**/*", async (route) => {
    const req = route.request();
    assert.ok(req.url().startsWith(base));
    const path = req.url().slice(base.length);
    if (!path || path.startsWith("assets/"))
      return route.fulfill({ path: resolve("dist", path || "index.html") });
    assert.ok(
      path === "api/projects" || path.startsWith("api/simulation/vendor/"),
      path,
    );
    const request = { url: "/" + path, method: req.method() };
    if (req.method() === "POST") {
      posts++;
      assert.equal(req.headers()["x-steinel"], "1");
      request.headers = { "x-steinel": "1" };
      request.json = req.postDataJSON();
    }
    app.stdin.write(JSON.stringify(request) + "\n");
    const response = JSON.parse((await replies.next()).value);
    assert.equal(response.status, 200);
    await route.fulfill({ ...response, contentType: "application/json" });
  });
  await page.goto(base);
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Simulate manufacturer values");
  for (const [lang, heading] of [
    ["de", "Herstellerwerte simulieren"],
    ["pl", "Symuluj wartości producenta"],
    ["fr", "Simuler les paramètres du fabricant"],
    ["en", "Simulate manufacturer values"],
  ]) {
    await page.locator("header select").selectOption(lang);
    await page.getByRole("heading", { name: heading, exact: true }).waitFor();
  }
  await page.getByLabel("Manufacturer field").selectOption("5");
  for (const blocked of [7, 22]) {
    assert.equal(
      await page
        .locator('.vendor-demo option[value="' + blocked + '"]')
        .count(),
      0,
    );
  }
  const input = page.getByLabel("New value");
  const review = page.getByRole("button", { name: "Review change" });
  await input.fill("2");
  assert.ok(await review.isDisabled());
  await input.fill("0");
  assert.ok(await review.isDisabled());
  await input.fill("1");
  await review.click();
  await page.getByText(/SET [a-f0-9]+/).waitFor();
  assert.equal(posts, 1);
  assert.ok(await input.isDisabled());
  await click("Confirm simulated write");
  await page.getByText("Readback verified 1").waitFor();
  await click("Review restore");
  await page.getByText(/1 → 0/).waitFor();
  await click("Confirm simulated restore");
  await page.getByText("Initial value restored and verified 0").waitFor();
  await click("New exercise");
  await page.getByRole("checkbox").check();
  await review.click();
  await click("Confirm simulated write");
  await page.getByText(/Readback unconfirmed/).waitFor();
  await click("Review restore");
  await click("Confirm simulated restore");
  await page.getByText("Initial value restored and verified 0").waitFor();
  assert.equal(posts, 8);
  await click("New exercise");
  await page.getByRole("checkbox").uncheck();
  await page.getByLabel("Manufacturer field").selectOption("41");
  for (const invalid of [
    "1,1",
    "1, 0",
    "1, 2,",
    "1,2,3,4,5,6",
    "32768",
    "1e2",
  ]) {
    await input.fill(invalid);
    assert.ok(await review.isDisabled(), invalid);
  }
  await input.fill("");
  await review.click();
  await click("Confirm simulated write");
  await page.getByText("Readback verified []").waitFor();
  await click("Review restore");
  await click("Confirm simulated restore");
  await page
    .getByText("Initial value restored and verified [1, 4660]")
    .waitFor();
  assert.equal(posts, 12);
  assert.deepEqual(errors, []);
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  console.log(
    "Vendor simulation through Ingress passed, including lost reply and verified restore",
  );
} finally {
  app.stdin.end();
  await browser.close();
}
