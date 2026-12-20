<script setup lang="ts">
import ManufacturerComparison from "./ManufacturerComparison.vue";
import Rehearsal from "./Rehearsal.vue";
import Editor from "./Editor.vue";
import { computed, ref, watch } from "vue";
const props = defineProps<{ lang: string; gateway: number }>();
const labels: Record<string, string> = {
  de: "Vorschau|Sicherungspasswort (mind. 12 Bytes)|Verschlüsseln|Original herunterladen (enthält Schlüssel)|Diagnose|Datei, Zugang oder Passwort prüfen|Cloud-Passwort|Tresorpasswort (mind. 12 Bytes)|Anmelden und speichern|Netze laden|Zugang löschen|Bereiche|Produkte|Hauptlicht|Grundlicht|Dämmerungsschwelle|Helligkeitssensor der Gruppe|Vollautomatik|Passwörter getrennt sichern. Kein Schreiben auf Geräte.|Verlauf Nr.|Aktualisiertes JSON (enthält Schlüssel)|Bewegungsmelder|Szenen|Konstantlichtregelung|An|Aus|Nicht zugeordnet|Nachlaufzeit|Betriebszeit|Sparzeit|Nachbargruppen|Zeitprogramme|Unterszenen",
  en: "Preview|Backup passphrase (12 bytes minimum)|Encrypt|Download original (contains keys)|Diagnostics|Check file, credentials or passphrase|Cloud password|Vault passphrase (12 bytes minimum)|Sign in and save|Load networks|Forget account|Areas|Products|Main light|Basic light|Twilight threshold|Group brightness sensor|Fully automatic|Keep passwords separately. No device writes.|History ID|Updated JSON (contains keys)|Motion detector|Scenes|Constant lighting control|On|Off|Unassigned|Run time|Operating time|Saving time|Neighbor groups|Schedules|Subscenes",
  fr: "Aperçu|Mot de passe de sauvegarde (12 octets minimum)|Chiffrer|Télécharger l’original (contient des clés)|Diagnostic|Vérifiez le fichier et les mots de passe|Mot de passe cloud|Mot de passe du coffre (12 octets minimum)|Connexion et enregistrement|Charger les réseaux|Effacer le compte|Zones|Produits|Éclairage principal|Balisage|Seuil de luminosité|Capteur de luminosité du groupe|Automatique|Conservez les mots de passe séparément. Aucune écriture sur les appareils.|N° historique|JSON actualisé (contient des clés)|Détecteur de mouvement|Scènes|Régulation constante|Marche|Arrêt|Sans affectation|Temporisation|Plage de fonctionnement|Plage économique|Groupes voisins|Horaires|Sous-scènes",
  pl: "Podgląd|Hasło kopii (minimum 12 bajtów)|Szyfruj|Pobierz oryginał (zawiera klucze)|Diagnostyka|Sprawdź plik i hasła|Hasło w chmurze|Hasło sejfu (minimum 12 bajtów)|Zaloguj i zapisz|Wczytaj sieci|Usuń konto|Obszary|Produkty|Światło główne|Światło bazowe|Próg zmierzchu|Czujnik jasności grupy|Pełna automatyka|Przechowuj hasła oddzielnie. Brak zapisu do urządzeń.|Nr historii|Zaktualizowany JSON (zawiera klucze)|Czujnik ruchu|Sceny|Regulacja stałego światła|Wł.|Wył.|Nieprzypisane|Czas świecenia|Czas pracy|Czas oszczędzania|Grupy sąsiednie|Harmonogramy|Podsceny",
};
const t = computed(() => labels[props.lang].split("|"));
const senderHex = ref("");
const setupText = computed(() =>
  (
    ({
      de: "Neue, exklusiv reservierte Senderadresse (hex)|Mesh-Einrichtung prüfen|Nach dem Neustart Geräte auswählen. Mesh bleibt bis dahin deaktiviert.|Einrichtung speichern|Speichern und neu starten|Neustart angefordert",
      en: "New exclusively reserved sender address (hex)|Preview Mesh setup|Select devices after restart. Mesh stays disabled until then.|Save setup|Save and restart|Restart requested",
      pl: "Nowy zarezerwowany adres nadawcy (hex)|Sprawdź konfigurację Mesh|Wybierz urządzenia po ponownym uruchomieniu. Do tego czasu Mesh pozostaje wyłączony.|Zapisz konfigurację|Zapisz i uruchom ponownie|Zlecono ponowne uruchomienie",
      fr: "Nouvelle adresse réservée à cet émetteur (hex)|Vérifier la configuration Mesh|Choisissez les appareils après redémarrage. Le Mesh reste désactivé jusque-là.|Enregistrer la configuration|Enregistrer et redémarrer|Redémarrage demandé",
    })[props.lang] ?? ""
  ).split("|"),
);
const transfer = ref<{
  token?: string;
  revision: number;
  bytes: number;
  verified?: boolean;
  capacity?: number;
  areaFormat?: number;
  pairing?: number;
  archiveOnly?: boolean;
  profileFormat?: number;
  bootstrapFormat?: number;
  sender?: number;
  restartRequired?: boolean;
  setupRestart?: boolean;
  restarting?: boolean;
  targets?: {
    address: number;
    source: number;
    scene: number;
    seconds: number;
    lux: number;
  }[];
  areas?: {
    name: string;
    group: number;
    leader: number | null;
    motion: number;
    members: number;
  }[];
  savedAreas?: number;
}>();
const profileLabels = computed(() =>
  ({
    de: "Sicherung mit Bereichsprofilen prüfen|Nach dem Neustart vergleicht der ESP Sollwerte mit den Geräten. Keine Befehle an Leuchten.|Profilquelle|Sicherung und Sollwerte speichern",
    en: "Stage backup with area profiles|After restart the ESP compares settings with devices. No lamp commands.|Profile source|Save backup and targets",
    fr: "Préparer la sauvegarde avec profils|Après redémarrage, la passerelle compare les réglages. Aucune commande aux lampes.|Source du profil|Enregistrer la sauvegarde et les valeurs",
    pl: "Przygotuj kopię z profilami|Po ponownym uruchomieniu bramka porówna ustawienia. Bez poleceń do lamp.|Źródło profilu|Zapisz kopię i wartości",
  })[props.lang]!.split("|"),
);
const archiveLabels = computed(() =>
  ({
    de: "Gateway-Sicherung|Status abrufen|Übertragung prüfen|Sicherung speichern|Verwerfen|Vom Gateway herunterladen|Rücklesen erfolgreich|Die aktive Mesh-Konfiguration bleibt erhalten.",
    en: "Gateway backup|Check status|Stage backup|Save backup|Discard|Download from gateway|Readback verified|The active Mesh configuration is preserved.",
    fr: "Sauvegarde de la passerelle|État|Préparer|Enregistrer|Annuler|Télécharger depuis la passerelle|Relecture vérifiée|La configuration Mesh reste active.",
    pl: "Kopia bramki|Stan|Przygotuj|Zapisz kopię|Odrzuć|Pobierz z bramki|Odczyt potwierdzony|Aktywna konfiguracja Mesh pozostaje bez zmian.",
  })[props.lang]!.split("|"),
);
const comparison = ref<{
  mergeable: boolean;
  fields: {
    address: number;
    field?: string;
    status: string;
    base?: number;
    incoming?: number;
    actual?: number;
  }[];
}>();
const pairingText = computed(() =>
  ({
    de: "Geräteschlüssel erforderlich|Nur Sicherungen. Mesh ist nicht eingerichtet.",
    en: "Device key required|Backups only. Mesh is not configured.",
    fr: "Clé de passerelle requise|Sauvegardes uniquement. Mesh non configuré.",
    pl: "Wymagany klucz bramki|Tylko kopie. Sieć Mesh nie jest skonfigurowana.",
  })[props.lang]!.split("|"),
);
const areaText = computed(() =>
  ({
    de: "Bereichssensoren aus Gateway-Sicherung prüfen|Bereichssensoren speichern|Ersetzt bisherige Profilzuordnungen. Nur Anzeige in Home Assistant. Die Zuordnung gilt für diese Sicherung und wird beim nächsten Neustart geladen.|Gespeichert. Neustart zum Laden erforderlich.|Nach Austausch der Sicherung Bereichssensoren erneut prüfen und speichern.",
    en: "Preview area sensors from gateway backup|Save area sensors|Replaces existing profile mappings. Read-only in Home Assistant. The mapping applies to this backup and loads on the next restart.|Saved. Restart required to load.|After replacing the backup, preview and save area sensors again.",
    fr: "Vérifier les capteurs de la sauvegarde de la passerelle|Enregistrer les capteurs de zone|Remplace les profils associés. Lecture seule dans Home Assistant. Cette affectation dépend de la sauvegarde et sera chargée au prochain démarrage.|Enregistré. Redémarrage requis.|Après remplacement de la sauvegarde, vérifiez et enregistrez à nouveau les capteurs.",
    pl: "Sprawdź czujniki z kopii bramki|Zapisz czujniki obszaru|Zastępuje przypisania profili. Tylko odczyt w Home Assistant. Przypisanie dotyczy tej kopii i zostanie wczytane po ponownym uruchomieniu.|Zapisano. Wymagane ponowne uruchomienie.|Po zmianie kopii ponownie sprawdź i zapisz czujniki.",
  })[props.lang]!.split("|"),
);
const compareText = computed(() =>
  ({
    de: "Mit Gateway vergleichen|Zusammengeführtes JSON (enthält Schlüssel)|Basis|Import|Gerät|Gleich|Nur Import geändert|Bestätigt|Konflikt|Unbestätigt|Zuordnung prüfen",
    en: "Compare with gateway|Merged JSON (contains keys)|Base|Import|Device|Equal|Incoming only|Confirmed|Conflict|Unverified|Check identity",
    fr: "Comparer avec la passerelle|JSON fusionné (contient des clés)|Base|Import|Appareil|Identique|Import seul|Confirmé|Conflit|Non vérifié|Vérifier l’identité",
    pl: "Porównaj z bramką|Scalony JSON (zawiera klucze)|Baza|Import|Produkt|Zgodne|Tylko import|Potwierdzone|Konflikt|Niepotwierdzone|Sprawdź identyfikator",
  })[props.lang]!.split("|"),
);
function stateLabel(status: string) {
  return compareText.value[
    5 +
      [
        "equal",
        "incoming",
        "confirmed",
        "conflict",
        "unverified",
        "identity",
      ].indexOf(status)
  ];
}
async function gatewayAction(action: string) {
  if (action !== "merge") comparison.value = undefined;
  busy.value = true;
  failed.value = false;
  try {
    const secret = new TextEncoder().encode(
      [
        "stage",
        "stage-profiles",
        "stage-mesh",
        "export",
        "compare",
        "merge",
        "area-preview",
      ].includes(action)
        ? pass.value
        : "",
    );
    if (secret.length > 512) throw Error();
    const payload = [
      "stage",
      "stage-profiles",
      "stage-mesh",
      "compare",
      "merge",
    ].includes(action)
      ? action === "stage-mesh"
        ? new Blob([
            new Uint8Array([
              parseInt(senderHex.value, 16) & 255,
              parseInt(senderHex.value, 16) >> 8,
            ]),
            file.value!,
          ])
        : file.value!
      : (transfer.value?.token ?? "");
    const res = await fetch(
      "api/portable/gateway/" +
        props.gateway +
        "/" +
        action +
        (transaction.value && ["compare", "merge"].includes(action)
          ? "?transaction=" + transaction.value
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
    if (!res.ok) throw Error();
    if (action === "compare") {
      comparison.value = await res.json();
      return;
    }
    if (action === "export" || action === "merge") {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await res.blob());
      link.download =
        action === "merge" ? "steinel-merged-backup.json" : "lichtpfad.lpcfg";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } else {
      const result = await res.json();
      transfer.value = result;
      if (result.view) {
        model.value = undefined;
        canRehearse.value = false;
        simulated.value = false;
        preview.value = result.view;
      }
    }
  } catch {
    failed.value = true;
  } finally {
    busy.value = false;
  }
}
const journalText = computed(() =>
  ({
    de: "Bestätigte Änderungen vom ESP laden|Änderungsprotokoll nicht verfügbar|Fehlende Einträge|Für Vergleich auswählen|Unbekannt",
    en: "Load confirmed gateway changes|Journal unavailable|Missing entries|Select for comparison|Unknown",
    fr: "Charger les modifications confirmées|Journal indisponible|Entrées manquantes|Sélectionner pour comparer|Inconnu",
    pl: "Wczytaj potwierdzone zmiany|Dziennik niedostępny|Brakujące wpisy|Wybierz do porównania|Nieznane",
  })[props.lang]!.split("|"),
);
const journal = ref<{
  supported: boolean;
  sequence: number;
  missing: number;
  entries: {
    id: number;
    sequence: number;
    address: number;
    before: number;
    actual: number;
    field: string;
  }[];
}>();
async function readJournal() {
  busy.value = true;
  failed.value = false;
  journal.value = undefined;
  try {
    const r = await fetch("api/" + props.gateway + "/journal", {
      method: "POST",
      headers: { "X-Steinel": "1" },
    });
    if (!r.ok) throw Error();
    journal.value = await r.json();
  } catch {
    failed.value = true;
  } finally {
    busy.value = false;
  }
}
function displayValue(value: number, field: string) {
  return value === 0xffffff
    ? journalText.value[4]
    : field === "threshold"
      ? value / 100 + " lx"
      : value / 1000 + " s";
}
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
watch([pass, file, transaction], () => (comparison.value = undefined));
const hex = (n: number) => n.toString(16).padStart(4, "0").toUpperCase();
const areas = computed(() => {
  const view = preview.value;
  const names = new Map(view.zones.map((zone: any) => [zone.id, zone.area]));
  return [...view.areas, { id: null, name: t.value[26] }]
    .map((area) => ({
      ...area,
      products: view.products.filter(
        (p: any) => (names.get(p.zone) ?? null) === area.id,
      ),
    }))
    .filter((area) => area.id !== null || area.products.length);
});
const model = ref<any>();
const bindings = ref<any[]>([]);
const inventory = ref<any[]>([]);
async function compareBindings() {
  inventory.value = [];
  try {
    const r = await fetch("api/" + props.gateway + "/devices");
    if (!r.ok) throw Error();
    inventory.value = await r.json();
  } catch {
    inventory.value = [];
  }
}
function liveBinding(b: any) {
  const device = inventory.value.find(
    (d) =>
      b.uuid &&
      d.address === b.node &&
      d.uuid === b.uuid &&
      d.verified &&
      d.available,
  );
  const matches = device?.models?.filter(
    (m: any) =>
      m.element === b.element &&
      m.model === parseInt(b.model.slice(-4), 16) &&
      m.company ===
        (b.model.length === 8 ? parseInt(b.model.slice(0, 4), 16) : null),
  );
  if (matches?.length !== 1) return "?";
  const m = matches[0];
  return (
    (m.imported_app_key ?? "—") +
    " · " +
    (m.live_bound == null ? "?" : m.live_bound ? "✓" : "✗")
  );
}
const canRehearse = ref(false);
const rehearsal = ref<InstanceType<typeof Rehearsal>["$props"]["result"]>();
watch([file, pass], () => {
  rehearsal.value = undefined;
  canRehearse.value = false;
});
const differences = ref<any>();
const simulated = ref(false);
const simulationLabel = computed(
  () =>
    ({
      de: "Sensorwechsel simulieren · Nur Vorschau, Original und Export bleiben unverändert",
      en: "Simulate sensor change · Preview only, original and export stay unchanged",
      fr: "Simuler le changement de capteur · Aperçu seul, original et export inchangés",
      pl: "Symulacja zmiany czujnika · Tylko podgląd, oryginał i eksport bez zmian",
    })[props.lang],
);
function select(next?: File) {
  simulated.value = false;
  file.value = next;
  model.value = undefined;
  preview.value = null;
  failed.value = false;
}
const history = ref<{ id: string; time: number; bytes: number }[]>();
const copyCheck = ref<{
  id: string;
  saved: number;
  selected: number | null;
  identical: boolean;
  count: number;
  editable: number;
}>();
watch([file, pass], () => {
  copyCheck.value = undefined;
});
const copyLabels = computed(() =>
  (
    ({
      de: "Mit offener Datei vergleichen|Steinel-Dateien bytegleich|Abweichungen|Davon bearbeitbar",
      en: "Compare with open file|Steinel files identical byte for byte|Differences|Editable differences",
      fr: "Comparer au fichier ouvert|Fichiers Steinel identiques octet par octet|Différences|Différences modifiables",
      pl: "Porównaj z otwartym plikiem|Pliki Steinel identyczne bajt po bajcie|Różnice|Różnice edytowalne",
    })[props.lang] ?? "Compare|Identical|Differences|Editable"
  ).split("|"),
);
const historyLabel = computed(
  () =>
    ({
      de: "Lokale Kopien einschließlich Entwürfen",
      en: "Local copies including drafts",
      fr: "Copies locales et brouillons",
      pl: "Kopie lokalne i wersje robocze",
    })[props.lang],
);
async function run(action: string, id = "") {
  busy.value = true;
  failed.value = false;
  try {
    if (action === "rehearse") rehearsal.value = undefined;
    if (action === "compare-copy" || action === "history")
      copyCheck.value = undefined;
    const cloud = ["login", "logout", "networks", "network"].includes(action);
    const secret = new TextEncoder().encode(
      action === "history" ? "" : cloud ? vault.value : pass.value,
    );
    if (secret.length > 512) throw Error();
    const payload = ["history", "recall"].includes(action)
      ? id
      : cloud
        ? action === "login"
          ? JSON.stringify({ email: email.value, password: password.value })
          : id
        : file.value!;
    if (action === "login" || action === "networks") networks.value = [];
    password.value = "";
    const edits = new TextEncoder().encode(id);
    const size = new Uint8Array(4);
    new DataView(size.buffer).setUint32(0, edits.length, true);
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
          ...(action === "revise" ? [size, edits] : []),
          ...(action === "compare-copy" ? [edits] : []),
          payload,
        ]),
      },
    );
    if (!response.ok) throw Error();
    if (action === "rehearse") {
      rehearsal.value = await response.json();
      return;
    }
    if (action === "compare-copy") {
      copyCheck.value = { id, ...(await response.json()) };
      return;
    }
    if (action === "history") {
      history.value = await response.json();
      return;
    }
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
    if (action === "preview" || action.startsWith("leader-")) {
      simulated.value = action !== "preview";
      const result = await response.json();
      canRehearse.value = result.canRehearse;
      rehearsal.value = undefined;
      model.value = result.editor;
      bindings.value = result.bindings ?? [];
      inventory.value = [];
      differences.value = result.differences;
      preview.value = result.view;
      return;
    }
    const blob = await response.blob();
    if (action === "revise") {
      history.value = undefined;
      select(new File([blob], "lichtpfad-draft.lpcfg"));
    }
    if (action === "recall") {
      select(new File([blob], id + ".lpcfg"));
      return;
    }
    if (action === "network") {
      select(new File([blob], "steinel-backup.json"));
      return;
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download =
      action === "revise"
        ? "lichtpfad-draft.lpcfg"
        : action === "updated"
          ? "steinel-updated-backup.json"
          : action === "protect"
            ? "lichtpfad.lpcfg"
            : action === "current"
              ? "steinel-draft.json"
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
    <fieldset :disabled="busy || !!transfer?.token">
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
      <ManufacturerComparison
        v-if="file?.name.toLowerCase().endsWith('.json')"
        :file="file"
        :lang="lang"
      />
      <input
        type="password"
        autocomplete="off"
        v-model="pass"
        :placeholder="t[1]"
      />
      <details>
        <summary>{{ historyLabel }}</summary>
        <button @click="run('history')">{{ archiveLabels[1] }}</button>
        <div v-for="entry in history" :key="entry.id">
          <button :disabled="!pass" @click="run('recall', entry.id)">
            {{ new Date(entry.time).toLocaleString(lang) }} ·
            {{ entry.bytes }} B · {{ entry.id.slice(0, 12) }}
          </button>
          <button
            :disabled="!pass || !file || busy"
            @click="run('compare-copy', entry.id)"
          >
            {{ copyLabels[0] }}
          </button>
          <p v-if="copyCheck?.id === entry.id" data-copy-check>
            Revision {{ copyCheck.saved }} →
            {{ copyCheck.selected ?? "JSON" }} ·
            {{
              copyCheck.identical
                ? copyLabels[1]
                : copyLabels[2] +
                  " " +
                  copyCheck.count +
                  " · " +
                  copyLabels[3] +
                  " " +
                  copyCheck.editable
            }}
          </p>
        </div>
      </details>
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
    </fieldset>
    <fieldset :disabled="busy">
      <legend>{{ archiveLabels[0] }}</legend>
      <p v-if="transfer?.pairing === 1">
        {{ pairingText[0] }} · archive_pairing
      </p>
      <p
        v-if="
          transfer?.bootstrapFormat === 1 ||
          transfer?.sender ||
          transfer?.restarting
        "
      >
        {{ setupText[2] }}
      </p>
      <p v-else-if="!transfer?.restartRequired">
        {{ transfer?.archiveOnly ? pairingText[1] : archiveLabels[7] }}
      </p>
      <template v-if="transfer?.areas">
        <p>{{ areaText[2] }}</p>
        <p v-for="area in transfer.areas" :key="area.group">
          {{ area.name }} · {{ hex(area.group) }} · {{ t[12] }}
          {{ area.members }} · {{ t[16] }}
          {{ area.leader ? hex(area.leader) : "–" }} · {{ t[21] }}
          {{ area.motion }}
        </p>
        <button @click="gatewayAction('area-save')">{{ areaText[1] }}</button>
        <button @click="transfer = undefined">{{ archiveLabels[4] }}</button>
      </template>
      <template v-else-if="transfer?.token">
        <template v-if="transfer.targets?.length">
          <p>{{ profileLabels[1] }}</p>
          <p v-for="target in transfer.targets" :key="target.address">
            {{ hex(target.address) }} · {{ profileLabels[2] }}
            {{ hex(target.source) }} · {{ target.lux }} lx ·
            {{ target.seconds }} s
          </p>
        </template>
        <p v-else-if="transfer.sender">
          {{ setupText[0] }} · {{ hex(transfer.sender) }}. {{ setupText[2] }}
        </p>
        <p v-else-if="!transfer.archiveOnly">{{ areaText[4] }}</p>
        <button @click="gatewayAction('commit')">
          {{
            transfer.sender
              ? setupText[transfer.setupRestart ? 4 : 3]
              : transfer.targets?.length
                ? profileLabels[3]
                : archiveLabels[3]
          }}
        </button>
        <button @click="gatewayAction('discard')">
          {{ archiveLabels[4] }}
        </button>
      </template>
      <template v-else>
        <button v-if="!transfer?.archiveOnly" @click="readJournal">
          {{ journalText[0] }}
        </button>
        <div v-if="journal && !transfer?.archiveOnly">
          <p v-if="!journal.supported">{{ journalText[1] }}</p>
          <template v-else>
            <p>
              ESP · {{ journal.sequence }} · {{ journalText[2] }}
              {{ journal.missing }}
            </p>
            <p v-for="e in journal.entries" :key="e.id">
              #{{ e.sequence }} · {{ hex(e.address) }} ·
              {{ e.field === "threshold" ? t[15] : t[27] }} ·
              {{ displayValue(e.before, e.field) }} →
              {{ displayValue(e.actual, e.field) }}
              <button
                :disabled="e.before === 0xffffff"
                @click="transaction = e.id"
              >
                {{ journalText[3] }} · {{ e.id }}
              </button>
            </p>
          </template>
        </div>
        <button
          v-if="!transfer?.archiveOnly"
          :disabled="!file || !pass"
          @click="gatewayAction('compare')"
        >
          {{ compareText[0] }}
        </button>
        <div v-if="comparison">
          <p v-for="r in comparison.fields">
            {{ hex(r.address) }} ·
            {{
              r.field === "threshold"
                ? t[15]
                : r.field === "run_time"
                  ? t[27]
                  : ""
            }}
            · {{ stateLabel(r.status) }}<br />
            <span v-if="r.field"
              >{{ compareText[2] }} {{ r.base ?? "–" }} · {{ compareText[3] }}
              {{ r.incoming ?? "–" }} · {{ compareText[4] }}
              {{ r.actual ?? "–" }}
              {{ r.field === "threshold" ? "lx" : "s" }}</span
            >
          </p>
          <button v-if="comparison.mergeable" @click="gatewayAction('merge')">
            {{ compareText[1] }}
          </button>
        </div>
        <button @click="gatewayAction('status')">{{ archiveLabels[1] }}</button>
        <button
          v-if="transfer?.areaFormat === 1 && transfer.bytes"
          :disabled="!pass"
          @click="gatewayAction('area-preview')"
        >
          {{ areaText[0] }}
        </button>
        <button
          v-if="transfer?.profileFormat === 1"
          :disabled="!file || !pass"
          @click="gatewayAction('stage-profiles')"
        >
          {{ profileLabels[0] }}
        </button>
        <template
          v-if="
            transfer?.bootstrapFormat === 1 &&
            transfer.archiveOnly &&
            transfer.pairing === 1
          "
        >
          <label
            >{{ setupText[0] }}
            <input v-model.trim="senderHex" maxlength="4" autocomplete="off"
          /></label>
          <button
            :disabled="
              !file ||
              !pass ||
              !/^[0-7][a-f0-9]{3}$/i.test(senderHex) ||
              senderHex === '0000'
            "
            @click="gatewayAction('stage-mesh')"
          >
            {{ setupText[1] }}
          </button>
        </template>
        <button :disabled="!file || !pass" @click="gatewayAction('stage')">
          {{ archiveLabels[2] }}
        </button>
        <button :disabled="!pass" @click="gatewayAction('export')">
          {{ archiveLabels[5] }}
        </button>
      </template>
      <p v-if="transfer">
        Revision {{ transfer.revision }} · {{ transfer.bytes }} B
        <span v-if="transfer.savedAreas || transfer.restartRequired">
          · {{ areaText[3] }}</span
        >
        <span v-if="transfer.restarting"> · {{ setupText[5] }}</span>
        <span v-if="transfer.verified"> · {{ archiveLabels[6] }}</span>
      </p>
      <p v-if="failed" role="alert">{{ t[5] }}</p>
    </fieldset>
    <template v-if="preview">
      <h3>{{ preview.network }}</h3>
      <Rehearsal
        v-if="canRehearse"
        :lang="lang"
        :result="rehearsal"
        :busy="busy || !!transfer?.token"
        @run="run('rehearse')"
      />
      <details v-if="model && bindings.length">
        <summary>Steinel Connect · AppKey · {{ bindings.length }}</summary>
        <button @click="compareBindings">↻ Gateway · Live</button>
        <p v-for="b in bindings">
          {{ b.node }} / {{ b.element }} · {{ b.model }} ·
          {{ b.keys.join(", ") || "—" }} → {{ liveBinding(b) }}
        </p>
      </details>
      <Editor
        v-if="model"
        :model="model"
        :differences="differences"
        @current="run('current')"
        :lang="lang"
        offline
        :busy="busy"
        @save="run('revise', $event)"
      />
      <p>{{ simulationLabel }}</p>
      <button v-if="simulated" :disabled="busy" @click="run('preview')">
        ↶ {{ t[0] }}
      </button>
      <h4>{{ t[11] }}</h4>
      <section v-for="area in areas" :key="area.id">
        <strong>{{ area.name }}</strong> · {{ t[12] }}
        <div v-for="product in area.products" :key="product.address">
          <p>
            {{ product.name }} · {{ hex(product.address) }} ·
            {{ product.firmware }}
          </p>
          <ul>
            <li
              v-for="sensor in preview.sensors.filter(
                (s: any) => s.node === product.address,
              )"
              :key="sensor.kind + sensor.element"
            >
              <label
                ><input
                  v-if="sensor.kind === 'lux'"
                  type="radio"
                  :disabled="
                    !file ||
                    busy ||
                    simulated ||
                    !!transfer?.token ||
                    !preview.functions.some(
                      (f: any) =>
                        f.group === product.group &&
                        f.leader &&
                        f.leader !== sensor.element,
                    )
                  "
                  @click.prevent="run('leader-' + sensor.element)"
                  :name="'lux-' + product.group"
                  :checked="
                    preview.functions.some(
                      (f: any) =>
                        f.group === product.group &&
                        f.leader === sensor.element,
                    )
                  "
                />
                <input
                  v-else
                  type="checkbox"
                  disabled
                  :checked="sensor.enabled"
                />
                {{ sensor.kind === "lux" ? t[16] : t[21] }} ·
                {{ hex(sensor.element) }} ·
                {{ sensor.enabled ? t[24] : t[25] }}</label
              >
            </li>
          </ul>
        </div>
      </section>
      <h4>{{ t[22] }}</h4>
      <p>{{ preview.scenes.map((s: any) => s.name).join(", ") }}</p>
      <p v-for="p in preview.profiles">
        {{
          p.addresses
            .map((a: number) => a.toString(16).toUpperCase())
            .join(", ")
        }}
        · {{ p.name }} · {{ p.mode === "FULL" ? t[17] : p.mode }} · {{ t[13] }}
        {{ p.main }} % · {{ t[27] }} {{ p.seconds }} s · {{ t[14] }}
        {{ p.base }} % / {{ p.baseSeconds }} s · {{ t[15] }} {{ p.lux }} lx
        <span v-if="p.constant !== null">
          · {{ t[23] }} · {{ p.constant ? t[24] : t[25] }}</span
        >
      </p>
      <details>
        <summary>{{ t[30] }} · {{ preview.neighbors.length }}</summary>
        <p v-for="edge in preview.neighbors">
          {{ hex(edge.source) }} → {{ hex(edge.target) }}
        </p>
        <p v-for="r in preview.reactions">
          {{ preview.profiles.find((p: any) => p.id === r.profile)?.name }} ·
          {{ r.level }} %
        </p>
      </details>
      <details>
        <summary>{{ t[31] }}</summary>
        <p v-for="w in preview.windows">
          {{
            preview.profiles
              .find((p: any) => p.id === w.profile)
              ?.addresses.map(hex)
              .join(", ")
          }}
          · {{ w.kind === "operationTime" ? t[28] : t[29] }} ·
          {{ w.enabled ? t[24] : t[25] }} · {{ w.start }} – {{ w.end }}
        </p>
        <p v-for="s in preview.temporary">
          {{ hex(s.node) }} · {{ s.sceneId }} · {{ s.start }} – {{ s.end }}
        </p>
        <p v-for="s in preview.sequences">
          {{ hex(s.address) }} · {{ s.action }} · {{ s.weekdays }} ·
          {{ s.start }} – {{ s.end }}
        </p>
      </details>
      <details>
        <summary>{{ t[32] }} · {{ preview.subscenes.length }}</summary>
        <p v-for="s in preview.subscenes">
          {{ hex(s.address) }} · DALI {{ s.channel }} ·
          {{ [s.level1, s.level2, s.level3, s.level4, s.level5].join(" / ") }}
        </p>
      </details>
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
input[type="radio"],
input[type="checkbox"] {
  display: inline;
  width: auto;
}
ul {
  list-style: none;
  padding: 0;
}
article {
  overflow-wrap: anywhere;
}
</style>
