<script setup lang="ts">
import Editor from "./Editor.vue";
import { computed } from "vue";
import {
  zoneReading,
  compareProfile,
  type Product,
  type Reference,
} from "./readings";
const props = defineProps<{
  reference: Reference;
  devices: Product[];
  elapsed: number;
  lang: string;
  section: number;
}>();
const t = computed(() =>
  ({
    de: "Sicherung|Helligkeitssensor der Gruppe|Bewegung|Erkannt|Keine|Unbestätigt|Bewegungsmelder|Gruppe|Lichtprofile|Hauptlicht|Grundlicht|Nachlaufzeit|Dämmerungsschwelle|Vollautomatik|Gerätewert|Gleich|Abweichung|Gerätezuordnung stimmt nicht überein.|Netz oder Sicherungsstand stimmt nicht überein.|Lichtregelung|Messwert|Helligkeit|Standardprofil|Konstantlichtregelung|Ein|Aus|Grundlichtnachlaufzeit",
    en: "Backup|Group brightness sensor|Motion|Detected|None|Unconfirmed|Motion detectors|Group|Light profiles|Main light|Basic light|Run time|Twilight threshold|Fully automatic|Device reading|Equal|Different|Device identity mismatch.|Network or backup version mismatch.|Light control|Reading|Illuminance|Default profile|Constant lighting control|On|Off|Basic light duration",
    fr: "Sauvegarde|Capteur de luminosité du groupe|Mouvement|Détecté|Aucun|Non confirmé|Détecteurs de mouvement|Groupe|Profils lumineux|Éclairage principal|Balisage|Temporisation|Seuil de luminosité|Automatique|Valeur mesurée|Identique|Différence|Appareil incompatible.|Réseau ou sauvegarde incompatible.|Régulation|Mesure|Éclairement|Profil par défaut|Éclairage constant|Activé|Désactivé|Durée du balisage",
    pl: "Kopia|Czujnik jasności grupy|Ruch|Wykryto|Brak|Niepotwierdzone|Czujniki ruchu|Grupa|Profile światła|Światło główne|Światło bazowe|Czas świecenia|Próg zmierzchu|Automatyczny|Odczyt urządzenia|Zgodne|Różnica|Niezgodność urządzeń.|Niezgodność sieci lub kopii.|Sterowanie światłem|Pomiar|Natężenie światła|Profil domyślny|Stałe oświetlenie|Wł.|Wył.|Czas światła bazowego",
  })[props.lang]!.split("|"),
);
const hex = (n: number) => n.toString(16).padStart(4, "0").toUpperCase();
const zones = computed(
  () =>
    props.reference.zones?.map((z) => ({
      ...z,
      ...zoneReading(z, props.devices, props.elapsed),
    })) ?? [],
);
const units = (v: number | null | undefined, u: string) =>
  v == null ? "—" : v.toLocaleString(props.lang) + " " + u;
