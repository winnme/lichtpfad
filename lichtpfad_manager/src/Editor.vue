<script setup lang="ts">
import { translate } from "./managerText";
import { computed, ref, watch } from "vue";
import { compareProfile, type Product, type Reference } from "./readings";
import type { Model, Field, Value } from "./readings";
const props = defineProps<{
  model: Model;
  differences?: { count: number; fields: { field: Field; after: Value }[] };
  lang: string;
  offline?: boolean;
  busy?: boolean;
  reference?: Reference;
  devices?: Product[];
  elapsed?: number;
}>();
const emit = defineEmits<{ save: [patch: string]; current: [] }>();
const t = computed(() =>
  ({
    de: "Konfiguration simulieren|Bereich|Gerät|Szene|Lichtprofil|Gruppe|Name|Betriebsart|Hauptlicht (%)|Grundlicht (%)|Nachlaufzeit (s)|Grundlichtnachlaufzeit (s)|Dämmerungsschwelle (lx)|Konstantlichtregelung|Helligkeitssensor der Gruppe|Bewegungsmelder|Vollautomatik|Halbautomatik|Ein|Aus|Änderungen|Zurücksetzen|Entwurf herunterladen|Entwurf laden|Verschlüsselte Kopie erstellen|Nur Simulation. Geräte und Cloud bleiben unverändert.|Datei, Revision oder Werte passen nicht.|Zugeordnete Geräte|Original und neue Revision werden lokal verschlüsselt gesichert. Fortfahren?|Entwurf enthält Namen und Einstellungen im Klartext.|Unbestätigt|Rückgängig|Wiederholen",
    en: "Simulate configuration|Area|Device|Scene|Light profile|Group|Name|Operating mode|Main light (%)|Basic light (%)|Run time (s)|Basic duration (s)|Twilight threshold (lx)|Constant lighting control|Group brightness sensor|Motion detector|Fully automatic|Semi-automatic|On|Off|Changes|Reset|Download draft|Load draft|Create encrypted copy|Simulation only. Devices and cloud stay unchanged.|File, revision or values do not match.|Assigned devices|Save encrypted copies of the original and new revision locally?|Draft contains names and settings in plain text.|Unconfirmed|Undo|Redo",
    fr: "Simuler la configuration|Zone|Appareil|Scène|Profil lumineux|Groupe|Nom|Mode|Éclairage principal (%)|Balisage (%)|Temporisation (s)|Durée du balisage (s)|Seuil (lx)|Régulation constante|Capteur de luminosité du groupe|Détecteur de mouvement|Automatique|Semi-automatique|Activé|Désactivé|Modifications|Réinitialiser|Télécharger le brouillon|Charger le brouillon|Créer une copie chiffrée|Simulation sans modification des appareils ni du cloud.|Fichier, révision ou valeurs incompatibles.|Appareils associés|Enregistrer localement les deux versions chiffrées ?|Noms et réglages en clair dans le brouillon.|Non confirmé|Annuler|Rétablir",
    pl: "Symulacja konfiguracji|Obszar|Urządzenie|Scena|Profil światła|Grupa|Nazwa|Tryb|Światło główne (%)|Światło bazowe (%)|Czas (s)|Czas bazowy (s)|Próg (lx)|Regulacja stała|Czujnik jasności grupy|Czujnik ruchu|Automatyczny|Półautomatyczny|Wł.|Wył.|Zmiany|Resetuj|Pobierz projekt|Wczytaj projekt|Utwórz zaszyfrowaną kopię|Symulacja bez zmian urządzeń i chmury.|Niezgodny plik, wersja lub wartości.|Przypisane urządzenia|Zapisać obie zaszyfrowane wersje lokalnie?|Nazwy i ustawienia w projekcie są jawne.|Niepotwierdzone|Cofnij|Ponów",
  })[props.lang]!.split("|"),
);
const copyLabels = computed(() =>
  ({
    de: "Unterschiede zum Original|Geänderte Datenfelder|Aktuellen Entwurf als JSON herunterladen (enthält Schlüssel)",
    en: "Differences from original|Changed data fields|Download current draft as JSON (contains keys)",
    fr: "Différences avec l’original|Champs modifiés|Télécharger le brouillon JSON (contient des clés)",
    pl: "Różnice względem oryginału|Zmienione pola|Pobierz projekt JSON (zawiera klucze)",
  })[props.lang]!.split("|"),
);
const keys =
  "area device scene profile group name mode main base seconds baseSeconds lux constant leader motion".split(
    " ",
  );
