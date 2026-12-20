<script setup lang="ts">
import { ref, onBeforeUnmount } from "vue";
const p = defineProps<{
  labels: string[];
  devices: any[];
  lang: string;
  base: string;
  request: (path: string, body?: unknown) => Promise<any>;
}>();
const t = (de: string, en: string) => (p.lang === "de" ? de : en);
const rows = ref<any[]>([]),
  busy = ref(false),
  stopped = ref(false),
  status = ref("");
onBeforeUnmount(() => (stopped.value = true));
async function scan(device: any) {
  busy.value = true;
  stopped.value = false;
  rows.value = [];
  status.value = "";
  try {
    for (const [i, label] of p.labels.entries()) {
      if (i) await new Promise((r) => setTimeout(r, 5100));
      if (stopped.value) break;
      const field = i + 43;
      try {
        const result = await p.request(
          p.base + "lc/" + device.address + "/" + field,
          {},
        );
        if (result.uuid !== device.uuid) throw Error();
        rows.value.push({
          ...result,
          field,
          label,
          address: device.address,
          desired: result.previous ?? result.actual,
        });
      } catch {
        rows.value.push({ field, label });
      }
    }
  } finally {
    busy.value = false;
  }
}
async function send(row: any) {
  busy.value = true;
  try {
    const review = await p.request(p.base + "preview", {
      addresses: [row.address],
      field: row.field,
      value: row.desired,
    });
    const current = review.rows[0];
    if (current.uuid !== row.uuid || current.before !== row.actual)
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
    status.value = row.label + " · " + result.state;
    if (result.state === "confirmed") row.actual = result.actual;
    else row.actual = undefined;
  } catch {
    status.value = t("Erneut auslesen", "Read again");
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <details>
    <summary>
      {{ t("Alle LC-Parameter vergleichen", "Compare all LC properties") }}
    </summary>
    <p>
      {{
        t(
          "Vorheriger Messwert → aktueller Wert · Rohwerte · etwa zwei Minuten",
          "Previous → current reading · raw values · about two minutes",
        )
      }}
    </p>
    <button
      v-for="d in devices"
      :disabled="busy || !d.selected || !d.verified || !d.available"
      @click="scan(d)"
    >
      {{ d.name }} · {{ d.address }}
    </button>
    <button v-if="busy" @click="stopped = true">Stop</button>
    <p aria-live="polite">
      {{ rows.length }} / {{ labels.length }} {{ status }}
    </p>
    <article v-for="r in rows">
      {{ r.label }} · {{ r.previous ?? "—" }} → {{ r.actual ?? "—" }}
      <strong
        v-if="r.previous != null && r.actual != null && r.actual !== r.previous"
        >{{ t("Abweichung", "Changed") }}</strong
      >
      <template v-if="r.actual != null && (r.field < 50 || r.field > 53)"
        ><input type="number" min="0" v-model.number="r.desired" /><button
          :disabled="busy || r.desired === r.actual"
          @click="send(r)"
        >
          {{ t("Vorschau", "Preview") }}
        </button></template
      >
    </article>
  </details>
</template>
