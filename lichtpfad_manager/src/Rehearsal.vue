<script setup lang="ts">
import { computed } from "vue";
const props = defineProps<{
  lang: string;
  busy: boolean;
  result?: {
    revision: string;
    restored: string;
    products: {
      name: string;
      confirmed: string[];
      before: Record<string, number>;
      active: Record<string, number>;
    }[];
  };
}>();
defineEmits<{ run: [] }>();
const text = computed(() =>
  ({
    de: "ESP-Simulation|Gespeicherten Entwurf testen|Nur die ausgewählte verschlüsselte Datei wird getestet. Offene Eingaben bleiben unberücksichtigt. Keine Verbindung zu Leuchten oder Gateway.|Original blieb bei unvollständigem Import, beschädigten Daten und Abbruch vor dem Umschalten aktiv.|Nach Neustart mit verlorener Bestätigung aktiv|Original wiederhergestellt als Revision|Profilquelle|Gruppe|Gerät|Szene|Helligkeitssensor|Bewegungsmelder|Betriebsart|Hauptlicht|Grundlicht|Nachlaufzeit|Grundlichtnachlaufzeit|Dämmerungsschwelle|Konstantlicht|Vollautomatik|Halbautomatik|Ein|Aus|Produktprofile haben in der Simulation Vorrang vor Gruppenprofilen derselben Szene.",
    en: "ESP simulation|Test saved draft|Only the selected encrypted file is tested. Unsaved edits are excluded. No connection to lamps or gateway.|Original retained after incomplete upload, corruption and interruption before activation.|Active after reboot with lost acknowledgement|Original restored as revision|Profile source|Group|Device|Scene|Light sensor|Motion detector|Operating mode|Main light|Basic light|Run time|Basic duration|Twilight threshold|Constant lighting|Fully automatic|Semi-automatic|On|Off|In this simulation a product profile takes precedence over a group profile for the same scene.",
    fr: "Simulation ESP|Tester le brouillon enregistré|Seul le fichier chiffré sélectionné est testé. Les modifications non enregistrées sont exclues. Aucune connexion aux lampes ni à la passerelle.|Original conservé après transfert partiel, corruption et interruption avant activation.|Actif après redémarrage avec perte de confirmation|Original restauré à la révision|Source du profil|Groupe|Appareil|Scène|Capteur de luminosité|Détecteur de mouvement|Mode|Éclairage principal|Balisage|Temporisation|Durée du balisage|Seuil|Régulation constante|Automatique|Semi-automatique|Activé|Désactivé|Pour une même scène, le profil du produit est prioritaire dans la simulation.",
    pl: "Symulacja ESP|Testuj zapisany projekt|Test dotyczy tylko wybranego zaszyfrowanego pliku. Pomija niezapisane zmiany. Brak połączenia z lampami i bramką.|Oryginał zachowany po niepełnym przesłaniu, uszkodzeniu i przerwaniu przed aktywacją.|Aktywne po restarcie i utracie potwierdzenia|Oryginał przywrócony jako wersja|Źródło profilu|Grupa|Urządzenie|Scena|Czujnik światła|Czujnik ruchu|Tryb|Światło główne|Światło bazowe|Czas|Czas bazowy|Próg|Stałe światło|Automatyczny|Półautomatyczny|Wł.|Wył.|W symulacji profil urządzenia ma pierwszeństwo przed grupowym w tej samej scenie.",
  })[props.lang]!.split("|"),
);
const verified = computed(
  () =>
    ({
      de: "Simulierte Rücklesung bestätigt",
      en: "Simulated readback verified",
      fr: "Relecture simulée confirmée",
      pl: "Potwierdzono symulowany odczyt",
    })[props.lang],
);
const fields = {
  source: 6,
  scene: 9,
  leader: 10,
  motion: 11,
  mode: 12,
  main: 13,
  base: 14,
  seconds: 15,
  baseSeconds: 16,
  lux: 17,
  constant: 18,
};
const hex = (n: number) => n.toString(16).padStart(4, "0").toUpperCase();
function format(field: string, n: number) {
  switch (field) {
    case "source":
      return text.value[n >= 0xc000 ? 7 : 8] + " · " + hex(n);
    case "motion":
    case "leader":
      return n ? hex(n) : "—";
    case "mode":
      return text.value[19 + n];
    case "constant":
      return text.value[n ? 21 : 22];
    case "main":
    case "base":
      return n + " %";
    case "seconds":
    case "baseSeconds":
      return n + " s";
    case "lux":
      return n + " lx";
    default:
      return String(n);
  }
}
</script>
<template>
  <section class="lab" data-rehearsal>
    <h3>{{ text[0] }}</h3>
    <p>{{ text[2] }}</p>
    <button :disabled="busy" @click="$emit('run')">{{ text[1] }}</button>
    <template v-if="result">
      <p role="status">
        {{ text[3] }} {{ text[4] }} · {{ result.revision }}. {{ text[5] }}
        {{ result.restored }}.
      </p>
      <p>{{ text[23] }}</p>
      <div class="products">
        <div
          v-for="p in result.products"
          :key="p.active.address"
          :data-runtime="hex(p.active.address)"
        >
          <strong>{{ p.name }} · {{ hex(p.active.address) }}</strong>
          <dl>
            <template v-for="(label, key) in fields" :key="key">
              <dt>{{ text[label] }}</dt>
              <dd :data-field="key">
                <template v-if="p.before[key] !== p.active[key]"
                  ><s>{{ format(key, p.before[key]) }}</s> → </template
                >{{ format(key, p.active[key])
                }}<small v-if="p.confirmed.includes(key)" data-readback>{{
                  verified
                }}</small>
              </dd>
            </template>
          </dl>
        </div>
      </div>
    </template>
  </section>
</template>
<style scoped>
.lab {
  margin: 1rem 0;
  padding: 1rem;
  background: #edf7f5;
  border: 1px solid #aad7ce;
  border-radius: 12px;
}
h3 {
  margin: 0;
}
.products {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr));
  gap: 1rem;
}
.products > div {
  background: white;
  border-radius: 10px;
  padding: 0.9rem;
}
dl {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.45rem;
  font-size: 0.9rem;
}
dd {
  margin: 0;
  text-align: right;
  font-weight: 600;
}
small {
  display: block;
  color: #006359;
}
s {
  font-weight: 400;
  color: #715132;
}
</style>