const extra =
  "mainLightImpulse mainLightBacklight dimModeDynamic softStart softEnd operationTime startOperationTime endOperationTime savingMode startSavingMode endSavingMode dimThresholdMaxLuxLevel dimMinLightLevel dimMaxLightLevel minLightLevel maxLightLevel disableOnLightLevel regulatorAccuracy constantLightingControlHysteresis neighborLevel neighborBacklight".split(
    " ",
  );
const advanced = computed(() =>
  ({
    de: "Impuls|Hintergrundlicht|Dynamisches Dimmen|Softstart|Softende|Betriebszeit|Betrieb ab|Betrieb bis|Sparzeit|Sparen ab|Sparen bis|Obere Dimmschwelle (lx)|Dimmminimum (%)|Dimmmaximum (%)|Mindestlicht (%)|Maximallicht (%)|Einschaltpegel deaktivieren|Reglergenauigkeit|Hysterese|Nachbarlicht (%)|Nachbar-Hintergrundlicht|Erweiterte Einstellungen",
    en: "Impulse|Backlight|Dynamic dimming|Soft start|Soft end|Operating hours|Operation start|Operation end|Saving hours|Saving start|Saving end|Upper dimming threshold (lx)|Minimum dimming (%)|Maximum dimming (%)|Minimum light (%)|Maximum light (%)|Disable switch-on level|Regulator accuracy|Hysteresis|Neighbor light (%)|Neighbor backlight|Advanced settings",
    fr: "Impulsion|Rétroéclairage|Variation dynamique|Allumage progressif|Extinction progressive|Fonctionnement|Début de fonctionnement|Fin de fonctionnement|Économie|Début économie|Fin économie|Seuil supérieur (lx)|Variation min. (%)|Variation max. (%)|Éclairage min. (%)|Éclairage max. (%)|Désactiver le niveau initial|Précision|Hystérésis|Éclairage voisin (%)|Rétroéclairage voisin|Réglages avancés",
    pl: "Impuls|Podświetlenie|Ściemnianie dynamiczne|Łagodny start|Łagodne wyłączenie|Czas pracy|Praca od|Praca do|Oszczędzanie|Oszczędzanie od|Oszczędzanie do|Górny próg (lx)|Ściemnianie min. (%)|Ściemnianie maks. (%)|Światło min. (%)|Światło maks. (%)|Wyłącz poziom początkowy|Dokładność|Histereza|Oświetlenie sąsiednie (%)|Podświetlenie sąsiednie|Ustawienia zaawansowane",
  })[props.lang]!.split("|"),
);
const title = (key: string) =>
  ["neighbor", "independent"].includes(key)
    ? translate(props.lang, key)
    : keys.includes(key)
      ? t.value[keys.indexOf(key) + 1]
      : (advanced.value[extra.indexOf(key)] ?? key);
const hex = (n: number) => n.toString(16).padStart(4, "0").toUpperCase();
function show(f: Field, v: Value) {
  if (f.field === "leader")
    return f.choices?.[Number(v)] + " · " + hex(Number(v));
  if (f.field === "mode") return t.value[v === "FULL" ? 16 : 17];
  return typeof v === "boolean" ? t.value[v ? 18 : 19] : v;
}
const expanded = ref(false);
const base = () => props.model.fields.map((f) => f.value);
const values = ref<Value[]>(base()),
  past = ref<Value[][]>([]),
  future = ref<Value[][]>([]),
  error = ref(false);
