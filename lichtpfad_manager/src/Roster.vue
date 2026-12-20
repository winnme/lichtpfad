<script setup lang="ts">
import { ref } from "vue";
const p = defineProps<{ index: number; lang: string }>();
const expanded = ref(false);
const t = (de: string, en: string) => (p.lang === "de" ? de : en);
const old = ref(0),
  next = ref(0),
  secret = ref(""),
  file = ref<File>(),
  busy = ref(false),
  report = ref<any>(),
  error = ref(false);
async function check(download = false) {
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
      {{
        t(
          "Gerätewechsel aus Steinel-Export",
          "Device changes from Steinel export",
        )
      }}
    </summary>
    <fieldset v-if="expanded" :disabled="busy">
      <p>
        {{
          t(
            "Geräte in Steinel Connect aufnehmen oder entfernen. Neuen vollständigen Export vergleichen. Nur die Sicherung wird geändert.",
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
        >{{ t("Archivpasswort je Schritt", "Archive password for each step")
        }}<input type="password" autocomplete="off" v-model="secret"
      /></label>
      <template v-if="report">
        <p>{{ report.retained }} {{ t("beibehalten", "retained") }}</p>
        <label v-for="group in ['removed', 'added']"
          >{{ group }}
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
          {{
            t(
              "Für Profilübernahme altes und neues Gerät auswählen und erneut vergleichen.",
              "To copy settings, select both devices and compare again.",
            )
          }}
        </p>
        <p v-for="c in report.changes">
          {{ c.scene }} · {{ c.field }} · {{ c.before }} → {{ c.after }}
        </p>
        <button v-if="report.review" @click="check(true)">↓ LPCFG</button>
      </template>
      <button :disabled="!file || !!old !== !!next" @click="check()">
        {{ t("Geräte vergleichen", "Compare devices") }}
      </button>
      <p v-if="error" role="alert">
        {{
          t(
            "Passwort, Netz, Adressen und kompatible Geräteprofile prüfen.",
            "Check password, network, addresses and compatible device profiles.",
          )
        }}
      </p>
    </fieldset>
  </details>
</template>
