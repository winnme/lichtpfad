<script setup lang="ts">
import { retryMissing } from "./scanRetry";
import { computed, ref, onBeforeUnmount, watch } from "vue";
const p = defineProps<{
  labels: string[];
  devices: any[];
  lang: string;
  base: string;
  request: (path: string, body?: unknown) => Promise<any>;
}>();
import { translate } from "./managerText";
const t = (key: string) => translate(p.lang, key);
const rows = ref<any[]>([]),
  busy = ref(false),
  stopped = ref(false),
  status = ref("");
const again = ref(false);
let timer: number | undefined;
function cancel() {
  window.clearTimeout(timer);
  timer = undefined;
  stopped.value = true;
}
onBeforeUnmount(cancel);
watch(() => p.base, cancel, { flush: "sync" });
const vendorFields = ref(new Map<number, string>());
const single = ref(0);
async function catalog() {
  cancel();
  rows.value = [];
  single.value = 0;
  status.value = "";
  if (!vendor.value) return;
  busy.value = true;
  try {
    const result = await p.request(p.base + "properties");
    const fields = new Map<number, string>();
    for (const entry of result.properties) {
      if (
        Number.isInteger(entry.id) &&
        ((entry.id >= 1 && entry.id <= 35) ||
          (entry.id >= 39 && entry.id <= 55))
      )
        fields.set(entry.id, entry.name);
    }
    if (!fields.size) throw Error();
    vendorFields.value = fields;
  } catch {
    vendorFields.value.clear();
    status.value = t("Read again");
  } finally {
    busy.value = false;
  }
}
const vendor = ref(false);
async function pin(row: any) {
  if (!confirm(t("pin") + " · " + row.label + " · " + row.actual + "?")) return;
  busy.value = true;
  try {
    const result = await p.request(
      p.base + "baseline/" + row.model + "/" + row.field,
      { uuid: row.uuid, element: row.element, actual: row.actual },
    );
    row.target = row.desired = result.target;
  } catch {
    status.value = t("Read again");
  } finally {
    busy.value = false;
  }
}
async function discover(retry = false) {
  cancel();
  busy.value = true;
  try {
    if (retry) {
      status.value = await retryMissing(p, t);
      return;
    }
    await p.request(p.base + "scan", {});
    status.value = t("scanSent");
  } catch {
    status.value = t("Read again");
  } finally {
    busy.value = false;
  }
}
async function scan(device: any, repeat = false) {
  cancel();
  busy.value = true;
  stopped.value = false;
  rows.value = [];
  if (
    device.models?.filter(
      (m: any) =>
        m.company === (vendor.value ? 0x0563 : null) &&
        m.model === (vendor.value ? 0x1001 : 0x1310) &&
        (m.live_bound ?? m.imported_app_key != null),
    ).length !== 1
  ) {
    status.value = t("noBinding");
    busy.value = false;
    return;
  }
  status.value = "";
  try {
    const model = vendor.value ? "vendor" : "lc";
    const entries = vendor.value
      ? [...vendorFields.value].filter(
          ([id]) => !single.value || single.value === id,
        )
      : p.labels.map((label, i) => [i + 43, label] as const);
    for (const [i, [field, label]] of entries.entries()) {
      if (i) await new Promise((r) => setTimeout(r, 5100));
      if (stopped.value) break;

      try {
        const result = await p.request(
          p.base + model + "/" + device.address + "/" + field,
          {},
        );
        if (result.uuid !== device.uuid) throw Error();
        rows.value.push({
          ...result,
          model,
          field,
          label,
          address: device.address,
          desired: result.target ?? result.previous ?? result.actual,
        });
      } catch {
        rows.value.push({ field, label });
      }
    }
    if (!repeat && again.value && !stopped.value) {
      timer = window.setTimeout(() => {
        const next = p.devices.find(
          (d) => d.uuid === device.uuid && d.address === device.address,
        );
        if (
          again.value &&
          !busy.value &&
          next?.selected &&
          next.available &&
          next.verified
        )
          void scan(next, true);
      }, 300000);
    }
  } finally {
    busy.value = false;
  }
}
const drift = computed(() =>
  rows.value.filter(
    (r) =>
      r.model === "lc" &&
      r.target != null &&
      r.actual != null &&
      r.target !== r.actual &&
      (r.field < 50 || r.field > 53),
  ),
);
async function restore() {
  const plan = drift.value.slice();
  if (!plan.length) return;
  cancel();
  stopped.value = false;
  busy.value = true;
  try {
    const first = plan[0];
    const preview = await p.request(p.base + "restore-plan", {
      address: first.address,
      uuid: first.uuid,
      element: first.element,
      fields: plan.map((r) => r.field),
    });
    if (
      stopped.value ||
      preview.rows.length !== plan.length ||
      !preview.rows.every(
        (v: any, i: number) =>
          v.field === plan[i].field &&
          v.uuid === plan[i].uuid &&
          v.before === plan[i].actual &&
          v.desired === plan[i].target &&
          v.element === plan[i].element,
      )
    )
      throw Error();
    if (
      !confirm(
        t("restoreTargets") +
          " · " +
          first.address +
          "?\n" +
          plan
            .map((r) => r.label + " · " + r.actual + " → " + r.target)
            .join("\n"),
      )
    )
      return;
    let token = preview.token;
    for (const r of plan) {
      if (stopped.value || !token) break;
      const result = await p.request(p.base + "restore-step/" + token, {});
      status.value = r.label + " · " + t(result.row.state);
      if (result.row.state !== "confirmed") {
        r.actual = undefined;
        break;
      }
      r.actual = result.row.actual;
      token = result.token;
    }
  } catch {
    status.value = t("Read again");
  } finally {
    busy.value = false;
  }
}
async function send(row: any) {
  cancel();
  busy.value = true;
  try {
    const review = await p.request(p.base + "preview", {
      addresses: [row.address],
      field: row.field,
      value: row.desired,
    });
    const current = review.rows[0];
    if (
      current.uuid !== row.uuid ||
      current.element !== row.element ||
      current.before !== row.actual
    )
      throw Error();
    if (
      !confirm(
        row.address +
          " · " +
          row.label +
          " · " +
          row.actual +
          " → " +
          row.desired +
          "?",
      )
    )
      return;
    const [result] = await p.request(p.base + "confirm/" + review.token, {});
    status.value = row.label + " · " + t(result.state);
    if (result.state === "confirmed") row.actual = result.actual;
    else row.actual = undefined;
  } catch {
    status.value = t("Read again");
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <details>
    <summary>
      {{ t("Compare all LC properties") }}
    </summary>
    <p>
      {{ t("Previous → current reading · raw values · about two minutes") }}
    </p>
    <label
      ><input
        type="checkbox"
        v-model="vendor"
        :disabled="busy"
        @change="catalog"
      />
      Steinel 0x1001 · HEX</label
    >
    <select
      v-if="vendor"
      v-model="single"
      :disabled="busy"
      @change="
        cancel();
        rows = [];
      "
    >
      <option :value="0">{{ t("allVendor") }} ({{ vendorFields.size }})</option>
      <option v-for="[id, name] in vendorFields" :value="id">
        {{ id }} · {{ name }}
      </option>
    </select>
    <label
      ><input
        type="checkbox"
        v-model="again"
        @change="!again && cancel()"
        :disabled="busy"
      />{{ t("repeatScan") }}</label
    >
    <button
      v-for="d in devices"
      :disabled="
        busy ||
        (vendor && !vendorFields.size) ||
        !d.selected ||
        !d.verified ||
        !d.available
      "
      @click="scan(d)"
    >
      {{ d.name }} · {{ d.address }}
    </button>
    <button :disabled="busy" @click="discover()">{{ t("discover") }}</button>
    <button :disabled="busy" @click="discover(true)">
      {{ t("retryMissing") }}
    </button>
    <button v-if="busy" @click="cancel">Stop</button>
    <p aria-live="polite">
      {{ rows.length }} /
      {{ vendor ? (single ? 1 : vendorFields.size) : labels.length }}
      {{ status }}
    </p>
    <button v-if="drift.length" :disabled="busy" @click="restore">
      {{ t("restoreTargets") }} ({{ drift.length }})
    </button>
    <article v-for="r in rows">
      {{ r.label }} · {{ r.previous ?? "—" }} → {{ r.actual ?? "—" }}
      <strong
        v-if="r.previous != null && r.actual != null && r.actual !== r.previous"
        >{{ t("Changed") }}</strong
      >
      <template v-if="r.actual != null">
        <button :disabled="busy || r.target === r.actual" @click="pin(r)">
          {{ t("pin") }}
        </button>
        <strong v-if="r.target != null"
          >{{ r.actual !== r.target ? t("drift") : "✓" }} ·
          {{ r.target }}</strong
        >
      </template>
      <template
        v-if="
          r.model === 'lc' && r.actual != null && (r.field < 50 || r.field > 53)
        "
        ><input type="number" min="0" v-model.number="r.desired" /><button
          :disabled="busy || r.desired === r.actual"
          @click="send(r)"
        >
          {{ t("Preview") }}
        </button></template
      >
    </article>
  </details>
</template>
