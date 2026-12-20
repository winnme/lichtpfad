<script setup lang="ts">
import AreaView from "./AreaView.vue";
import type { Reference } from "./readings";
import { computed, onMounted, onUnmounted, ref } from "vue";
import { sensor, setting, type Product, type Reading } from "./readings";
const props = defineProps<{
  lang: string;
  section: number;
  devices: Product[];
  health?: Record<string, number>;
  received: number;
  live: boolean;
  reference?: Reference;
}>();
const labels: Record<string, string> = {
  de: "Erreichbar|Offline|Nicht geprüft|Nicht ausgewählt|Licht an|Licht aus|Licht unbekannt|Helligkeit|Bewegung|Dämmerungsschwelle|Nachlaufzeit|Erkannt|Keine|Veraltet|Unbekannt|Ausstehend|Details|Laufzeit|Freier Speicher|Zeitüberschreitungen|Aktualisiert|Alle 30 Sekunden|Keine Messwerte|Keine Produkte ausgewählt|Signal|Messalter|Produkt|Weitere Geräte|Stand prüfen",
  en: "Reachable|Offline|Unverified|Not selected|Light on|Light off|Light unknown|Illuminance|Motion|Twilight threshold|Run time|Detected|None|Stale|Unknown|Pending|Details|Uptime|Free memory|Timeouts|Updated|Every 30 seconds|No readings|No products selected|Signal|Reading age|Product|Other devices|Refresh needed",
  fr: "Joignable|Hors ligne|Non vérifié|Non sélectionné|Allumé|Éteint|État inconnu|Éclairement|Mouvement|Seuil de luminosité|Temporisation|Détecté|Aucun|Périmé|Inconnu|En attente|Détails|Durée de fonctionnement|Mémoire libre|Délais dépassés|Actualisé|Toutes les 30 secondes|Aucune mesure|Aucun produit sélectionné|Signal|Âge de la mesure|Produit|Autres appareils|Actualiser",
  pl: "Dostępny|Offline|Niezweryfikowany|Niewybrany|Światło włączone|Światło wyłączone|Stan nieznany|Natężenie światła|Ruch|Próg zmierzchu|Czas świecenia|Wykryto|Brak|Nieaktualne|Nieznane|Oczekiwanie|Szczegóły|Czas pracy|Wolna pamięć|Przekroczenia czasu|Aktualizacja|Co 30 sekund|Brak pomiarów|Nie wybrano produktów|Sygnał|Wiek odczytu|Produkt|Inne urządzenia|Odśwież",
};
const t = computed(() => labels[props.lang].split("|"));
const now = ref(Date.now());
let timer: number;
onMounted(() => {
  timer = window.setInterval(() => (now.value = Date.now()), 1000);
});
onUnmounted(() => window.clearInterval(timer));
const elapsed = computed(() => Math.max(0, now.value - props.received));
const fmt = computed(
  () => new Intl.NumberFormat(props.lang, { maximumFractionDigits: 3 }),
);
const time = computed(() =>
  new Date(props.received).toLocaleTimeString(props.lang),
);
const hex = (n: number) => n.toString(16).padStart(4, "0").toUpperCase();
function duration(ms: number) {
  const s = Math.floor(ms / 1000);
  return s < 60
    ? s + " s"
    : s < 3600
      ? Math.floor(s / 60) + " min " + (s % 60) + " s"
      : Math.floor(s / 3600) + " h " + Math.floor((s % 3600) / 60) + " min";
}
const selected = computed(() => props.devices.filter((d) => d.selected));
const others = computed(() => props.devices.filter((d) => !d.selected));
function status(d: Product) {
  if (!d.available) return 1;
  if (!d.verified) return 2;
  return elapsed.value < Math.min(d.stale_after_ms || 180000, 180000) ? 0 : 28;
}
function rows(d: Product): Reading[] {
  const sensors = d.sensors.map((s) => sensor(d, s, elapsed.value));
  if (props.section === 5) return sensors;
  return [
    ...sensors.filter((s) => s.kind !== "other"),
    setting(d, "threshold", elapsed.value),
    setting(d, "run_time", elapsed.value),
  ];
}
function title(r: Reading) {
  return r.kind === "other"
    ? "0x" + hex(r.property!)
    : t.value[{ lux: 7, motion: 8, threshold: 9, run_time: 10 }[r.kind]];
}
function ageLabel(r: Reading) {
  const age = r.age == null ? "" : duration(r.age);
  if (r.state === "fresh") return age;
  const label =
    t.value[{ stale: 13, unknown: 14, pending: 15, unverified: 2 }[r.state]];
  return age ? label + " · " + age : label;
}
function display(r: Reading) {
  if (
    r.state === "unverified" ||
    r.state === "unknown" ||
    r.state === "pending" ||
    r.value === undefined
  )
    return "—";
  if (typeof r.value === "boolean") return t.value[r.value ? 11 : 12];
  return fmt.value.format(r.value) + (r.kind === "run_time" ? " s" : " lx");
}
</script>
<template>
  <div class="summary">
    <span
      >{{ t[20] }} {{ time }}
      <template v-if="live">· {{ t[21] }}</template></span
    >
    <strong
      >{{ t[0] }} · {{ selected.filter((d) => status(d) === 0).length }} /
      {{ selected.length }}</strong
    >
  </div>
  <div v-if="health" class="health">
    <div v-if="health.uptimeMs != null">
      {{ t[17] }} <b>{{ duration(health.uptimeMs) }}</b>
    </div>
    <div v-if="health.heap != null">
      {{ t[18] }} <b>{{ fmt.format(Math.round(health.heap / 1024)) }} KiB</b>
    </div>
    <div>
      {{ t[19] }} <b>{{ health.timeouts ?? "—" }}</b>
    </div>
  </div>
  <AreaView
    v-if="reference"
    :reference="reference"
    :devices="devices"
    :elapsed="elapsed"
    :lang="lang"
    :section="section"
  />
  <p v-if="!selected.length">{{ t[23] }}</p>
  <div v-if="section !== 3 && section !== 4" class="products">
    <article
      v-for="d in selected"
      :key="d.address"
      :data-product="hex(d.address)"
    >
      <div class="heading">
        <h2>
          {{ d.name || t[26] }} <small>{{ hex(d.address) }}</small>
        </h2>
        <span class="badge" :class="{ ok: status(d) === 0 }">{{
          t[status(d)]
        }}</span>
      </div>
      <div class="summary">
        <span>{{
          t[
            status(d) !== 0 || d.pending_controls
              ? 6
              : d.output === 1
                ? 4
                : d.output === 0
                  ? 5
                  : 6
          ]
        }}</span>
        <span v-if="d.read_health?.rssi.length"
          >{{ t[24] }} · {{ d.read_health.rssi.at(-1) }} dBm</span
        >
      </div>
      <dl>
        <div
          v-for="r in rows(d)"
          :key="r.kind + '-' + r.address + '-' + r.property"
          :data-state="r.state"
        >
          <dt>
            {{ title(r) }}
            <small v-if="r.property != null">{{ hex(r.address) }}</small>
          </dt>
          <dd>
            <b>{{ display(r) }}</b>
            <small :title="t[25]">{{ ageLabel(r) }}</small>
          </dd>
        </div>
      </dl>
      <p v-if="section === 5 && !d.sensors.length">{{ t[22] }}</p>
      <details>
        <summary>{{ t[16] }}</summary>
        <pre>{{ section === 5 ? d.sensors : d }}</pre>
      </details>
    </article>
  </div>
  <details v-if="section === 2 && others.length">
    <summary>{{ t[27] }} ({{ others.length }})</summary>
    <article v-for="d in others" :key="d.address">
      {{ d.name || t[26] }} · {{ hex(d.address) }} · {{ t[3] }}
      <pre>{{ d }}</pre>
    </article>
  </details>
  <details v-if="health">
    <summary>Gateway · {{ t[16] }}</summary>
    <pre>{{ health }}</pre>
  </details>
