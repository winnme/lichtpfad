<script setup lang="ts">
import { translate } from "./managerText";
import VendorSimulation from "./VendorSimulation.vue";
import Roster from "./Roster.vue";
import LampAudit from "./LampAudit.vue";
import Administration from "./Administration.vue";
import Overview from "./Overview.vue";
import ProfileReview from "./ProfileReview.vue";
import Portable from "./Portable.vue";
import logo from "./lichtpfad.svg";
import { ref, computed, onMounted, onUnmounted } from "vue";
const labels: Record<string, string[]> = {
  de: "Übersicht|Projekte und Netze|Geräte|Gruppen|Lichtprofile|Sensoren|Szenen und Zeitpläne|Inbetriebnahme|Produkte|Sicherung und Diagnose|Aktualisieren|Gateway in den Add-on-Optionen einrichten|Abfrage fehlgeschlagen|Nur lokal speichern|Name|Export|Import|Lesen|Gespeichert|Nur Diagnose. Keine Provisionierung verfügbar.|Lokale Konfiguration ersetzen?|Nachbargruppen|Keine Daten|Entfernen|Hinzufügen|Gerät|Wert|Bereit|Vorschau|Auf Geräte schreiben?|Vorherigen Wert wiederherstellen|Verlauf|Lokales Netz erstellen|Gerät aufnehmen|Einrichtung fortsetzen|Nur im separaten Testnetz. PB-ADV ohne OOB. Noch keine Schlüsselsicherung. Fortfahren?|Auftrag angenommen. Bitte aktualisieren.".split(
    "|",
  ),
  en: "Overview|Projects and networks|Devices|Groups|Light profiles|Sensors|Scenes and schedules|Commissioning|Products|Backup and diagnostics|Refresh|Configure a gateway in add-on options|Request failed|Save locally only|Name|Export|Import|Read|Saved|Diagnostics only. Provisioning unavailable.|Replace local configuration?|Neighbor groups|No data|Remove|Add|Device|Value|Ready|Preview|Write to devices?|Restore previous value|History|Create local network|Provision device|Resume setup|Isolated test network only. PB-ADV without OOB. Key backup unavailable. Continue?|Request accepted. Refresh to check.".split(
    "|",
  ),
  fr: "Aperçu|Projets et réseaux|Appareils|Groupes|Profils lumineux|Capteurs|Scènes et horaires|Mise en service|Produits|Sauvegarde et diagnostic|Actualiser|Configurer une passerelle dans les options du module|Échec de la requête|Enregistrer localement uniquement|Nom|Exporter|Importer|Lire|Enregistré|Diagnostic seul. Provisionnement indisponible.|Remplacer la configuration locale ?|Groupes voisins|Aucune donnée|Retirer|Ajouter|Appareil|Valeur|Prêt|Aperçu|Écrire sur les appareils ?|Rétablir la valeur précédente|Historique|Créer un réseau local|Ajouter un appareil|Reprendre|Réseau de test isolé. PB-ADV sans OOB. Sauvegarde des clés indisponible. Continuer ?|Demande reçue. Actualiser.".split(
    "|",
  ),
  pl: "Przegląd|Projekty i sieci|Urządzenia|Grupy|Profile światła|Czujniki|Sceny i harmonogramy|Uruchomienie|Produkty|Kopie i diagnostyka|Odśwież|Skonfiguruj bramkę w opcjach dodatku|Błąd zapytania|Zapisz tylko lokalnie|Nazwa|Eksport|Import|Odczytaj|Zapisano|Tylko diagnostyka. Dodawanie urządzeń niedostępne.|Zastąpić konfigurację lokalną?|Grupy sąsiednie|Brak danych|Usuń|Dodaj|Urządzenie|Wartość|Gotowe|Podgląd|Zapisać na urządzeniach?|Przywróć poprzednią wartość|Historia|Utwórz sieć lokalną|Dodaj urządzenie|Wznów|Tylko w oddzielnej sieci testowej. PB-ADV bez OOB. Brak kopii kluczy. Kontynuować?|Przyjęto. Odśwież widok.".split(
    "|",
  ),
};
const lang = ref(
  navigator.language.slice(0, 2) in labels
    ? navigator.language.slice(0, 2)
    : "en",
);
const t = computed(() => labels[lang.value]);
const readOnly = ref(false),
  role = ref("admin");
