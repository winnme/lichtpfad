<script setup lang="ts">
import { computed, ref } from "vue";
const props = defineProps<{ lang: string; gateway: number }>();
const labels: Record<string, string> = {
  de: "Vorschau|Sicherungspasswort (mind. 12 Bytes)|Verschlüsseln|Original herunterladen (enthält Schlüssel)|Diagnose|Datei, Zugang oder Passwort prüfen|Cloud-Passwort|Tresorpasswort (mind. 12 Bytes)|Anmelden und speichern|Netze laden|Zugang löschen|Bereiche|Produkte|Hauptlicht|Grundlicht|Dämmerungsschwelle|Helligkeitssensor der Gruppe|Vollautomatik|Passwörter getrennt sichern. Kein Schreiben auf Geräte.|Verlauf Nr.|Aktualisiertes JSON (enthält Schlüssel)",
  en: "Preview|Backup passphrase (12 bytes minimum)|Encrypt|Download original (contains keys)|Diagnostics|Check file, credentials or passphrase|Cloud password|Vault passphrase (12 bytes minimum)|Sign in and save|Load networks|Forget account|Areas|Products|Main light|Basic light|Twilight threshold|Group brightness sensor|Fully automatic|Keep passwords separately. No device writes.|History ID|Updated JSON (contains keys)",
  fr: "Aperçu|Mot de passe de sauvegarde (12 octets minimum)|Chiffrer|Télécharger l’original (contient des clés)|Diagnostic|Vérifiez le fichier et les mots de passe|Mot de passe cloud|Mot de passe du coffre (12 octets minimum)|Connexion et enregistrement|Charger les réseaux|Effacer le compte|Zones|Produits|Éclairage principal|Balisage|Seuil de luminosité|Capteur de luminosité du groupe|Automatique|Conservez les mots de passe séparément. Aucune écriture sur les appareils.|N° historique|JSON actualisé (contient des clés)",
  pl: "Podgląd|Hasło kopii (minimum 12 bajtów)|Szyfruj|Pobierz oryginał (zawiera klucze)|Diagnostyka|Sprawdź plik i hasła|Hasło w chmurze|Hasło sejfu (minimum 12 bajtów)|Zaloguj i zapisz|Wczytaj sieci|Usuń konto|Obszary|Produkty|Światło główne|Światło bazowe|Próg zmierzchu|Czujnik jasności grupy|Pełna automatyka|Przechowuj hasła oddzielnie. Brak zapisu do urządzeń.|Nr historii|Zaktualizowany JSON (zawiera klucze)",
};
const t = computed(() => labels[props.lang].split("|"));
const transaction = ref<number>();
const file = ref<File>(),
  preview = ref<any>(),
  pass = ref(""),
  vault = ref(""),
  email = ref(""),
  password = ref(""),
  busy = ref(false),
  failed = ref(false),
  networks = ref<{ name: string; id: string }[]>([]);
function select(next?: File) {
  file.value = next;
  preview.value = null;
  failed.value = false;
}
async function run(action: string, id = "") {
  busy.value = true;
  failed.value = false;
  try {
    const cloud = ["login", "logout", "networks", "network"].includes(action);
    const secret = new TextEncoder().encode(cloud ? vault.value : pass.value);
    if (secret.length > 512) throw Error();
    const payload = cloud
      ? action === "login"
        ? JSON.stringify({ email: email.value, password: password.value })
        : id
      : file.value!;
    if (action === "login" || action === "networks") networks.value = [];
    password.value = "";
    const response = await fetch(
      "api/portable/" +
        action +
        (action === "updated"
          ? "/" + props.gateway + "/" + transaction.value
          : ""),
      {
        method: "POST",
        headers: { "X-Steinel": "1" },
        body: new Blob([
          new Uint8Array([secret.length & 255, secret.length >> 8]),
          secret,
          payload,
        ]),
      },
    );
    if (!response.ok) throw Error();
    if (action === "logout") {
      networks.value = [];
      email.value = vault.value = "";
      select();
      return;
    }
    if (action === "login" || action === "networks") {
      networks.value = await response.json();
      return;
    }
    if (action === "preview") {
      preview.value = (await response.json()).view;
      return;
    }
    const blob = await response.blob();
    if (action === "network") {
      select(new File([blob], "steinel-backup.json"));
      return;
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download =
      action === "updated"
        ? "steinel-updated-backup.json"
        : action === "protect"
          ? "lichtpfad.lpcfg"
          : action === "original"
            ? "steinel-backup.json"
            : "diagnostics.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch {
    failed.value = true;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <article>
    <h2>Steinel Connect · LPCFG</h2>
    <p>{{ t[18] }}</p>
    <fieldset :disabled="busy">
      <details>
        <summary>Steinel Cloud</summary>
        <input type="email" placeholder="Email" v-model="email" />
        <input
          type="password"
          autocomplete="off"
          :placeholder="t[6]"
          v-model="password"
        />
        <input
          type="password"
          autocomplete="off"
          :placeholder="t[7]"
          v-model="vault"
        />
        <button @click="run('login')">{{ t[8] }}</button>
        <button @click="run('networks')">{{ t[9] }}</button>
        <button @click="run('logout')">{{ t[10] }}</button>
        <button v-for="n in networks" :key="n.id" @click="run('network', n.id)">
          {{ n.name }}
        </button>
      </details>
      <input
        type="file"
        accept=".json,.lpcfg"
        @change="
          select(($event.target as HTMLInputElement).files?.[0]);
          ($event.target as HTMLInputElement).value = '';
        "
      />
      <p>{{ file?.name }}</p>
      <input
        type="password"
        autocomplete="off"
        v-model="pass"
        :placeholder="t[1]"
      />
      <button
        v-for="(action, i) in ['preview', 'protect', 'original', 'diagnostics']"
        :disabled="!file"
        @click="run(action)"
      >
        {{ t[[0, 2, 3, 4][i]] }}
      </button>
      <div>
        <label
          >{{ t[19] }} <input type="number" min="1" v-model="transaction"
        /></label>
        <button :disabled="!file || !transaction" @click="run('updated')">
          {{ t[20] }}
        </button>
      </div>
      <p v-if="failed" role="alert">{{ t[5] }}</p>
    </fieldset>
    <template v-if="preview">
      <h3>{{ preview.network }}</h3>
      <p>
        {{ t[11] }} · {{ preview.areas.map((a: any) => a.name).join(", ") }}
      </p>
      <p>
        {{ t[12] }} · {{ preview.products.map((p: any) => p.name).join(", ") }}
      </p>
      <p v-for="f in preview.functions">
        {{ f.group.toString(16).toUpperCase() }} · {{ t[16] }} ·
        {{ f.leader?.toString(16).padStart(4, "0") ?? "–" }}
      </p>
      <p v-for="p in preview.profiles">
        {{
          p.addresses
            .map((a: number) => a.toString(16).toUpperCase())
            .join(", ")
        }}
        · {{ p.name }} · {{ p.mode === "FULL" ? t[17] : p.mode }} · {{ t[13] }}
        {{ p.main }} % / {{ p.seconds }} s · {{ t[14] }} {{ p.base }} % /
        {{ p.baseSeconds }} s · {{ t[15] }} {{ p.lux }} lx
      </p>
    </template>
  </article>
</template>
<style scoped>
fieldset {
  min-width: 0;
  padding: 0;
  border: 0;
}
input,
button {
  max-width: 100%;
  margin: 4px;
  box-sizing: border-box;
}
input {
  display: block;
  width: min(100%, 28rem);
}
article {
  overflow-wrap: anywhere;
}
</style>