</template>
<style scoped>
.summary,
.heading,
.health,
dl div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.summary {
  font-size: 0.875rem;
  color: #43616a;
  margin: 0.6rem 0;
}
.summary strong {
  margin: 0;
}
.health {
  background: #143f44;
  color: white;
  padding: 16px 20px;
  border-radius: 12px;
  margin: 18px 0;
  font-size: 0.875rem;
}
.health b {
  display: block;
  font-size: 1.15rem;
  margin-top: 3px;
}
.products {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 315px), 1fr));
  gap: 16px;
  margin: 1rem 0;
}
.products article {
  margin: 0;
  min-width: 0;
  border: 1px solid #dfe9ea;
  overflow-wrap: anywhere;
}
h2 {
  font-size: 1.1rem;
  margin: 0;
}
small {
  font-size: 0.8rem;
  color: #52686c;
  font-weight: 400;
}
.badge {
  color: #804400;
  background: #fff2d6;
  padding: 4px 9px;
  border-radius: 14px;
  font-size: 0.8rem;
  font-weight: 600;
}
.ok {
  color: #006454;
  background: #d6f4ea;
}
dl div {
  border-top: 1px solid #e3ebec;
  padding: 10px 0;
}
dt {
  font-size: 0.91rem;
}
dd {
  margin: 0 0 0 auto;
  text-align: right;
}
dd small {
  display: block;
}
[data-state="stale"] dd,
[data-state="stale"] dd small {
  color: #94510e;
}
[data-state="stale"] b {
  font-weight: 400;
}
summary {
  cursor: pointer;
  color: #006c67;
  font-size: 0.9rem;
}
</style>