watch(
  () => [props.model.source, props.model.revision].join("/"),
  () => {
    values.value = base();
    past.value = [];
    future.value = [];
    error.value = false;
  },
);
function update(next: Value[]) {
  past.value = [...past.value.slice(-49), values.value];
  future.value = [];
  values.value = next;
  error.value = false;
}
function edit(index: number, v: Value) {
  const next = values.value.slice();
  next[index] = v;
  update(next);
}
function editTime(index: number, v: string) {
  edit(index, v.length === 5 ? v + ":00" : v);
}
function valid(f: Field, v: Value) {
  if (f.clock)
    return (
      typeof v === "string" && /^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$/.test(v)
    );
  if (f.options) return f.options.includes(v);
  if (f.maximum !== undefined)
    return (
      typeof v === "number" && Number.isInteger(v) && v >= 0 && v <= f.maximum
    );
  return (
    typeof v === "string" &&
    v.trim() === v &&
    v.length > 0 &&
    new TextEncoder().encode(v).length <= 64 &&
    !/[\p{C}]/u.test(v)
  );
}
const groups = computed(() => {
  const result: { field: Field; rows: { f: Field; i: number }[] }[] = [];
  props.model.fields.forEach((f, i) => {
    if (
      f.field === "name" ||
      f.kind !== "profile" ||
      f.advanced !== result.at(-1)?.field.advanced
    )
      result.push({ field: f, rows: [] });
    result.at(-1)!.rows.push({ f, i });
  });
  return result;
});
const changes = computed(() =>
  props.model.fields.flatMap((f, index) =>
    values.value[index] === f.value
      ? []
      : [{ index, before: f.value, after: values.value[index] }],
  ),
);
function limitsValid(rows: { f: Field; i: number }[]) {
  const get = (name: string) => {
    const entry = rows.find(({ f }) => f.field === name);
    return entry && values.value[entry.i];
  };
  const validRange = (min: string, max: string) =>
    get(min) == null ||
    get(max) == null ||
    Number(get(min)) <= Number(get(max));
  return (
    validRange("minLightLevel", "maxLightLevel") &&
    validRange("dimMinLightLevel", "dimMaxLightLevel") &&
    (!get("operationTime") ||
      get("startOperationTime") !== get("endOperationTime")) &&
    (!get("savingMode") || get("startSavingMode") !== get("endSavingMode"))
  );
}
const ready = computed(
  () =>
    changes.value.length > 0 &&
    groups.value.every(
      ({ field, rows }) =>
        field.advanced == null ||
        !rows.some(({ f, i }) => values.value[i] !== f.value) ||
        limitsValid(rows),
    ) &&
    changes.value.every((c) => valid(props.model.fields[c.index], c.after)),
);
const patch = computed(() =>
  JSON.stringify({
    revision: props.model.revision,
    source: props.model.source,
    changes: changes.value,
  }),
);
function download() {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([patch.value], { type: "application/json" }),
  );
  link.download = "lichtpfad-draft.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