const liveLabel = computed(
  () =>
    ({
      de: "Live · Nur lesen",
      en: "Live · Read only",
      fr: "Direct · Lecture seule",
      pl: "Na żywo · Tylko odczyt",
    })[lang.value],
);
const projects = ref<
    { project: string; network: string; reference?: boolean }[]
  >([]),
  index = ref(0),
  section = ref(0);
const data = ref<any>(null),
  message = ref(0),
  busy = ref(false);
const config = ref<{
  profiles: { name: string; threshold: number; run_time: number }[];
  neighbors: { origin: number; target: number }[];
}>({ profiles: [], neighbors: [] });
const properties = [
  "Ambient Lux On",
  "Ambient Lux Prolong",
  "Ambient Lux Standby",
  "Lightness On",
  "Lightness Prolong",
  "Lightness Standby",
  "Regulator Accuracy",
  "KID",
  "KIU",
  "KPD",
  "KPU",
  "Fade",
  "Fade On",
  "Fade Standby Auto",
  "Fade Standby Manual",
  "Occupancy Delay",
  "Prolong",
  "Run On",
];
const address = ref(1),
  prop = ref(7);
const api = (key: string) => "api/" + index.value + "/" + key;
async function request(path: string, body?: unknown) {
  const r = await fetch(
    path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Steinel": "1" },
          body: JSON.stringify(body),
        },
  );
  if (!r.ok) throw Error();
  if (path === "api/projects") {
    role.value = r.headers.get("X-Lichtpfad-Role") || "admin";
    readOnly.value = r.headers.get("X-Lichtpfad-Read-Only") === "1";
  }
  return r.json();
}
async function run(action: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  message.value = 0;
  try {
    await action();
  } catch {
    message.value = 12;
  } finally {
    busy.value = false;
  }
}
const targets = ref<number[]>([]),
  history = ref<any[]>([]);
const lcField = ref(46),
  lcValue = ref(0);
