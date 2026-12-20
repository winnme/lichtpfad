<script setup lang="ts">
import { computed, ref } from "vue";
const p = defineProps<{ index: number; lang: string }>();
const expanded = ref(false);
import { translate } from "./managerText";
const t = (key: string) => translate(p.lang, key);
const old = ref(0),
  next = ref(0),
  secret = ref(""),
  file = ref<File>(),
  busy = ref(false),
  report = ref<any>(),
  error = ref(false);
const compatible = computed(
  () =>
    (!old.value && !next.value) ||
    report.value?.pairs?.some(
      ([a, b]: number[]) => a === old.value && b === next.value,
    ),
);
async function check(download = false) {
  if (!compatible.value) return;
  if (!file.value) return;
  busy.value = true;
  error.value = false;
  const password = new TextEncoder().encode(secret.value);
  secret.value = "";
  try {
    if (password.length > 512 || file.value.size > 4194304) throw Error();
    const head = new Uint8Array(36);
    const view = new DataView(head.buffer);
    view.setUint16(0, old.value, true);
    view.setUint16(2, next.value, true);
    if (download)
      head.set(
        report.value.review.match(/../g).map((b: string) => parseInt(b, 16)),
        4,
      );
    const res = await fetch(
      "api/portable/gateway/" +
        p.index +
        "/roster" +
        (download ? "-export" : ""),
      {
        method: "POST",
        headers: { "X-Steinel": "1" },
        body: new Blob([
          new Uint8Array([password.length & 255, password.length >> 8]),
          password,
          head,
          file.value,
        ]),
      },
    );
    if (!res.ok) throw Error();
    if (!download) {
      report.value = await res.json();
      return;
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = "inventory.lpcfg";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  } catch {
    error.value = true;
    if (report.value) report.value.review = "";
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <details @toggle="expanded = ($event.target as HTMLDetailsElement).open">
    <summary>
      {{ t("Device changes from Steinel export") }}
    </summary>
    <fieldset v-if="expanded" :disabled="busy">
      <p>
        {{
          t(
            "Add or remove devices in Steinel Connect. Compare a new full export. Only the backup changes.",
          )
        }}
      </p>
      <input
        type="file"
        accept=".json,.lpcfg"
        @change="
          file = ($event.target as HTMLInputElement).files?.[0];
          report = undefined;
          old = next = 0;
        "
      />
      <label
        >{{ t("Archive password for each step")
        }}<input type="password" autocomplete="off" v-model="secret"
      /></label>
      <template v-if="report">
        <p>{{ report.retained }} {{ t("retained") }}</p>
        <label v-for="group in ['removed', 'added']"
          >{{ t(group) }}
          <select
            :value="group === 'removed' ? old : next"
            @change="
              group === 'removed'
                ? (old = Number(($event.target as HTMLSelectElement).value))
                : (next = Number(($event.target as HTMLSelectElement).value));
              report.review = '';
              report.changes = [];
            "
          >
            <option value="0">—</option>
            <option v-for="d in report[group]" :value="d.address">
              {{ d.name }} · {{ d.address }} · {{ d.group }}
            </option>
          </select></label
        >
        <p>
          {{ t("To copy settings, select both devices and compare again.") }}
        </p>
        <details v-if="report.bindings?.length">
          <summary>
            {{ t("bindingChanges") }} · {{ report.bindings.length }}
          </summary>
          <p v-for="b in report.bindings">
            {{ b.address }} + {{ b.element }} · {{ b.model }} · AppKey
            {{ b.before?.join(", ") || "—" }} → {{ b.after?.join(", ") || "—" }}
          </p>
        </details>
        <p v-if="old && next && !compatible" role="alert">
          {{ t("blockedReplacement") }}
        </p>
        <p v-for="c in report.changes">
          {{ c.scene }} · {{ c.field }} · {{ c.before }} → {{ c.after }}
        </p>
        <button v-if="report.review && compatible" @click="check(true)">
          ↓ LPCFG
        </button>
      </template>
      <button :disabled="!file || !compatible" @click="check()">
        {{ t("Compare devices") }}
      </button>
      <p v-if="error" role="alert">
        {{
          t(
            "Check password, network, addresses and compatible device profiles.",
          )
        }}
      </p>
    </fieldset>
  </details>
</template>