async function load(input: HTMLInputElement) {
  const file = input.files?.[0];
  input.value = "";
  if (!file) return;
  try {
    if (file.size > 131072) throw Error();
    const p = JSON.parse(await file.text());
    if (
      p.source !== props.model.source ||
      p.revision !== props.model.revision ||
      !Array.isArray(p.changes) ||
      !p.changes.length
    )
      throw Error();
    const next = base(),
      seen = new Set();
    for (const { index, before, after } of p.changes) {
      const f = props.model.fields[index];
      if (
        !Number.isInteger(index) ||
        !f ||
        seen.has(index) ||
        f.value !== before ||
        before === after ||
        !valid(f, after)
      )
        throw Error();
      next[index] = after;
      seen.add(index);
    }
    update(next);
  } catch {
    error.value = true;
  }
}
function save() {
  if (ready.value && confirm(t.value[28])) emit("save", patch.value);
}
function actual(f: Field) {
  if (!props.reference || !["lux", "seconds"].includes(f.field)) return;
  const readings = props.reference.zones
    ?.flatMap((z) =>
      z.profiles
        .filter((p) => f.targets?.includes(p.address) && p.scene === f.scene)
        .flatMap((p) =>
          compareProfile(z, p, props.devices ?? [], props.elapsed ?? 0),
        ),
    )
    .filter((r) => r.field === (f.field === "lux" ? "threshold" : "run_time"));
  return readings?.length === 1
    ? (readings[0].actual ?? t.value[30])
    : undefined;
}
</script>
<template>
  <details class="editor" v-if="differences" data-differences>
    <summary>
      {{ copyLabels[0] }} · {{ copyLabels[1] }} {{ differences.count }}
    </summary>
    <p v-for="c in differences.fields">
      {{ c.field.label }} · {{ title(c.field.field) }} ·
      {{ show(c.field, c.field.value) }} → {{ show(c.field, c.after) }}
    </p>
    <button :disabled="busy" @click="emit('current')">
      {{ copyLabels[2] }}
    </button>
  </details>
  <details class="editor" data-editor>
    <summary>
      {{ t[0] }} · Rev. {{ model.revision }} · {{ changes.length }}
    </summary>
    <p>{{ t[25] }}</p>
    <fieldset data-simulation :disabled="busy">
      <label v-if="model.fields.some((f) => f.advanced != null)"
        ><input
          style="width: auto"
          type="checkbox"
          data-advanced
          v-model="expanded"
        />
        {{ advanced.at(-1) }}</label
      >
      <div
        v-for="({ field, rows }, n) in groups"
        :key="n"
        class="block"
        v-show="expanded || field.advanced == null"
      >
        <b
          >{{ field.advanced != null ? advanced.at(-1) : title(field.kind) }} ·
          {{ field.label }}</b
        >
        <small v-if="field.affected?.length"
          >{{ t[27] }} · {{ field.affected.map(hex).join(", ") }}</small
        >
        <div class="fields">
          <label
            v-for="{ f, i } in rows"
            :key="i"
            :class="{ changed: values[i] !== f.value }"
          >
            {{ title(f.field) }}
            <select
              v-if="f.options"
              :data-edit="f.field"
              :value="String(values[i])"
              @change="
                edit(
                  i,
                  f.options[($event.target as HTMLSelectElement).selectedIndex],
                )
              "
            >
              <option v-for="o in f.options" :value="String(o)">
                {{ show(f, o) }}
              </option>
            </select>
            <input
              v-else-if="f.clock"
              type="time"
              step="1"
              :data-edit="f.field"
              :value="values[i]"
              @input="editTime(i, ($event.target as HTMLInputElement).value)"
            />
            <input
              v-else-if="f.maximum != null"
              :data-edit="f.field"
              type="number"
              min="0"
              :max="f.maximum"
              :value="values[i]"
              @input="
                edit(i, ($event.target as HTMLInputElement).valueAsNumber)
              "
            />
            <input
              v-else
              :data-edit="f.field"
              :value="values[i]"
              @input="edit(i, ($event.target as HTMLInputElement).value)"
            />
            <small v-if="actual(f) != null">Live · {{ actual(f) }}</small>
          </label>
        </div>
      </div>
      <div class="review">
        <b>{{ t[20] }} · {{ changes.length }}</b>
        <p v-for="c in changes" :key="c.index" data-change>
          {{ model.fields[c.index].label }} ·
          {{ title(model.fields[c.index].field) }} ·
          {{ show(model.fields[c.index], c.before) }} →
          {{ show(model.fields[c.index], c.after) }}
        </p>
        <p role="alert" v-if="error || (changes.length && !ready)">
          {{ t[26] }}
        </p>
        <button
          :disabled="!past.length"
          @click="
            future.push(values);
            values = past.pop()!;
          "
        >
          {{ t[31] }}
        </button>
        <button
          :disabled="!future.length"
          @click="
            past.push(values);
            values = future.pop()!;
          "
        >
          {{ t[32] }}
        </button>
        <button :disabled="!changes.length" @click="update(base())">
          {{ t[21] }}
        </button>
        <p>{{ t[29] }}</p>
        <label
          >{{ t[23]
          }}<input
            type="file"
            accept=".json"
            data-load
            @change="load($event.target as HTMLInputElement)"
        /></label>
        <button :disabled="!ready" data-download @click="download">
          {{ t[22] }}
        </button>
        <button v-if="offline" :disabled="!ready" data-save @click="save">
          {{ t[24] }}
        </button>
      </div>
    </fieldset>
  </details>
</template>
<style scoped>
.editor {
  margin: 1rem 0;
  background: white;
  border: 1px solid #b5d7cf;
  border-radius: 12px;
  padding: 1rem;
  overflow-wrap: anywhere;
}
summary {
  font-weight: 700;
  color: #006359;
  cursor: pointer;
}
fieldset {
  border: 0;
  padding: 0;
  min-width: 0;
  margin: 0;
}
.block {
  padding: 1rem 0;
  border-top: 1px solid #cededb;
}
.fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 205px), 1fr));
  gap: 0.8rem;
  margin-top: 0.7rem;
}
small,
label {
  display: block;
  font-size: 0.88rem;
}
.changed {
  color: #8f4700;
  font-weight: 650;
}
input,
select {
  width: 100%;
  margin: 0.25rem 0;
  max-width: 100%;
  box-sizing: border-box;
}
.review {
  padding: 1rem;
  background: #edf6f4;
  border-radius: 10px;
}
button {
  margin: 0.25rem;
}
[role="alert"] {
  color: #a12718;
}
</style>