function apply(field: string | number, value: number, addresses: number[]) {
  run(async () => {
    const plan = await request(api("preview"), { addresses, field, value });
    const changes = plan.rows
      .map(
        (r: any) =>
          r.address + " · " + r.field + " · " + r.before + " → " + r.desired,
      )
      .join("\n");
    if (!confirm(changes + "\n" + t.value[29])) return;
    await request(api("confirm/" + plan.token), {});
    history.value = await request(api("history"));
  });
}
const firmwareLabels: Record<string, string[]> = {
  en: "Check now|Last check|Updates|Needs review|Hardware unconfirmed|Identity unverified|No matching package|Installed version unknown|Up to date|Bootloader unverified|DFU unverified|Offline · cached data|Installation locked|Automatic selection|No local adapter|Security update|Mandatory|Reset required|Catalog|Minimum versions|Adapter unavailable".split(
    "|",
  ),
  de: "Jetzt prüfen|Letzte Prüfung|Updates|Zu prüfen|Hardwarezuordnung ausstehend|Identität ungeprüft|Kein passendes Paket|Installierte Version unbekannt|Aktuell|Bootloader ungeprüft|DFU ungeprüft|Offline · gespeicherte Daten|Installation gesperrt|Automatische Auswahl|Kein lokaler Adapter|Sicherheitsupdate|Verpflichtend|Reset erforderlich|Katalog|Mindestversionen|Adapter nicht verfügbar".split(
    "|",
  ),
  pl: "Sprawdź teraz|Ostatnia kontrola|Aktualizacje|Do sprawdzenia|Sprzęt niepotwierdzony|Tożsamość niepotwierdzona|Brak pakietu|Nieznana wersja|Aktualne|Niezweryfikowany bootloader|Niezweryfikowane DFU|Offline · zapisane dane|Instalacja zablokowana|Wybór automatyczny|Brak lokalnego adaptera|Aktualizacja zabezpieczeń|Obowiązkowa|Wymagany reset|Katalog|Wersje minimalne|Adapter niedostępny".split(
    "|",
  ),
  fr: "Vérifier maintenant|Dernière vérification|Mises à jour|À vérifier|Matériel non confirmé|Identité non vérifiée|Aucun paquet compatible|Version inconnue|À jour|Chargeur non vérifié|DFU non vérifié|Hors ligne · données en cache|Installation verrouillée|Sélection automatique|Aucun adaptateur local|Mise à jour de sécurité|Obligatoire|Réinitialisation requise|Catalogue|Versions minimales|Adaptateur indisponible".split(
    "|",
  ),
};
const fw = computed(() => firmwareLabels[lang.value]);
const canSimulate = computed(() => !readOnly.value && role.value !== "viewer");
const tabs = computed(() => [
  ...t.value.slice(0, 10),
  "Firmware",
  ...(canSimulate.value ? [translate(lang.value, "vendorDemo")] : []),
]);
const last = computed(() => data.value?.history?.[0]);
const lamps = computed<any[]>(() => last.value?.devices ?? []);
const reasons: Record<string, number> = {
  hardware: 4,
  identity: 5,
  unknown: 6,
  version: 7,
  current: 8,
  bootloader: 9,
  dfu: 10,
  minimum: 19,
  compatible: 2,
};
function localTime(value: string) {
  return value
    ? new Date(value.replace(" ", "T") + "Z").toLocaleString(lang.value)
    : "—";
}
const labWords: Record<string, string[]> = {
  de: "DFU-Probelauf|Lokale SFU-Datei wählen|Nur Simulation im Manager. Es werden keine Daten an Leuchten gesendet.|Probelauf starten|Probelauf abgeschlossen|Objekte|Pakete|Bluetooth-Cache · keine bestätigte Gerätezuordnung|Keine passenden Einträge im Cache|Paket nicht unterstützt oder Prüfung fehlgeschlagen|Referenzpaket herunterladen".split(
    "|",
  ),
  en: "DFU rehearsal|Choose a local SFU file|Manager simulation only. No data is sent to lamps.|Run simulation|Simulation complete|Objects|Packets|Bluetooth cache · device association unverified|No matching cached entries|Unsupported package or check failed|Download reference package".split(
    "|",
  ),
  fr: "Simulation DFU|Choisir un fichier SFU local|Simulation dans le Manager uniquement. Aucune donnée envoyée aux luminaires.|Simuler|Simulation terminée|Objets|Paquets|Cache Bluetooth · association non vérifiée|Aucune entrée correspondante|Paquet non pris en charge ou échec de vérification|Télécharger le paquet de référence".split(
    "|",
  ),
  pl: "Symulacja DFU|Wybierz lokalny plik SFU|Tylko symulacja w Managerze. Dane nie są wysyłane do lamp.|Uruchom symulację|Symulacja zakończona|Obiekty|Pakiety|Pamięć Bluetooth · powiązanie niepotwierdzone|Brak pasujących wpisów|Nieobsługiwany pakiet lub błąd weryfikacji|Pobierz pakiet referencyjny".split(
    "|",
  ),
};
const lab = computed(() => labWords[lang.value]);
const labFile = ref<File>();
const labResult = ref<{
  image_bytes: number;
  reconnections?: number;
  block_bytes?: number;
  init_bytes: number;
  objects: number;
  packets: number;
  crc32: string;
  sha256: string;
}>();
const checkpoint = ref<any>();
const labError = ref(false);
const observations = computed(
  () =>
    data.value?.adapters?.find((a: any) => a.address === data.value.selected)
      ?.observations ?? [],
);
function choosePackage(event: Event) {
  checkpoint.value = undefined;
  labFile.value = (event.target as HTMLInputElement).files?.[0];
  labResult.value = undefined;
  labError.value = false;
}
function step(action: string) {
  run(async () => {
    try {
      const report = await request(api("firmware/step"), {
        token: checkpoint.value.token,
        action,
      });
      if (!report.simulation || report.install !== false) throw Error();
      checkpoint.value = report;
      if (report.state === "verified") labResult.value = report;
    } catch {
      checkpoint.value = undefined;
      labError.value = true;
    }
  });
}
function rehearse(stepped = false, recovery = false) {
  checkpoint.value = undefined;
  run(async () => {
    labError.value = false;
    labResult.value = undefined;
    const file = labFile.value;
    if (
      !file ||
      file.size !== 251928 ||
      !file.name.toLowerCase().endsWith(".sfu")
    ) {
      labError.value = true;
      return;
    }
    const response = await fetch(api("firmware/rehearse"), {
      method: "POST",
      headers: {
        ...(stepped || recovery
          ? { "X-DFU-Simulation": stepped ? "step" : "recovery" }
          : {}),
        "X-Steinel": "1",
        "Content-Type": "application/octet-stream",
      },
      body: file,
      signal: AbortSignal.timeout(35000),
    });
    if (!response.ok) {
      labError.value = true;
      return;
    }
    const report = await response.json();
    if (report.simulation !== true || report.install !== false) throw Error();
    if (stepped) checkpoint.value = report;
    else labResult.value = report;
  });
}
function checkFirmware(path = "firmware") {
  run(async () => {
    await request(api(path), {});
    data.value = await request(api("firmware"));
  });
}
function selectAdapter(event: Event) {
  checkFirmware(
    "firmware/adapter?address=" +
      encodeURIComponent((event.target as HTMLSelectElement).value),
  );
}
const received = ref(0);
const linked = computed(
  () => readOnly.value && projects.value[index.value]?.reference === true,
);
const dashboard = (page: number) =>
  [0, 2, 5].includes(page) || (linked.value && [3, 4, 6].includes(page));
