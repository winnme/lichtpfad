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
  let retries = 0;
  let checks = 0,
    simulations = 0;
  let archiveOnly = false;
  let setupRestart = false;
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
      if (path === "api/0/scan/retry") {
        assert.deepEqual(request.postDataJSON(), { revision: 9 });
        retries++;
        return route.fulfill({ json: { revision: 9, submitted: true } });
      }
      if (path === "api/0/edit") {
        assert.equal(request.postDataJSON().fields.roles, "1000000000000000");
        return route.fulfill({
          json: { summary: { index: 0 }, token: "review" },
        });
      }
      if (path === "api/0/edit/review")
        return route.fulfill({ json: { state: "submitted" } });
      if (path === "api/0/profile-review") {
        assert.equal(request.postData(), "test backup only");
        return route.fulfill({
          json: {
            revision: "2",
            rows: [
              {
                address: 2,
                source: 49152,
                name: "Lamp",
                scene: 3,
                field: "threshold",
                desired: 2000,
                before: 1800,
                state: "different",
                token: "example-only",
              },
            ],
          },
        });
      }
      if (path === "api/0/profile-confirm") {
        assert.deepEqual(request.postDataJSON(), { token: "example-only" });
        return route.fulfill({
          json: { id: 5, state: "confirmed", actual: 2000 },
        });
      }
      if (path === "api/portable/history")
        return route.fulfill({
          json: [{ id: "f".repeat(64), bytes: 8807, time: 1 }],
        });
      if (path === "api/portable/compare-copy")
        return route.fulfill({
          json: {
            saved: 2,
            selected: null,
            identical: true,
            count: 0,
            editable: 0,
          },
        });
      if (path === "api/portable/recall")
        return route.fulfill({ body: "LPCF" });
      if (path === "api/portable/gateway/0/compare") {
        return route.fulfill({
          json: {
            mergeable: false,
            cloudWrite: false,
            fields: [
              {
                address: 2,
                field: "threshold",
                status: "conflict",
                base: 20,
                incoming: 22,
                actual: 21,
              },
            ],
          },
        });
      }
      if (path === "api/portable/gateway/0/status")
        return route.fulfill({
          json: archiveOnly
            ? {
                revision: 0,
                bytes: 0,
                archiveOnly: true,
                pairing: 1,
                bootstrapFormat: 1,
              }
            : { revision: 4, bytes: 970, areaFormat: 1, profileFormat: 1 },
        });
      if (path === "api/portable/gateway/0/area-preview")
        return route.fulfill({
          json: {
            revision: 4,
            bytes: 970,
            token: "area-token",
            areas: [
              { group: 49152, name: "North", leader: 5, motion: 2, members: 2 },
            ],
          },
        });
      if (path === "api/portable/gateway/0/area-save") {
        assert.deepEqual(
          request.postDataBuffer(),
          Buffer.from("\0\0area-token"),
        );
        return route.fulfill({
          json: {
            revision: 4,
            bytes: 970,
            savedAreas: 1,
            restartRequired: true,
          },
        });
      }
      if (path === "api/portable/gateway/0/stage-mesh") {
        const body = request.postDataBuffer();
        assert.equal(body.readUInt16LE(2 + body.readUInt16LE(0)), 0x1901);
        return route.fulfill({
          json: {
            archiveOnly: true,
            sender: 0x1901,
            setupRestart,
            token: "preview-id",
            revision: 1,
            bytes: 1024,
          },
        });
      }
      if (path === "api/portable/gateway/0/stage-profiles") {
        return route.fulfill({
          json: {
            token: "profile-id",
            revision: 5,
            bytes: 1024,
            targets: [
              { address: 2, source: 2, seconds: 180, lux: 20, scene: 3 },
            ],
          },
        });
      }
      if (path === "api/portable/gateway/0/commit") {
        if (archiveOnly && setupRestart) {
          assert.deepEqual(
            request.postDataBuffer(),
            Buffer.from("\0\0preview-id"),
          );
          return route.fulfill({
            json: {
              revision: 1,
              bytes: 1024,
              restarting: true,
              verified: true,
            },
          });
        }
        assert.deepEqual(
          request.postDataBuffer(),
          Buffer.from("\0\0profile-id"),
        );
        return route.fulfill({
          json: {
            revision: 5,
            bytes: 1024,
            restartRequired: true,
            verified: true,
          },
        });
      }
      if (path === "api/portable/gateway/0/stage") {
        return route.fulfill({
          json: { token: "preview-id", revision: 5, bytes: 1024 },
        });
      }
      if (path === "api/portable/gateway/0/discard") {
        assert.equal(
          request.postDataBuffer().subarray(2).toString(),
          "preview-id",
        );
        return route.fulfill({
          json: { revision: 4, bytes: 970, verified: false },
        });
      }
      if (path === "api/portable/preview" || path === "api/portable/leader-9") {
        const simulated = path.endsWith("-9");
        assert.deepEqual(
          request.postDataBuffer(),
          Buffer.from([0, 0, 123, 125]),
        );
        return route.fulfill({
          json: {
            view: {
              network: "Example",
              neighbors: [{ source: 49152, target: 49154 }],
              reactions: [],
              windows: [],
              temporary: [],
              sequences: [],
              subscenes: [],
              areas: [{ id: "a", name: "North" }],
              zones: [{ id: "z", area: "a" }],
              products: [
                { address: 2, zone: "z", name: "Lamp", group: 49152 },
                { address: 6, zone: "z", name: "Second", group: 49152 },
              ],
              sensors: [
                { kind: "motion", node: 2, element: 4, enabled: true },
                { kind: "lux", node: 2, element: 5, enabled: !simulated },
                { kind: "lux", node: 6, element: 9, enabled: simulated },
              ],
              functions: [{ group: 49152, leader: simulated ? 9 : 5 }],
              profiles: [],
              scenes: [{ name: "Evening scene" }],
            },
          },
        });
      }
      if (path === "api/portable/gateway/0/roster")
        return route.fulfill({
          json: {
            retained: 0,
            removed: [{ name: "A", address: 2 }],
            added: [{ name: "B", address: 5 }],
            changes: [],
            review: "01".repeat(32),
            pairs: [],
          },
        });
      if (path === "api/0/firmware/rehearse") {
        if (request.headers()["x-dfu-simulation"] === "step")
          return route.fulfill({
            json: {
              simulation: true,
              install: false,
              state: "running",
              received: 32768,
              image_bytes: 251308,
              token: "one",
            },
          });
        assert.equal(
          request.headers()["content-type"],
          "application/octet-stream",
        );
        assert.equal(request.postDataBuffer().length, 251928);
        simulations++;
        return route.fulfill({
          json: {
            simulation: true,
            install: false,
            objects: 63,
            packets: 12586,
            reconnections:
              request.headers()["x-dfu-simulation"] === "recovery"
                ? 62
                : undefined,
            block_bytes: 4096,
            image_bytes: 251308,
            init_bytes: 142,
            crc32: "ed5d1ac6",
            sha256: "fixture",
          },
        });
      }
      if (path === "api/0/firmware/step") {
        const { action, token } = request.postDataJSON();
        assert.equal(token, action === "interrupt" ? "one" : "two");
        return route.fulfill({
          json: {
            simulation: true,
            install: false,
            state: action === "interrupt" ? "interrupted" : "cancelled",
            received: 32768,
            image_bytes: 251308,
            token: action === "interrupt" ? "two" : undefined,
          },
        });
      }
      if (path === "api/0/firmware") {
        checks++;
        return route.fulfill({ json: { checked: true } });
      }
      assert.equal(path, "api/0/configuration");
      configuration = request.postDataJSON();
    }
    const responses = {
      "api/projects": [{ project: "Lab", network: "West" }],
      "api/0/configuration": configuration,
      "api/0/health": { timeouts: 0 },
      "api/0/devices": [device],
      "api/0/history": [],
      "api/0/admin": {
        role: "admin",
        transport: "http",
        settings: { project: "A", network: "B" },
        snapshots: [],
      },
      "api/0/groups": {
        groups: [],
        definitions: [],
        revision: 9,
        busy: 0,
        retry: 1,
        members: [{ id: 0, address: 12 }],
      },
      "api/0/schedules": [],
      "api/0/commission": { mode: "imported" },
      "api/0/catalog": [],
      "api/0/firmware": {
        adapters: checks
          ? [
              {
                name: "BT Rpi HWR",
                address: "AA",
                powered: true,
                observations: [
                  {
                    suffix: "44:55",
                    mode: "SfuTg",
                    bootloader: 7,
                    gatt: "secure",
                  },
                ],
              },
            ]
          : [],
        selected: checks ? "AA" : "",
        history: [
          {
            time: "2026-12-19 02:00:00",
            catalog: checks === 0,
            gateway: true,
            devices: [
              {
                ...device,
                state: "hardware",
                install: false,
                firmware: "1.9.0",
                latest: { name: "Spot ONE SC", version: "1.9.0" },
              },
            ],
          },
        ],
      },
      "api/0/jobs": { state: "idle" },
      "api/0/properties": { properties: [] },
    };
    assert.ok(path in responses, path);
    return route.fulfill({ json: responses[path] });
  });
  await page.goto(base);
  const tabs = page.locator("nav button");
  await page.getByText("Timeouts", { exact: false }).first().waitFor();
  assert.equal(await tabs.count(), 11);
  for (const language of ["de", "pl", "fr", "en"]) {
    await page.locator("header select").last().selectOption(language);
    for (let i = 0; i < 11; i++) {
      await tabs.nth(i).click();
      await page.waitForSelector(
        [0, 2, 5].includes(i) ? ".summary" : "fieldset:enabled",
      );
      assert.equal(
        await page.locator("h1").innerText(),
        await tabs.nth(i).innerText(),
      );
      assert.equal(await page.getByRole("status").count(), 0);
      if (i === 1) {
        const name = {
          de: "Gateway verwalten",
          en: "Manage gateway",
          pl: "Zarządzaj bramką",
          fr: "Gérer la passerelle",
        }[language];
        await page.getByText(name, { exact: true }).click();
        await page.getByText(/HTTP /).first().waitFor({ timeout: 5000 });
      }
      if (i === 7)
        assert.equal(await page.locator("fieldset button").count(), 0);
    }
  }
  await page
    .getByText("Hardware unconfirmed", { exact: false })
    .first()
    .waitFor();
  await page.getByText("No local adapter").waitFor();
  await page.getByRole("button", { name: "Check now" }).click();
  await page
    .getByText("Offline · cached data", { exact: true })
    .first()
    .waitFor();
  assert.equal(checks, 1);
  await page.getByText("Bluetooth cache", { exact: false }).click();
  await page.getByText("GATT secure", { exact: false }).waitFor();
  const upload = page.locator('input[accept=".sfu"]');
  const start = page.getByRole("button", { name: "Run simulation" });
  assert.ok(await start.isDisabled());
  await upload.setInputFiles({
    name: "short.sfu",
    mimeType: "application/octet-stream",
    buffer: Buffer.alloc(64),
  });
  await start.click();
  await page.getByRole("alert").waitFor();
  assert.equal(simulations, 0);
  await upload.setInputFiles({
    name: "reference.sfu",
    mimeType: "application/octet-stream",
    buffer: Buffer.alloc(251928),
  });
  await start.click();
  await page.getByText("Simulation complete", { exact: false }).waitFor();
  await page.getByText("CRC32 ed5d1ac6", { exact: false }).waitFor();
  assert.equal(simulations, 1);
  await page
    .getByRole("button", { name: "Simulate a disconnect per data object" })
    .click();
  await page.getByText(/Verified reconnects.*62/).waitFor();
  await page.getByRole("button", { name: "Step through simulation" }).click();
  await page.getByRole("button", { name: "Simulate disconnect" }).click();
  await page.getByText(/Interrupted.*32768/).waitFor({ timeout: 5000 });
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await page.getByText(/Cancelled.*32768/).waitFor({ timeout: 5000 });
  assert.equal(await page.getByRole("button", { name: /install/i }).count(), 0);
  await tabs.nth(4).click();
  await tabs.nth(7).click();
  const roster = page
    .locator("details")
    .filter({
      has: page.getByText("Device changes from Steinel export", {
        exact: true,
      }),
    })
    .last();
  await roster.locator("summary").click();
  await roster.locator('input[type="file"]').setInputFiles({
    name: "incoming.json",
    mimeType: "application/json",
    buffer: Buffer.from("{}"),
  });
  const compareRoster = roster.getByRole("button", { name: "Compare devices" });
  await compareRoster.click();
  await roster.locator("select").nth(0).selectOption("2");
  await roster.locator("select").nth(1).selectOption("5");
  await roster.getByText(/Transfer blocked/).waitFor();
  assert.ok(await compareRoster.isDisabled());
  assert.equal(await roster.getByText(/↓ LPCFG/).count(), 0);
  await tabs.nth(4).click();
  const review = page.locator("[data-profile-review]");
  await review.locator("summary").click();
  await review.locator("input").fill("test backup only");
  await review.getByRole("button", { name: "Compare with lamps" }).click();
  await review.getByText(/Lamp.*0002.*18 lx.*20 lx/).waitFor();
  assert.equal(await review.locator("input").inputValue(), "");
  page.once("dialog", (dialog) => dialog.accept());
  await review
    .getByRole("button", { name: "Send this value to the lamp" })
    .click();
  await review.getByText(/Device confirmed/).waitFor();
  assert.equal(
    await review
      .getByRole("button", { name: "Send this value to the lamp" })
      .count(),
    0,
  );
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await page.getByLabel("Name", { exact: true }).fill("Evening");
  await page.getByRole("button", { name: "Save locally only" }).click();
  await page.getByText("Saved", { exact: true }).waitFor();
  assert.deepEqual(configuration.profiles, [
    { name: "Evening", threshold: 0, run_time: 0 },
  ]);
  await tabs.nth(9).click();
  await page.locator('input[accept=".json,.lpcfg"]').setInputFiles({
    name: "sample.json",
    mimeType: "application/json",
    buffer: Buffer.from("{}"),
  });
  await page.getByRole("button", { name: "Preview", exact: true }).click();
  await page.getByText("Evening scene").waitFor();
  await page.getByText("Neighbor groups · 1").click();
  await page.getByText("C000 → C002").waitFor();
  assert.ok(
    await page
      .getByRole("radio", { name: /Group brightness sensor.*0005/ })
      .isChecked(),
  );
  assert.ok(
    await page
      .getByRole("checkbox", { name: /Motion detector.*0004/ })
      .isChecked(),
  );
  const alternate = page.getByRole("radio", {
    name: /Group brightness sensor.*0009/,
  });
  await alternate.click();
  await page.getByText(/↶ Preview/).waitFor();
  assert.ok(await alternate.isChecked());
  assert.ok(
    await page
      .getByRole("checkbox", { name: /Motion detector.*0004/ })
      .isChecked(),
  );
  await page.getByText(/↶ Preview/).click();
  await page.getByText(/↶ Preview/).waitFor({ state: "hidden" });
  assert.ok(!(await alternate.isChecked()));
  await page
    .getByPlaceholder("Backup passphrase", { exact: false })
    .fill("local example only");
  await page.getByRole("button", { name: "Compare with gateway" }).click();
  await page.getByText(/0002.*Twilight threshold.*Conflict/).waitFor();
  assert.equal(
    await page.getByRole("button", { name: /Merged JSON/ }).count(),
    0,
  );
  await page.getByRole("button", { name: "Stage backup" }).click();
  await page.getByText(/Revision 5/).waitFor();
  await page.getByRole("button", { name: "Discard", exact: true }).click();
  await page.getByText(/Revision 4/).waitFor();
  await page.getByRole("button", { name: "Check status", exact: true }).click();
  await page
    .getByRole("button", { name: "Preview area sensors from gateway backup" })
    .click();
  await page.getByText(/North.*C000.*0005.*Motion detector 2/).waitFor();
  await page.getByRole("button", { name: "Save area sensors" }).click();
  await page.getByText(/Restart required to load/).waitFor();
  await page.getByRole("button", { name: "Check status", exact: true }).click();
  await page
    .getByRole("button", { name: "Stage backup with area profiles" })
    .click();
  await page.getByText(/0002.*Profile source.*0002.*20 lx.*180 s/).waitFor();
  await page.getByRole("button", { name: "Save backup and targets" }).click();
  await page
    .getByText(/Revision 5.*Restart required.*Readback verified/)
    .waitFor();
  archiveOnly = true;
  await page.getByRole("button", { name: "Check status", exact: true }).click();
  const sender = page.getByLabel(/New exclusively reserved/);
  const setup = page.getByRole("button", { name: "Preview Mesh setup" });
  await sender.fill("8000");
  assert.ok(await setup.isDisabled());
  await sender.fill("1901");
  await setup.click();
  await page.getByRole("button", { name: "Save setup" }).waitFor();
  await page.getByRole("button", { name: "Discard", exact: true }).click();
  await page.getByRole("button", { name: "Check status", exact: true }).click();
  await sender.waitFor();
  setupRestart = true;
  await sender.fill("1901");
  await setup.click();
  await page
    .getByRole("button", { name: "Save and restart", exact: true })
    .click();
  await page
    .getByText(/Revision 1.*Restart requested.*Readback verified/)
    .waitFor();
  await page.getByRole("button", { name: "Check status", exact: true }).click();
  await sender.waitFor();
  assert.equal(
    await page
      .getByRole("button", { name: "Stage backup with area profiles" })
      .count(),
    0,
  );
  assert.equal(
    await page.getByRole("button", { name: "Compare with gateway" }).count(),
    0,
  );
  await page.getByText("Local copies including drafts").click();
  await page
    .locator("details")
    .filter({ hasText: "Local copies including drafts" })
    .getByRole("button", { name: "Check status" })
    .click();
  await page.getByRole("button", { name: "Compare with open file" }).click();
  await page
    .locator("[data-copy-check]")
    .filter({ hasText: "identical byte for byte" })
    .waitFor();
  await page.getByRole("button", { name: /8807 B/ }).click();
  await page.getByText("f".repeat(64) + ".lpcfg", { exact: true }).waitFor();
  await tabs.nth(3).click();
  await page.getByText("Manage gateway").click();
  const retry = page.getByRole("button", { name: "Retry missing replies" });
  await retry.click();
  await page
    .getByText("Retry submitted. Reload to check the result.")
    .waitFor();
  assert.equal(retries, 1);
  assert.ok(await retry.isDisabled());
  await page.getByLabel("Motion", { exact: true }).check();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Preview", exact: true }).click();
  await page
    .getByText("Unconfirmed. Reload before sending again.")
    .waitFor({ timeout: 5000 });
  // Playwright's clock exercises rollover to stale, refresh failure and recovery
  // without waiting on the physical gateway or issuing any Mesh writes.
  const live = await browser.newPage({
    locale: "en",
    viewport: { width: 390, height: 844 },
  });
  live.setDefaultTimeout(5000);
  live.on("pageerror", (error) => errors.push(error.message));
  await live.clock.install();
  let snapshots = 0;
  await live.route("**/*", (route) => {
    const req = route.request();
    assert.equal(req.method(), "GET");
    assert.ok(req.url().startsWith(base));
    const path = req.url().slice(base.length);
    if (!path || path.startsWith("assets/"))
      return route.fulfill({ path: resolve("dist", path || "index.html") });
    if (path === "api/projects")
      return route.fulfill({
        headers: { "X-Lichtpfad-Read-Only": "1" },
        json: [{ project: "Test", network: "East" }],
      });
    if (path === "api/0/health")
      return route.fulfill({
        json: { uptimeMs: 123000, heap: 81920, timeouts: 4 },
      });
    assert.equal(path, "api/0/devices");
    if (++snapshots === 2) return route.fulfill({ status: 502 });
    return route.fulfill({
      json: [
        {
          ...device,
          uptime_ms: 200000,
          stale_after_ms: 180000,
          threshold: 2000,
          threshold_seen_ms: 25000,
          run_time: 120000,
          run_time_seen_ms: 190000,
          sensors: [
            {
              property: 78,
              address: 15,
              raw: "A08601",
              length: 3,
              available: true,
              truncated: false,
              age_seconds: 20,
            },
          ],
        },
        { ...device, address: 1, selected: false },
      ],
    });
  });
  await live.goto(base);
  const card = live.locator('[data-product="000C"]');
  await card.waitFor();
  assert.equal(await live.locator("[data-product]").count(), 1);
  assert.equal(await card.locator('[data-state="fresh"]').count(), 3);
  assert.ok((await card.innerText()).includes("1,000 lx"));
  assert.ok(
    await live.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await live.clock.fastForward(7000);
  await card.locator('[data-state="stale"]').waitFor();
  assert.match(
    await card.locator('[data-state="stale"]').innerText(),
    /Stale · 3 min/,
  );
  assert.equal(snapshots, 1);
  await live.clock.fastForward(25000);
  await live.getByRole("status").waitFor();
  assert.equal(await card.count(), 0);
  await live.clock.fastForward(32000);
  await card.waitFor();
  assert.equal(await live.getByRole("status").count(), 0);
  assert.equal(snapshots, 3);
  await live.close();
  assert.deepEqual(errors, []);
  console.log(
    "Manager browser passed for 44 Ingress views, local profile save and live refresh recovery",
  );
} finally {
  await browser.close();
}
