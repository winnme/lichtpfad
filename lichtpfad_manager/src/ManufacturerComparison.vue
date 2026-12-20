<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  compareManufacturer,
  comparisonSections,
  type FieldComparison,
} from "./manufacturerComparison";
const props = defineProps<{ lang: string; file: File }>();
const labels = computed(() =>
  (
    ({
      de: "Herstellerprofile vergleichen|Zuerst den aktuellen JSON-Export aus der Cloud oder von der Festplatte laden. Hier die frühere JSON-Datei auswählen. Der Vergleich bleibt im Browser. Profilwerte sind keine Messwerte.|Früherer Export|Adresse|Szene|Feld|Vorher|Aktuell|Status|Neu|Fehlt|Geändert|Unverändert|Unveränderte Felder anzeigen|Bitte zwei vollständige JSON-Dateien mit demselben Netz, denselben Geräten und eindeutigen Profilzuordnungen wählen.|Vergleich schließen|Ja|Nein|Geprüfte Felder",
      en: "Compare manufacturer profiles|Load the current JSON export from the cloud or disk first. Choose the earlier JSON file here. Comparison stays in this browser. Profile values are not measurements.|Earlier export|Address|Scene|Field|Earlier|Current|Status|Added|Missing|Changed|Unchanged|Show unchanged fields|Choose two complete JSON files for the same network and devices with matching, unique profile assignments.|Close comparison|Yes|No|Fields checked",
      fr: "Comparer les profils du fabricant|Chargez le JSON actuel depuis le cloud ou le disque, puis choisissez le précédent ici. La comparaison reste dans le navigateur. Les profils ne sont pas des mesures.|Ancien export|Adresse|Scène|Champ|Avant|Actuel|État|Ajouté|Absent|Modifié|Identique|Afficher les champs identiques|Choisissez deux JSON complets avec le même réseau, les mêmes appareils et des profils attribués sans ambiguïté.|Fermer la comparaison|Oui|Non|Champs vérifiés",
      pl: "Porównaj profile producenta|Najpierw wczytaj bieżący JSON z chmury lub dysku, a tutaj wybierz poprzedni plik. Porównanie pozostaje w przeglądarce. Profile nie są pomiarami.|Poprzedni eksport|Adres|Scena|Pole|Poprzednio|Obecnie|Stan|Nowe|Brak|Zmienione|Bez zmian|Pokaż pola bez zmian|Wybierz dwa pełne pliki JSON z tą samą siecią i urządzeniami oraz jednoznacznymi profilami.|Zamknij porównanie|Tak|Nie|Porównywane pola",
    })[props.lang] ?? ""
  ).split("|"),
);
const states = ["added", "removed", "changed", "same"] as const;
const rows = ref<FieldComparison[]>([]);
const showAll = ref(false),
  failed = ref(false),
  busy = ref(false);
let revision = 0;
function reset() {
  revision++;
  rows.value = [];
  failed.value = busy.value = showAll.value = false;
}
watch(() => props.file, reset, { flush: "sync" });
async function load(event: Event) {
  const input = event.target as HTMLInputElement;
  const previous = input.files?.[0];
  input.value = "";
  reset();
  if (!previous) return;
  const token = revision;
  busy.value = true;
  try {
    const current = props.file;
    if ([previous, current].some((f) => f.size > 16 * 1024 * 1024))
      throw Error();
    const [a, b] = await Promise.all([previous.text(), current.text()]);
    if (token === revision) rows.value = compareManufacturer(a, b);
  } catch {
    if (token === revision) failed.value = true;
  } finally {
    if (token === revision) busy.value = false;
  }
}
function display(value?: number | boolean) {
  return typeof value === "boolean"
    ? labels.value[value ? 16 : 17]
    : (value ?? "—");
}
</script>
<template>
  <details @toggle="!($event.target as HTMLDetailsElement).open && reset()">
    <summary>{{ labels[0] }}</summary>
    <p>{{ labels[1] }}</p>
    <details>
      <summary>
        {{ labels[18] }} ({{ Object.values(comparisonSections).flat().length }})
      </summary>
      <dl>
        <template v-for="(fields, name) in comparisonSections" :key="name"
          ><dt>{{ name }}</dt>
          <dd>{{ fields.join(", ") }}</dd></template
        >
      </dl>
    </details>
    <label
      >{{ labels[2] }}
      <input type="file" accept=".json" :disabled="busy" @change="load"
    /></label>
    <p v-if="failed" role="alert">{{ labels[14] }}</p>
    <template v-if="rows.length">
      <p role="status">
        <span v-for="(state, i) in states" :key="state"
          >{{ labels[9 + i] }}
          {{ rows.filter((r) => r.state === state).length }}
        </span>
      </p>
      <label><input type="checkbox" v-model="showAll" />{{ labels[13] }}</label>
      <button type="button" @click="reset">{{ labels[15] }}</button>
      <div class="comparison">
        <table>
          <thead>
            <tr>
              <th v-for="title in labels.slice(3, 9)" :key="title">
                {{ title }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="r in rows.filter((r) => showAll || r.state !== 'same')"
              :key="[r.address, r.scene, r.field].join('/')"
            >
              <td>
                {{ r.address.toString(16).padStart(4, "0").toUpperCase() }}
              </td>
              <td>{{ r.scene }}</td>
              <td>{{ r.field }}</td>
              <td>{{ display(r.before) }}</td>
              <td>{{ display(r.current) }}</td>
              <td>{{ labels[9 + states.indexOf(r.state)] }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </details>
</template>
<style scoped>
dd {
  margin: 0.25rem 0 1rem;
  overflow-wrap: anywhere;
}
.comparison {
  overflow: auto;
  max-height: 24rem;
}
th,
td {
  text-align: left;
  padding: 0.4rem;
}
span {
  margin-right: 0.5rem;
}
</style>