async function snapshot(page: number) {
  const result = linked.value
    ? await request(api("areas"))
    : { devices: await request(api("devices")) };
  const when = Date.now();
  const health = page === 0 ? await request(api("health")) : undefined;
  return { ...result, health, when };
}
let refreshing = false;
let generation = 0;
async function refreshLive() {
  const page = section.value;
  if (
    !readOnly.value ||
    !dashboard(page) ||
    !projects.value.length ||
    busy.value ||
    refreshing ||
    document.hidden ||
    Date.now() - received.value < 30000
  )
    return;
  const token = generation;
  refreshing = true;
  try {
    const next = await snapshot(page);
    if (token !== generation) return;
    data.value = next;
    received.value = next.when;
    message.value = 0;
  } catch {
    if (token === generation) {
      data.value = null;
      message.value = 12;
      received.value = Date.now();
    }
  } finally {
    refreshing = false;
  }
}
let poll: number;
let discoveryPoll: number;
async function refreshProjects() {
  if (section.value === 11 || readOnly.value || busy.value || document.hidden)
    return;
  try {
    const next = await request("api/projects");
    if (!projects.value.length && next.length) load(section.value);
    else if (next.length > projects.value.length) projects.value = next;
  } catch {
    // Preserve the open view during a Supervisor restart.
  }
}
onMounted(() => {
  discoveryPoll = window.setInterval(refreshProjects, 15000);
  poll = window.setInterval(refreshLive, 1000);
});
onUnmounted(() => {
  generation++;
  window.clearInterval(poll);
  window.clearInterval(discoveryPoll);
});
function load(page: number) {
  run(async () => {
    checkpoint.value = undefined;
    labFile.value = undefined;
    labResult.value = undefined;
    labError.value = false;
    generation++;
    section.value = page;
    data.value = null;
    targets.value = [];
    history.value = [];
    config.value = { profiles: [], neighbors: [] };
    if (page === 11) return;
    projects.value = await request("api/projects");
    if (!projects.value.length) return;
    if (dashboard(page)) {
      received.value = Date.now();
      data.value = await snapshot(page);
      received.value = data.value.when;
      return;
    }
    config.value = await request(api("configuration"));
    if (page === 4) {
      history.value = await request(api("history"));
      data.value = await request(api("devices"));
      return;
    }
    if (page === 10) {
      data.value = await request(api("firmware"));
      return;
    }
    if (page === 8) {
      data.value = await request(api("catalog"));
      return;
    }
    if (page === 1) return;
    const key = (
      { 3: "groups", 6: "groups", 7: "commission", 9: "jobs" } as Record<
        number,
        string
      >
    )[page];
    if (!key) throw Error();
    const result = await request(api(key));
    if (page === 6)
      data.value = {
        scenes: result.definitions,
        schedules: await request(api("schedules")),
      };
    else if (page === 9)
      data.value = {
        job: result,
        catalog: (await request(api("properties"))).properties,
      };
    else data.value = result;
  });
}
function commission(action: string, identifier: string) {
  if (!confirm(t.value[35] + "\n" + identifier)) return;
  run(async () => {
    await request(api("commission"), { action, confirm: identifier });
    data.value = null;
    message.value = 36;
  });
}
function catalog() {
  run(async () => {
    data.value = await request(api("catalog"), {});
  });
}
function save() {
  run(async () => {
    config.value = await request(api("configuration"), config.value);
    message.value = 18;
  });
}
function restore(event: Event) {
  const input = event.target as HTMLInputElement,
    file = input.files?.[0];
  input.value = "";
  if (file && file.size < 65536 && confirm(t.value[20]))
    run(async () => {
      config.value = await request(
        api("configuration"),
        JSON.parse(await file.text()),
      );
      message.value = 18;
    });
}
function read() {
  run(async () => {
    data.value.job = await request(
      api(
        "read?address=" +
          address.value +
          "&property=" +
          Math.abs(prop.value) +
          "&standard=" +
          (prop.value < 0),
      ),
      {},
    );
  });
}
onMounted(() => load(0));
</script>
<template>
  <header>
    <img :src="logo" alt="" width="40" height="40" />
    <strong>Lichtpfad Manager</strong
    ><strong v-if="role !== 'admin'">{{ translate(lang, role) }}</strong
    ><strong v-if="readOnly">{{ liveLabel }}</strong>
    <select
      v-model="index"
      @change="load(section)"
      :disabled="busy"
      v-if="projects.length && section !== 11"
    >
      <option v-for="(p, i) in projects" :value="i">
        {{ p.project }} / {{ p.network }}
      </option>
    </select>
    <select v-model="lang">
      <option v-for="(_, l) in labels" :value="l">{{ l.toUpperCase() }}</option>
    </select>
  </header>
  <div class="layout">
    <nav>
      <button
        v-for="(name, i) in tabs"
        :class="{ active: i === section }"
        @click="load(i)"
        :disabled="busy"
      >
        {{ name }}
      </button>
    </nav>
    <main>
      <Portable
        :key="index"
        :gateway="index"
        v-if="section === 9 && !readOnly && role === 'admin'"
        :lang="lang"
      />
      <div class="line">
        <h1>{{ tabs[section] }}</h1>
        <button v-if="section !== 11" @click="load(section)" :disabled="busy">
          {{ busy ? "…" : t[10] }}
        </button>
      </div>
      <p role="status" v-if="message">{{ t[message] }}</p>
      <VendorSimulation
        v-if="section === 11 && canSimulate"
        :lang="lang"
        :request="request"
      />
      <p v-if="section !== 11 && !projects.length && !busy && !message">
        {{ t[11] }}
      </p>
      <Overview
        v-if="dashboard(section) && data"
        :devices="data.devices"
        :reference="data.reference"
        :health="data.health"
        :received="received"
        :lang="lang"
        :section="section"
        :live="readOnly"
      />
      <fieldset
        v-if="
          section !== 11 && projects.length && !(dashboard(section) && data)
        "
        :disabled="busy || readOnly || role === 'viewer'"
      >
        <Administration
          v-if="
            !readOnly &&
            ([1, 3, 6, 10].includes(section) ||
              (section === 7 && data?.mode === 'local'))
          "
          :key="index + '/' + section"
          :base="api('')"
          :page="section"
          :request="request"
          :lang="lang"
          @refresh="load(section)"
        />
        <template v-if="section === 1"
          ><article v-for="p in projects">
            {{ p.project }} / {{ p.network }}
          </article></template
        >
        <template v-if="section === 3 && !linked"
          ><h2>{{ t[21] }}</h2>
          <div class="line" v-for="(n, i) in config.neighbors">
            <select v-model="n.origin">
              <option
                v-for="g in data?.groups.filter((g: any) => g[1])"
                :value="g[1]"
              >
                {{ g[0] }}
              </option>
            </select>
            →
            <select v-model="n.target">
              <option
                v-for="g in data?.groups.filter((g: any) => g[1])"
                :value="g[1]"
              >
                {{ g[0] }}
              </option>
            </select>
            <button @click="config.neighbors.splice(i, 1)">{{ t[23] }}</button>
          </div>
          <button @click="config.neighbors.push({ origin: 0, target: 0 })">
            {{ t[24] }}
          </button>
          <button @click="save">{{ t[13] }}</button></template
        >
        <template v-if="section === 4 && !linked">
          <LampAudit
            v-if="!readOnly && data"
            :key="index"
            :labels="properties"
            :devices="data"
            :lang="lang"
            :base="api('')"
            :request="request"
          />
          <ProfileReview
            v-if="!readOnly && projects.length"
            :key="index"
            :lang="lang"
            :gateway="index"
            @changed="
              run(async () => {
                history = await request(api('history'));
              })
            "
          />
          <label v-for="d in data"
            ><input
              type="checkbox"
              v-model="targets"
              :value="d.address"
              :disabled="!d.verified || !d.selected || !d.available || !d.uuid"
            />{{ d.name }} · {{ d.address }}</label
          >
          <article>
            <select v-model="lcField">
              <template v-for="(label, i) in properties">
                <option v-if="i < 7 || i > 10" :value="i + 43">
                  {{ label }} ·
                  {{
                    i < 3
                      ? "0.01 lx"
                      : i < 6
                        ? "0–65535"
                        : i === 6
                          ? "0.5 %"
                          : "ms"
                  }}
                </option>
              </template>
            </select>
            <input type="number" min="0" v-model.number="lcValue" />
            <button
              :disabled="!targets.length"
              @click="apply(lcField, lcValue, targets)"
            >
              {{ t[28] }}
            </button>
          </article>
          <article v-for="(p, i) in config.profiles">
            <label>{{ t[14] }} <input v-model="p.name" /></label>
            <label
              >0x002B · 0.01 lx
              <input type="number" v-model.number="p.threshold"
            /></label>
            <label
              >0x003C · ms <input type="number" v-model.number="p.run_time"
            /></label>
            <button
              :disabled="!targets.length"
              @click="apply('threshold', p.threshold, targets)"
            >
              {{ t[28] }} 0x002B
            </button>
            <button
              :disabled="!targets.length"
              @click="apply('run_time', p.run_time, targets)"
            >
              {{ t[28] }} 0x003C
            </button>
            <button @click="config.profiles.splice(i, 1)">{{ t[23] }}</button>
          </article>
          <button
            @click="
              config.profiles.push({ name: '', threshold: 0, run_time: 0 })
            "
          >
            {{ t[24] }}
          </button>
          <button @click="save">{{ t[13] }}</button></template
        >
        <template v-if="section === 4 && !linked"
          ><h2>{{ t[31] }}</h2>
          <article v-for="entry in history">
            #{{ entry.id }} · {{ entry.time }} UTC · {{ entry.action }}
            <div v-for="row in entry.rows">
              {{ row.address }} · {{ row.field }} · {{ row.before }} →
              {{ row.desired }} · {{ row.state }}
              <button
                v-if="
                  !row.revision &&
                  row.state !== 'unchanged' &&
                  data?.some(
                    (d: any) =>
                      d.uuid === row.uuid && d.address === row.address,
                  )
                "
                @click="apply(row.field, row.before, [row.address])"
              >
                {{ t[30] }}
              </button>
            </div>
          </article>
        </template>
        <template v-if="section === 7 && data">
          <Roster
            v-if="data.mode === 'imported' && !readOnly"
            :key="index"
            :index="index"
            :lang="lang"
          />
          <p v-if="!data.lab">{{ translate(lang, "alphaScope") }}</p>
          <template v-else>
            <button
              v-if="data.mode === 'empty'"
              @click="commission('create', 'CREATE_LOCAL_NETWORK')"
            >
              {{ t[32] }}
            </button>
            <button
              v-if="data.pending"
              @click="commission('resume', data.pending)"
            >
              {{ t[34] }} {{ data.pending }}
            </button>
            <template v-else
              ><article v-for="candidate in data.candidates">
                {{ candidate.uuid }} · {{ candidate.rssi }} dBm
                <button @click="commission('provision', candidate.uuid)">
                  {{ t[33] }}
                </button>
              </article></template
            >
          </template>
        </template>
        <button v-if="section === 8" @click="catalog">
          connectapp.steinel.de · {{ t[10] }}
        </button>
        <template v-if="section === 10 && data">
          <div class="line">
            <strong
              >{{ lamps.length }} {{ t[2] }} ·
              {{ lamps.filter((d) => d.state === "compatible").length }}
              {{ fw[2] }} ·
              {{
                lamps.filter(
                  (d) => d.state !== "compatible" && d.state !== "current",
                ).length
              }}
              {{ fw[3] }}</strong
            >
            <button @click="checkFirmware()">{{ fw[0] }}</button>
          </div>
          <p>
            {{ fw[1] }} · {{ localTime(last?.time) }}<br />{{ fw[18] }} ·
            {{ localTime(data.updated) }}
          </p>
          <p v-if="last && (!last.catalog || !last.gateway)">{{ fw[11] }}</p>
          <article v-for="d in lamps" :key="d.address">
            <div class="line">
              <strong>{{ d.name || d.address }}</strong>{{
                d.firmware || "—"
              }}
              → {{ d.latest?.version || "—" }}
            </div>
            <p>{{ fw[reasons[d.state]] }} · {{ fw[12] }}</p>
            <details>
              <summary>
                {{ d.latest?.name || d.product }} · {{ d.company }} /
                {{ d.product }}
              </summary>
              <p>
                HW {{ d.hardware ?? "—" }} / {{ d.latest?.hardware ?? "—" }} ·
                BL {{ d.bootloader ?? "—" }} / {{ d.latest?.bootloader ?? "—" }}
              </p>
              <template v-if="d.latest">
                <p v-if="d.latest.security">{{ fw[15] }}</p>
                <p v-if="d.latest.mandatory">{{ fw[16] }}</p>
                <p v-if="d.latest.reset">{{ fw[17] }}</p>
                <p v-if="d.latest.minimum">
                  {{ fw[19] }} · {{ d.latest.minimum }}
                </p>
                <pre v-if="d.latest.notes">{{ d.latest.notes }}</pre>
              </template>
            </details>
          </article>
          <article>
            <label
              >Bluetooth
              <select :value="data.selected" @change="selectAdapter">
                <option value="">{{ fw[13] }}</option>
                <option v-for="a in data.adapters" :value="a.address">
                  {{ a.name }} · {{ a.address }} {{ a.powered ? "" : "○" }}
                </option>
              </select>
            </label>
            <p v-if="!data.adapters.length">{{ fw[14] }}</p>
            <p
              v-else-if="
                data.selected &&
                !data.adapters.some(
                  (a: any) => a.address === data.selected && a.powered,
                )
              "
            >
              {{ fw[20] }}
            </p>
            <details v-if="data.selected">
              <summary>{{ lab[7] }}</summary>
              <p v-if="!observations.length">{{ lab[8] }}</p>
              <p v-for="o in observations">
                …{{ o.suffix }} · {{ o.mode }} · {{ o.firmware || "—" }} · HW
                {{ o.hardware ?? "—" }} · BL {{ o.bootloader ?? "—" }} · ID
                {{ o.hash_id ?? "—" }} · GATT {{ o.gatt }}
              </p>
            </details>
          </article>
          <article>
            <strong>{{ lab[0] }} · Spot ONE SC 1.9.0</strong>
            <p>{{ lab[2] }}</p>
            <p>
              <a
                href="https://firmware.steinel.de/connect/XLEDspot_series/Single/app_6999_XLED_Spot_Single_1.9.0.sfu"
                target="_blank"
                rel="noreferrer"
                >{{ lab[10] }}</a
              >
            </p>
            <label
              >{{ lab[1] }}
              <input type="file" accept=".sfu" @change="choosePackage"
            /></label>
            <button :disabled="!labFile" @click="rehearse()">
              {{ lab[3] }}
            </button>
            <button :disabled="!labFile" @click="rehearse(true)">
              {{ translate(lang, "step") }}
            </button>
            <button :disabled="!labFile" @click="rehearse(false, true)">
              {{ translate(lang, "dfuRecovery") }}
            </button>
            <div v-if="checkpoint">
              <p>
                {{ translate(lang, checkpoint.state) }} ·
                {{ checkpoint.received ?? 0 }} /
                {{ checkpoint.image_bytes ?? 0 }} B
              </p>
              <progress
                v-if="checkpoint.image_bytes"
                :max="checkpoint.image_bytes"
                :value="checkpoint.received"
              />
              <template v-if="checkpoint.token">
                <button @click="step('next')">
                  {{ translate(lang, "continue") }}
                </button>
                <button
                  v-if="checkpoint.state === 'running'"
                  @click="step('interrupt')"
                >
                  {{ translate(lang, "interrupt") }}
                </button>
                <button @click="step('cancel')">
                  {{ translate(lang, "cancel") }}
                </button>
              </template>
              <p v-for="e in checkpoint.events">
                {{ translate(lang, e.state) }} · {{ e.offset }} B
              </p>
            </div>
            <p v-if="labError" role="alert">{{ lab[9] }}</p>
            <div v-if="labResult">
              <p>{{ lab[4] }} · {{ fw[12] }}</p>
              <p>
                BIN {{ labResult.image_bytes }} B · DAT
                {{ labResult.init_bytes }} B · {{ labResult.objects }}
                {{ lab[5] }} · {{ labResult.packets }} {{ lab[6] }}
              </p>
              <p v-if="labResult.reconnections">
                {{ translate(lang, "reconnections") }} ·
                {{ labResult.reconnections }} × {{ labResult.block_bytes }} B
              </p>
              <pre>CRC32 {{labResult.crc32}}<br>SHA-256 {{labResult.sha256}}</pre>
            </div>
          </article>
          <details>
            <summary>{{ t[31] }}</summary>
            <article v-for="h in data.history">
              {{ localTime(h.time) }} {{ h.catalog && h.gateway ? "" : fw[11] }}
              <p v-for="d in h.devices">
                {{ d.name || d.address }} · {{ d.firmware }} →
                {{ d.latest?.version || "—" }} · {{ fw[reasons[d.state]] }}
              </p>
            </article>
          </details>
        </template>
        <template v-else-if="section === 9">
          <a
            download="lichtpfad-profiles.json"
            :href="
              'data:application/json,' +
              encodeURIComponent(JSON.stringify(config))
            "
            >{{ t[15] }}</a
          >
          <label
            >{{ t[16] }} <input type="file" accept=".json" @change="restore"
          /></label>
          <article v-if="data">
            <label
              >{{ t[25] }}
              <input v-model.number="address" type="number" min="1" max="32767"
            /></label>
            <select v-model="prop">
              <option v-for="(label, i) in properties" :value="-(43 + i)">
                LC · {{ label }}
              </option>
              <option :value="0">0563:1003</option>
              <option v-for="p in data.catalog" :value="p.id">
                {{ p.name }}
              </option>
            </select>
            <button @click="read">{{ t[17] }}</button>
            <pre>{{ data.job }}</pre>
          </article></template
        >
        <template v-else-if="Array.isArray(data)">
          <p v-if="!data.length">{{ t[22] }}</p>
          <article v-for="d in data">
            <strong
              >{{ d.name || d.node }} · {{ d.address || d.product }}</strong
            >
            <p v-if="d.model">{{ d.model }} {{ d.firmware }}</p>
            <details>
              <summary>{{ t[26] }}</summary>
              <pre>{{ d }}</pre>
            </details>
          </article></template
        >
        <template v-else-if="data"
          ><article v-for="(v, k) in data">
            <b>{{ k }}</b>
            <pre>{{ v }}</pre>
          </article></template
        >
      </fieldset>
    </main>
  </div>
