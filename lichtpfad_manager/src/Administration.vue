<script setup lang="ts">
import Recovery from "./Recovery.vue";
import { ref, computed } from "vue";
const p = defineProps<{
  base: string;
  page: number;
  lang: string;
  request: (path: string, body?: unknown) => Promise<any>;
}>();
const emit = defineEmits(["refresh"]);
const t = (de: string, en: string) => (p.lang === "de" ? de : en);
const status = ref(""),
  busy = ref(false),
  info = ref<any>(),
  mesh = ref<any>(),
  plans = ref<any[]>([]),
  devices = ref<any[]>([]);
const pairing = ref(""),
  clear = ref(false),
  slot = ref(0),
  name = ref(""),
  value = ref(0),
  roles = ref<number[]>([]),
  targets = ref<number[]>([]),
  action = ref("save"),
  member = ref<any>(),
  model = ref(2),
  adopt = ref(false),
  level = ref(0),
  plan = ref(false);
const defaults = () => ({
  enabled: 1,
  days: 127,
  kind: 0,
  slot: 0,
  action: 1,
  solar: 0,
  minute: 480,
  brightness: 100,
  offset: 0,
  lat: 0,
  lon: 0,
});
const schedule = ref(defaults());
const links = ref<any[]>([]);
const group = computed(() => p.page === 3);
const call = (path: string, body?: unknown) => p.request(p.base + path, body);
function select() {
  const i = slot.value;
  adopt.value = false;
  if (plan.value) {
    const row = plans.value.find((a) => a[0] === i)?.[1];
    name.value = row?.[0] ?? "";
    schedule.value = defaults();
    if (row)
      Object.keys(schedule.value).forEach((key, k) =>
        Object.assign(schedule.value, { [key]: row[k + 1] }),
      );
    return;
  }
  const row = group.value
    ? mesh.value.groups[i]
    : mesh.value.definitions.find((a: any) => a[0] === i);
  name.value = row?.[group.value ? 0 : 1] ?? "";
  value.value = row?.[group.value ? 1 : 2] || (group.value ? 49152 + i : i + 1);
  roles.value = Array.from({ length: 16 }, (_, k) =>
    parseInt(row?.[2]?.[k] || "0", 16),
  );
  targets.value = Array.from({ length: 16 }, (_, k) => k).filter(
    (k) => row?.[3] & (1 << k),
  );
  action.value = group.value ? "save" : row?.[2] ? "recall" : "create";
}
async function run(fn: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  status.value = "";
  try {
    await fn();
  } catch {
    status.value = t(
      "Anfrage fehlgeschlagen. Berechtigung und Gateway-Status prüfen, dann neu laden.",
      "Request failed. Check access and gateway state, then reload.",
    );
  } finally {
    busy.value = false;
  }
}
function open() {
  run(async () => {
    info.value = await call("admin");
    if ([3, 6].includes(p.page)) {
      mesh.value = await call("groups");
      links.value = [];
      member.value = mesh.value.members[0];
      if (!group.value) plans.value = (await call("schedules")).items;
      select();
    }
    if (p.page === 7 && (await call("commission")).mode === "local")
      devices.value = await call("devices");
  });
}
function submit(path: string, body: unknown = {}, warning = "") {
  if (warning && !confirm(warning)) return;
  run(async () => {
    await call(path, body);
    pairing.value = "";
    clear.value = false;
    status.value = t(
      "Angenommen. Status erneut laden.",
      "Accepted. Reload to check status.",
    );
    if (path === "admin") emit("refresh");
    info.value = await call("admin");
  });
}
function preview(resource: string, fields: object) {
  run(async () => {
    const result = await call("edit", { resource, fields });
    if (
      !confirm(
        resource +
          "\n" +
          JSON.stringify(result.summary, null, 2) +
          "\n" +
          t("Jetzt auf dem Gateway ausführen?", "Apply to gateway now?"),
      )
    )
      return;
    await call("edit/" + result.token, {});
    status.value = t(
      "Auftrag angenommen. Nach Abschluss neu laden und Ergebnis prüfen.",
      "Submitted. Reload after completion to verify.",
    );
    mesh.value = undefined;
    devices.value = [];
  });
}
function edit() {
  const index = slot.value,
    s = schedule.value;
  if (plan.value)
    return preview("schedules", {
      ...s,
      index,
      name: name.value,
      offset: s.offset + 360,
      lat: s.lat + 90000,
      lon: s.lon + 180000,
    });
  const op = action.value;
  const base = { index, action: op, revision: mesh.value.revision };
  if (!group.value)
    return preview("scenes", {
      ...base,
      name: name.value,
      value: value.value,
      targets: targets.value.reduce((sum, k) => sum | (1 << k), 0),
    });
  const m = member.value;
  if (op === "save")
    preview("groups", {
      ...base,
      name: name.value,
      value: value.value,
      roles: roles.value.map((r) => r.toString(16)).join(""),
      ...(adopt.value ? { adopt: value.value } : {}),
    });
  else if (["apply", "remove", "restore"].includes(op))
    preview("groups", {
      ...base,
      node: m.id,
      model: model.value,
      ...(model.value === 2 && m.publication > 0
        ? { replace: m.publication }
        : {}),
    });
  else preview("groups", { ...base, value: level.value });
}
function toggleRole(id: number, bit: number) {
  roles.value[id] ^= 1 << bit;
}
</script>
<template>
  <details @toggle="($event.target as HTMLDetailsElement).open && open()">
    <summary>{{ t("Gateway verwalten", "Manage gateway") }}</summary>
    <button :disabled="busy" @click="open">
      {{ t("Neu laden", "Reload") }}
    </button>
    <span role="status">{{ busy ? " …" : status }}</span>
    <template v-if="info">
      <p>
        {{ info.role }} · {{ info.online ? "Online" : "Offline" }} ·
        {{ info.delegated ? "HA / Noise" : t("Manuell", "Manual") }} ·
        {{ info.settings.https ? "HTTPS" : "HTTP" }} ·
        {{ info.release?.version }}
      </p>
      <fieldset :disabled="busy || info.role !== 'admin'">
        <template v-if="page === 1">
          <label
            >{{ t("Projekt", "Project") }}
            <input v-model.trim="info.settings.project" maxlength="64"
          /></label>
          <label
            >{{ t("Netz", "Network") }}
            <input v-model.trim="info.settings.network" maxlength="64"
          /></label>
          <label
            v-for="(label, key) in {
              journal: 'Journal',
              profile_writes: t(
                'Profiländerungen zulassen',
                'Allow profile writes',
              ),
              automatic_backup: t('Täglich sichern', 'Daily backup'),
              https: 'HTTPS (TLS Proxy)',
            }"
            ><input type="checkbox" v-model="info.settings[key]" />{{
              label
            }}</label
          >
          <label
            >LPP1 {{ info.paired ? "✓" : "" }}
            <input
              v-model.trim="pairing"
              :disabled="clear"
              type="password"
              maxlength="84"
              autocomplete="new-password"
          /></label>
          <label v-if="info.paired"
            ><input type="checkbox" v-model="clear" />{{
              t("Kopplung lokal löschen", "Clear local pairing")
            }}</label
          >
          <button
            @click="
              submit('admin', {
                ...info.settings,
                archive_pairing: clear ? '' : pairing || null,
              })
            "
          >
            {{ t("Speichern", "Save") }}
          </button>
          <template v-if="info.access">
            <button
              v-for="a in ['rotate', 'revoke']"
              @click="
                submit(
                  'access/' + a,
                  {},
                  a +
                    ' · ' +
                    t(
                      'Manager-Zugang ändern? Bis zu 45 Sekunden warten.',
                      'Change access? Allow 45 seconds.',
                    ),
                )
              "
            >
              {{
                a === "rotate"
                  ? t("Zugang erneuern", "Rotate access")
                  : t("Zugang widerrufen", "Revoke access")
              }}
            </button>
          </template>
          <h3>{{ t("Lokale Sicherungen", "Local backups") }}</h3>
          <Recovery :base="base" :lang="lang" :snapshots="info.snapshots" />
          <button @click="submit('backup')">
            {{ t("Jetzt sichern", "Back up now") }}
          </button>
          <article v-for="id in info.snapshots">
            {{ new Date(Number(id) / 1e6).toLocaleString() }}
            <a
              v-for="part in ['archive', 'editor', 'configuration']"
              :href="base + 'snapshot/' + id + '/' + part"
              :download="
                id + '-' + part + (part === 'archive' ? '.lpcfg' : '.json')
              "
              >{{ part }}</a
            >
            <button
              @click="
                submit(
                  'snapshot/' + id + '/restore',
                  {},
                  t(
                    'Lokale Profile und Nachbarn ersetzen?',
                    'Replace local profiles and neighbors?',
                  ),
                )
              "
            >
              {{
                t(
                  "Profile und Nachbarn wiederherstellen",
                  "Restore profiles and neighbors",
                )
              }}
            </button>
          </article>
        </template>
        <template v-if="page === 10 && info.release">
          <p v-if="info.release.locked">
            {{
              t(
                "Zuerst das Werkspasswort am Gateway ändern.",
                "Change the gateway factory password first.",
              )
            }}
          </p>
          <button v-else @click="preview('release', {})">
            {{ t("Gateway-Update prüfen", "Check gateway update") }}
          </button>
        </template>
        <template v-if="page === 7">
          <p v-if="devices.length">
            {{
              t(
                "Nur im Testnetz. Zurücksetzen entfernt die Leuchte. Ersatz anschließend separat aufnehmen.",
                "Test network only. Reset removes the lamp. Provision its replacement separately.",
              )
            }}
          </p>
          <button
            v-for="d in devices"
            @click="preview('remove', { address: d.address, uuid: d.uuid })"
          >
            {{ t("Zurücksetzen", "Reset") }} {{ d.address }} · {{ d.uuid }}
          </button>
        </template>
        <template v-if="mesh">
          <template v-if="group"
            ><button
              :disabled="!!mesh.busy"
              @click="
                run(async () => {
                  links = await call('links');
                })
              "
            >
              {{ t("Nachbargruppen prüfen", "Check neighbors") }}
            </button>
            <p v-for="link in links">
              {{ link.origin }} → {{ link.target }} · {{ link.address }} ·
              {{ link.state }}
              <button
                v-if="link.fields"
                @click="preview('groups', link.fields)"
              >
                {{ t("LC-Verknüpfung prüfen", "Review LC link") }}
              </button>
            </p></template
          >
          <label v-if="page === 6"
            ><input
              type="checkbox"
              v-model="plan"
              @change="
                slot = 0;
                select();
              "
            />{{ t("Zeitplan", "Schedule") }}</label
          >
          <template v-if="!plan">
            <button :disabled="!!mesh.busy" @click="submit('scan')">
              {{ t("Mitglieder prüfen", "Scan members") }}
            </button>
            <p>
              Revision {{ mesh.revision }} ·
              {{ mesh.busy ? "…" : mesh.failed ? "⚠" : "✓" }}
            </p>
          </template>
          <label
            >Slot
            <select v-model="slot" @change="select">
              <option v-for="i in group ? 16 : 32" :value="i - 1">
                {{ i - 1 }}
              </option>
            </select></label
          >
          <label>Name <input v-model="name" maxlength="32" /></label>
          <template v-if="plan">
            <label
              ><input
                type="checkbox"
                v-model="schedule.enabled"
                :true-value="1"
                :false-value="0"
              />{{ t("Aktiv", "Enabled") }}</label
            >
            <label
              v-for="(day, i) in t(
                'Mo Di Mi Do Fr Sa So',
                'Mo Tu We Th Fr Sa Su',
              ).split(' ')"
              ><input
                type="checkbox"
                :checked="!!(schedule.days & (1 << i))"
                @change="schedule.days ^= 1 << i"
              />{{ day }}</label
            >
            <label
              v-for="(choices, key) in {
                kind: t('Gerät Gruppe Szene', 'Device Group Scene'),
                action: t(
                  'Auto An Aus Helligkeit Szene',
                  'Auto On Off Brightness Scene',
                ),
                solar: t(
                  'Uhrzeit Sonnenaufgang Sonnenuntergang',
                  'Time Sunrise Sunset',
                ),
              }"
              >{{ key }}
              <select v-model="schedule[key]">
                <option v-for="(c, i) in choices.split(' ')" :value="i">
                  {{ c }}
                </option>
              </select></label
            >
            <label
              v-for="(text, key) in {
                slot: t('Ziel-ID', 'Target ID'),
                minute: t('Minuten ab Mitternacht', 'Minutes since midnight'),
                brightness: '%',
                offset: '± min',
                lat: 'Latitude × 1000',
                lon: 'Longitude × 1000',
              }"
              >{{ text }} <input type="number" v-model.number="schedule[key]"
            /></label>
            <button
              v-if="plans.some((a) => a[0] === slot)"
              @click="preview('schedules', { index: slot, remove: 1 })"
            >
              {{ t("Löschen", "Delete") }}
            </button>
          </template>
          <template v-else>
            <label
              >{{ t("Aktion", "Action") }}
              <select v-model="action">
                <option
                  v-for="op in (group
                    ? 'save apply remove restore mode dim forget'
                    : 'create continue rename targets overwrite recall delete discard'
                  ).split(' ')"
                >
                  {{ op }}
                </option>
              </select></label
            >
            <label v-if="!group || action === 'save'"
              >{{
                group
                  ? t("Gruppenadresse", "Group address")
                  : t("Szenennummer", "Scene number")
              }}
              <input type="number" v-model.number="value"
            /></label>
            <template v-if="group">
              <template v-if="action === 'save'">
                <label
                  ><input type="checkbox" v-model="adopt" />{{
                    t("Bestehende Adresse übernehmen", "Adopt existing address")
                  }}</label
                >
                <article v-for="m in mesh.members">
                  {{ m.address }}
                  <label
                    v-for="(r, k) in t(
                      'Bewegung LC Licht Szene',
                      'Motion LC Light Scene',
                    ).split(' ')"
                    ><input
                      type="checkbox"
                      :checked="!!(roles[m.id] & (1 << k))"
                      @change="toggleRole(m.id, k)"
                    />{{ r }}</label
                  >
                </article>
              </template>
              <label v-else-if="['dim', 'mode'].includes(action)"
                >{{ action === "mode" ? "0–2" : "0–65535" }}
                <input type="number" v-model.number="level"
              /></label>
              <template v-else-if="action !== 'forget'">
                <select v-model="member">
                  <option v-for="m in mesh.members" :value="m">
                    {{ m.address }} · {{ m.result }}
                  </option>
                </select>
                <select v-model="model">
                  <option
                    v-for="(v, i) in [
                      'Publication',
                      'LC',
                      'On/Off',
                      'Dim',
                      'Scene',
                    ]"
                    :value="i + 2"
                  >
                    {{ v }}
                  </option>
                </select>
                <p v-if="model === 2">
                  Publication → {{ member?.publication }}
                </p>
              </template>
            </template>
            <label v-else v-for="m in mesh.members"
              ><input type="checkbox" v-model="targets" :value="m.id" />{{
                m.address
              }}</label
            >
          </template>
          <button :disabled="!plan && !!mesh.busy" @click="edit">
            {{ t("Vorschau", "Preview") }}
          </button>
        </template>
      </fieldset>
    </template>
  </details>
</template>
<style scoped>
details {
  padding: 1rem;
  border: 1px solid #879999;
  border-radius: 0.7rem;
  margin-bottom: 1rem;
}
summary {
  cursor: pointer;
  font-weight: 600;
}
label,
a,
button,
select {
  display: inline-block;
  margin: 0.4rem;
}
input[type="number"] {
  width: 8rem;
}
</style>
