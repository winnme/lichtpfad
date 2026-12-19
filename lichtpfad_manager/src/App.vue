<script setup lang="ts">
import logo from "./lichtpfad.svg";
import { ref, computed, onMounted } from "vue";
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
const projects = ref<{ project: string; network: string }[]>([]),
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
function load(page: number) {
  run(async () => {
    section.value = page;
    data.value = null;
    targets.value = [];
    history.value = [];
    config.value = { profiles: [], neighbors: [] };
    projects.value = await request("api/projects");
    if (!projects.value.length) return;
    config.value = await request(api("configuration"));
    if (page === 4) {
      history.value = await request(api("history"));
      data.value = await request(api("devices"));
      return;
    }
    if (page === 8) {
      data.value = await request(api("catalog"));
      return;
    }
    if (page === 1) return;
    const key = [
      "health",
      "",
      "devices",
      "groups",
      "",
      "devices",
      "groups",
      "commission",
      "devices",
      "jobs",
    ][page];
    const result = await request(api(key));
    if (page === 6)
      data.value = {
        scenes: result.definitions,
        schedules: await request(api("schedules")),
      };
    else if (page === 5)
      data.value = result.flatMap((d: any) =>
        d.sensors.map((s: any) => ({ ...s, node: d.name })),
      );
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
    <strong>Lichtpfad Manager</strong>
    <select
      v-model="index"
      @change="load(section)"
      :disabled="busy"
      v-if="projects.length"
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
        v-for="(name, i) in t.slice(0, 10)"
        :class="{ active: i === section }"
        @click="load(i)"
        :disabled="busy"
      >
        {{ name }}
      </button>
    </nav>
    <main>
      <div class="line">
        <h1>{{ t[section] }}</h1>
        <button @click="load(section)" :disabled="busy">
          {{ busy ? "…" : t[10] }}
        </button>
      </div>
      <p role="status" v-if="message">{{ t[message] }}</p>
      <p v-if="!projects.length && !busy && !message">{{ t[11] }}</p>
      <fieldset v-if="projects.length" :disabled="busy">
        <template v-if="section === 1"
          ><article v-for="p in projects">
            {{ p.project }} / {{ p.network }}
          </article></template
        >
        <template v-if="section === 3"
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
        <template v-if="section === 4">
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
        <template v-if="section === 4"
          ><h2>{{ t[31] }}</h2>
          <article v-for="entry in history">
            {{ entry.time }} UTC · {{ entry.action }}
            <div v-for="row in entry.rows">
              {{ row.address }} · {{ row.field }} · {{ row.before }} →
              {{ row.desired }} · {{ row.state }}
              <button
                v-if="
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
          <p v-if="data.mode === 'imported'">{{ t[19] }}</p>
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
        <button v-if="section === 8" @click="catalog">
          connectapp.steinel.de · {{ t[10] }}
        </button>
        <template v-if="section === 9">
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