</script>
<template>
  <p v-if="reference.error" role="alert">
    {{ t[reference.error === "archive" ? 18 : 17] }}
  </p>
  <Editor
    v-if="reference.editor && [3, 4, 5, 6].includes(section)"
    :model="reference.editor"
    :lang="lang"
    :reference="reference"
    :devices="devices"
    :elapsed="elapsed"
  />
  <section v-if="section === 6">
    <p v-for="s in reference.scenes">
      {{ s.name }} · {{ hex(s.number) }} · {{ s.members.map(hex).join(", ") }}
    </p>
  </section>
  <section v-else v-for="z in zones" :key="z.group" :data-zone="hex(z.group)">
    <div class="top">
      <h2>
        {{ z.name }} <small>{{ hex(z.group) }}</small>
      </h2>
      <small>{{ t[0] }} · Rev. {{ reference.revision }}</small>
    </div>
    <div v-if="section !== 4" class="roles">
      <div>
        {{ t[1]
        }}<b>{{
          z.leader ? z.leader.name + " · " + hex(z.leader.leader!) : "—"
        }}</b>
      </div>
      <div>
        {{ t[21] }} · Live<b>{{
          z.lux ? units(Number(z.lux.value), "lx") : t[5]
        }}</b>
      </div>
      <div>
        {{ t[2] }} · Live<b>{{
          z.motion == null ? t[5] : z.motion ? t[3] : t[4]
        }}</b>
      </div>
    </div>
    <div v-if="section === 3 || section === 5" class="members">
      <div v-for="m in z.members" :key="m.address">
        <b>{{ m.name }} · {{ hex(m.address) }}</b> {{ t[6] }} ·
        {{ m.motion.map(hex).join(", ") || "—" }}
        <span v-if="m.leader"> · {{ t[1] }} · {{ hex(m.leader) }}</span>
      </div>
      <p>
        {{ t[2] }} {{ z.motionGroups.map(hex).join(", ") || "—" }} · {{ t[21] }}
        {{ z.luxGroups.map(hex).join(", ") || "—" }} · {{ t[19] }}
        {{ z.controlGroups.map(hex).join(", ") || "—" }}
      </p>
    </div>
    <template v-if="section === 4 || section === 0">
      <div
        v-for="(p, i) in z.profiles.filter(
          (p) =>
            section === 4 ||
            (p.address === z.group && p.scene === z.defaultScene),
        )"
        :key="i"
        class="profile"
        :data-profile="hex(p.address)"
      >
        <b
          >{{ z.members.find((m) => m.address === p.address)?.name || t[7] }} ·
          {{ hex(p.address) }} · {{ p.name }}</b
        >
        <small
          >{{ t[0] }} · {{ p.mode === "FULL" ? t[13] : p.mode || "—" }} ·
          {{ t[9] }} {{ units(p.main, "%") }} · {{ t[10] }}
          {{ units(p.base, "%") }} · {{ t[11] }} {{ units(p.seconds, "s") }} ·
          {{ t[12] }} {{ units(p.lux, "lx") }}</small
        >
        <small v-if="section === 4"
          >{{ t[26] }} {{ units(p.baseSeconds, "s") }} · {{ t[23] }}
          {{ p.constant == null ? "—" : p.constant ? t[24] : t[25] }}</small
        >
        <div
          v-for="c in compareProfile(z, p, devices, elapsed)"
          :key="c.address + c.field"
          class="check"
          :class="{ different: c.matches === false }"
        >
          <span v-if="p.address === z.group"
            >{{ c.name }} · {{ hex(c.address) }} · </span
          >{{ t[14] }} · {{ c.field === "threshold" ? t[12] : t[11] }}
          <strong>{{
            c.actual == null
              ? t[5]
              : units(Number(c.actual), c.field === "threshold" ? "lx" : "s") +
                " · " +
                (c.matches == null ? t[5] : c.matches ? t[15] : t[16])
          }}</strong>
        </div>
      </div>
    </template>
  </section>
</template>
<style scoped>
section {
  background: #fff;
  border: 1px solid #cfe2df;
  border-left: 4px solid #007268;
  border-radius: 12px;
  padding: 17px 20px;
  margin: 12px 0;
  overflow-wrap: anywhere;
}
.top,
.roles,
.check {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
h2 {
  font-size: 1.15rem;
  margin: 0;
}
small,
.members,
.roles,
.check {
  color: #415e61;
  font-size: 0.88rem;
}
.roles,
.profile,
.members {
  border-top: 1px solid #e1ecea;
  margin-top: 12px;
  padding-top: 12px;
}
.roles b,
.members b,
.profile small {
  display: block;
  color: #19363d;
  margin-top: 4px;
}
.members b,
.check {
  margin-top: 9px;
}
.check strong {
  margin: 0;
  color: #006c67;
}
.different strong,
[role="alert"] {
  color: #963f06;
}
</style>