</template>
<style>
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  background: #f3f6f7;
  color: #19363d;
  font: 16px system-ui;
}
header,
.line {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
header {
  background: #12373d;
  color: white;
  padding: 18px 4%;
}
strong,
h1 {
  margin-right: auto;
}
button,
select,
input,
a {
  font: inherit;
  padding: 10px;
  border: 1px solid #c8d6db;
  border-radius: 6px;
  max-width: 100%;
  margin: 3px;
}
button,
a {
  background: #006c67;
  color: white;
  cursor: pointer;
}
button:disabled {
  opacity: 0.55;
}
.layout {
  display: grid;
  grid-template-columns: 240px 1fr;
  gap: 4%;
  padding: 2% 4%;
}
nav button {
  display: block;
  width: 100%;
  text-align: left;
  background: none;
  color: inherit;
  border: 0;
}
nav .active {
  background: #c9e8e4;
  color: #005c57;
}
main,
fieldset {
  min-width: 0;
}
fieldset {
  border: 0;
  padding: 0;
}
article {
  padding: 18px;
  background: white;
  border-radius: 10px;
  margin: 12px 0;
}
pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  margin-bottom: 0;
}
label {
  display: block;
  margin: 10px 0;
}
h1 {
  font-size: 1.55rem;
}
@media (max-width: 760px) {
  .layout {
    display: block;
  }
  nav {
    display: flex;
    overflow: auto;
  }
  nav button {
    white-space: nowrap;
  }
  h1 {
    font-size: 1.2rem;
  }
}
</style>
