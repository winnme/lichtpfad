<script setup lang="ts">
import { computed, ref } from "vue";
const props = defineProps<{ lang: string; gateway: number }>();
const emit = defineEmits<{ changed: [] }>();
const t = computed(() =>
  ({
    de: "Sollwerte aus der Gateway-Sicherung|Sicherungspasswort|Mit Leuchten vergleichen|Dämmerungsschwelle|Nachlaufzeit|Profilquelle|Unbestätigt|Gleich|Abweichung|Diesen Wert an die Leuchte senden|Gerät bestätigt|Ergebnis ungeklärt. Vor einem weiteren Versuch erneut vergleichen.|Sicherung, Passwort und Verbindung prüfen. Freigaben gelten 60 Sekunden.|Szenen-Nr.|Nur Vergleich. Die Profilübertragung ist deaktiviert.|Wert geändert oder Gateway neu gestartet. Erneut vergleichen.",
    en: "Targets from gateway backup|Backup passphrase|Compare with lamps|Twilight threshold|Run time|Profile source|Unverified|Equal|Different|Send this value to the lamp|Device confirmed|Outcome unknown. Compare again before retrying.|Check the archive, password and connection. Approvals expire after 60 seconds.|Scene number|Comparison only. Profile writes are disabled.|Value changed or gateway restarted. Compare again.",
    fr: "Valeurs de la sauvegarde de la passerelle|Mot de passe de sauvegarde|Comparer aux lampes|Seuil de luminosité|Temporisation|Source du profil|Non vérifié|Identique|Différence|Envoyer cette valeur à la lampe|Confirmé par la lampe|Résultat inconnu. Comparer à nouveau avant de réessayer.|Vérifiez la sauvegarde, le mot de passe et la connexion. Autorisation valable 60 secondes.|Numéro de scène|Comparaison seule. Envoi des profils désactivé.|Valeur modifiée ou passerelle redémarrée. Comparer à nouveau.",
    pl: "Wartości z kopii bramki|Hasło kopii|Porównaj z lampami|Próg zmierzchu|Czas świecenia|Źródło profilu|Niepotwierdzone|Zgodne|Różnica|Wyślij tę wartość do lampy|Potwierdzone przez lampę|Nieznany wynik. Porównaj ponownie przed kolejną próbą.|Sprawdź kopię, hasło i połączenie. Zgoda wygasa po 60 sekundach.|Numer sceny|Tylko porównanie. Wysyłanie profili wyłączone.|Zmieniono wartość lub ponownie uruchomiono bramkę. Porównaj ponownie.",
  })[props.lang]!.split("|"),
);
interface Row {
  name: string;
  address: number;
  source: number;
  scene: number;
  field: "threshold" | "run_time";
  before?: number;
  desired: number;
  state: "unavailable" | "equal" | "different";
  token?: string;
}
const secret = ref(""),
  busy = ref(false),
  message = ref(0),
  result = ref<{ revision: string; rows: Row[] }>(),
  last = ref("");
const hex = (n: number) => n.toString(16).padStart(4, "0").toUpperCase();
function describe(r: Row) {
  const light = r.field === "threshold";
  const unit = (v?: number) =>
    v === undefined
      ? "—"
      : (v / (light ? 100 : 1000)).toLocaleString(props.lang, {
          maximumFractionDigits: 3,
        }) + (light ? " lx" : " s");
  return (
    r.name +
    " · " +
    hex(r.address) +
    " · " +
    t.value[light ? 3 : 4] +
    " · " +
    unit(r.before) +
    " → " +
    unit(r.desired)
  );
}
async function submit(row?: Row) {
  if (busy.value) return;
  if (row && (!row.token || !confirm(describe(row) + "\n" + t.value[9] + "?")))
    return;
  busy.value = true;
  message.value = 0;
  last.value = row ? describe(row) : "";
  result.value = undefined;
  const body = row
    ? JSON.stringify({ token: row.token })
    : new TextEncoder().encode(secret.value);
  secret.value = "";
  try {
    const response = await fetch(
      "api/" + props.gateway + (row ? "/profile-confirm" : "/profile-review"),
      {
        method: "POST",
        headers: {
          "X-Steinel": "1",
          "Content-Type": row ? "application/json" : "application/octet-stream",
        },
        body,
      },
    );
    if (!response.ok) throw Error();
    const data = await response.json();
    if (!row) result.value = data;
    else {
      message.value =
        data.state === "confirmed"
          ? 10
          : ["changed", "interrupted"].includes(data.state)
            ? 15
            : 11;
      emit("changed");
    }
  } catch {
    message.value = row ? 11 : 12;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <details data-profile-review>
    <summary>{{ t[0] }}</summary>
    <fieldset :disabled="busy">
      <label
        >{{ t[1] }} <input type="password" autocomplete="off" v-model="secret"
      /></label>
      <button :disabled="!secret" @click="submit()">
        {{ busy ? "…" : t[2] }}
      </button>
      <p v-if="message" :role="message === 10 ? 'status' : 'alert'">
        {{ last }} {{ t[message] }}
      </p>
      <template v-if="result">
        <p>Rev. {{ result.revision }}</p>
        <p v-if="result.rows.some((r) => r.state === 'different' && !r.token)">
          {{ t[14] }}
        </p>
        <article v-for="r in result.rows" :key="r.address + r.field">
          <b>{{ describe(r) }}</b>
          <div>
            {{ t[5] }} {{ hex(r.source) }} · {{ t[13] }} {{ r.scene }} ·
            {{ t[{ unavailable: 6, equal: 7, different: 8 }[r.state]] }}
          </div>
          <button v-if="r.token" @click="submit(r)">{{ t[9] }}</button>
        </article>
      </template>
    </fieldset>
  </details>
</template>
