<script setup lang="ts">
import { ref } from "vue";
const p = defineProps<{ base: string; lang: string; snapshots: string[] }>();
const t = (de: string, en: string) => (p.lang === "de" ? de : en);
const password = ref(""),
  file = ref<File>(),
  busy = ref(false),
  preview = ref<any>(),
  sender = ref(""),
  message = ref(""),
  stage = ref<any>();
async function run(action: string, id = "") {
  if (busy.value) return;
  if (
    action === "restore" &&
    !confirm(
      t(
        "Profile und Nachbarn lokal ersetzen?",
        "Replace profiles and neighbors locally?",
      ),
    )
  )
    return;
  if (
    action === "commit" &&
    !confirm(
      t(
        "Neues Gateway aktivieren und neu starten?",
        "Activate and restart the new gateway?",
      ),
    )
  )
    return;
  const finish = ["commit", "discard"].includes(action);
  const pass = new TextEncoder().encode(finish ? "" : password.value);
  password.value = "";
  busy.value = true;
  message.value = "";
  try {
    if (pass.length > 512 || (!finish && pass.length < 12)) throw Error();
    const n = parseInt(sender.value, 16);
    const path = finish
      ? p.base.replace(/^api\//, "api/portable/gateway/") + action
      : p.base + "recovery/" + action;
    const payload = finish ? stage.value.token : id || file.value;
    if (!payload) throw Error();
    const response = await fetch(path, {
      method: "POST",
      headers: { "X-Steinel": "1" },
      body: new Blob([
        new Uint8Array([pass.length & 255, pass.length >> 8]),
        pass,
        action === "stage" ? new Uint8Array([n & 255, n >> 8]) : "",
        payload,
      ]),
    });
    if (!response.ok) throw Error();
    const names: Record<string, string> = {
      export: "lichtpfad.lpr",
      archive: "network.lpcfg",
      editor: "editor.json",
    };
    if (names[action]) {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await response.blob());
      a.download = names[action];
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
      return;
    }
    const result = await response.json();
    if (action === "inspect") preview.value = result;
    else if (action === "stage") stage.value = result;
    else {
      stage.value = undefined;
      message.value =
        action === "discard"
          ? t("Verworfen", "Discarded")
          : result.verified
            ? t("Geprüft. Status neu laden.", "Verified. Refresh status.")
            : t("Unbestätigt", "Unconfirmed");
    }
  } catch {
    message.value = t(
      "Passwort, Sicherung und Ziel prüfen.",
      "Check password, backup and target.",
    );
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <details>
    <summary>
      {{
        t(
          "Portable Sicherung und Gateway-Wechsel",
          "Portable recovery and migration",
        )
      }}
    </summary>
    <fieldset :disabled="busy">
      <template v-if="!stage">
        <label
          >{{
            t("Archivpasswort je Schritt", "Archive password for each step")
          }}
          <input type="password" autocomplete="off" v-model="password"
        /></label>
        <button v-for="id in snapshots" @click="run('export', id)">
          ↓ LPR · {{ new Date(Number(id) / 1e6).toLocaleString() }}
        </button>
        <p>
          <input
            type="file"
            accept=".lpr"
            @change="
              file = ($event.target as HTMLInputElement).files?.[0];
              preview = undefined;
            "
          />
          <button :disabled="!file" @click="run('inspect')">
            {{ t("Sicherung prüfen", "Inspect backup") }}
          </button>
        </p>
        <template v-if="preview">
          <p>
            Revision {{ preview.revision }} · {{ preview.nodes }}
            {{ t("Geräte", "nodes") }} · {{ preview.profiles }}
            {{ t("Profile", "profiles") }} · {{ preview.edges }}
            {{ t("Nachbarn", "edges") }} · {{ preview.records }}
            {{ t("Editor-Einträge", "editor records") }}
          </p>
          <button @click="run('archive')">↓ LPCFG</button
          ><button @click="run('editor')">↓ Editor JSON</button>
          <button @click="run('restore')">
            {{
              t(
                "Profile und Nachbarn wiederherstellen",
                "Restore profiles and neighbors",
              )
            }}
          </button>
          <p>
            {{
              t(
                "Nur für ein leeres, gekoppeltes Ersatzgateway. Neue, exklusiv reservierte Senderadresse in Hex angeben. Nach Neustart Geräte einzeln prüfen und auswählen.",
                "Only for a blank paired replacement. Enter an exclusively reserved new sender in hex. Verify and select devices after restart.",
              )
            }}
          </p>
          <input maxlength="4" placeholder="Hex" v-model="sender" />
          <button
            :disabled="!/^[0-7][0-9a-f]{3}$/i.test(sender) || sender === '0000'"
            @click="run('stage')"
          >
            {{ t("Migration vorbereiten", "Stage migration") }}
          </button>
        </template></template
      >
      <template v-else
        >Revision {{ stage.revision }} · {{ stage.sender.toString(16) }}
        <button @click="run('commit')">
          {{ t("Aktivieren", "Activate") }}</button><button
          @click="run('discard')"
        >
          {{ t("Verwerfen", "Discard") }}
        </button></template
      >
      <p aria-live="polite">{{ busy ? "…" : message }}</p>
    </fieldset>
  </details>
</template>
