<script setup lang="ts">
import { retryMissing, canRetry } from "./scanRetry";
import Recovery from "./Recovery.vue";
import { checkEdit, hhmm } from "./editorCheck";
import { ref, computed, onBeforeUnmount } from "vue";
const p = defineProps<{
  base: string;
  page: number;
  lang: string;
  request: (path: string, body?: unknown) => Promise<any>;
}>();
const emit = defineEmits(["refresh"]);
import { translate } from "./managerText";
const t = (key: string) => translate(p.lang, key);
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
const report = ref<any>();
const audit = ref<any[][]>([]);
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
      "Request failed. Check access and gateway state, then reload.",
    );
  } finally {
    busy.value = false;
  }
}
let disposed = false;
onBeforeUnmount(() => {
  disposed = true;
});
const clock = computed({
  get: () => hhmm(schedule.value.minute),
  set: (value: string) => {
    if (value) {
      const [h, m] = value.split(":").map(Number);
      schedule.value.minute = h * 60 + m;
    }
  },
});
const places = computed(() =>
  schedule.value.kind === 0
    ? mesh.value.members.map((m: any) => [
        m.id,
        devices.value.find((d) => d.address === m.address)?.name || m.address,
      ])
    : schedule.value.kind === 1
      ? mesh.value.groups
          .map((g: any, i: number) => [i, g[0], g[1]])
          .filter((g: any) => g[2])
      : mesh.value.definitions,
);
function switchKind() {
  const s = schedule.value;
  s.action = s.kind === 2 ? 4 : 1;
  s.slot = places.value[0]?.[0] ?? -1;
}
async function verify(resource: string, fields: Record<string, any>) {
  status.value = t("checking");
  for (let i = 0; i < 20; i++) {
    if (disposed) return;
    try {
      const scheduleView = resource === "schedules";
      const data = await call(scheduleView ? "schedules" : "groups");
      if (disposed) return;
      const state = checkEdit(resource, fields, data);
      if (state !== "running") {
        if (scheduleView) plans.value = data.items;
        else {
          mesh.value = data;
          links.value = [];
          member.value =
            data.members.find((m: any) => m.id === member.value?.id) ??
            data.members[0];
        }
        select();
        status.value = t(state);
        return;
      }
    } catch {
      break;
    }
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
  status.value = t("unknown");
}
function open() {
  run(async () => {
    info.value = await call("admin");
    if ([3, 6].includes(p.page)) {
      mesh.value = await call("groups");
      links.value = [];
      member.value = mesh.value.members[0];
      if (!group.value) {
        plans.value = (await call("schedules")).items;
        devices.value = await call("devices");
      }
      select();
    }
    if (
      info.value.lab &&
      p.page === 7 &&
      (await call("commission")).mode === "local"
    )
      devices.value = await call("devices");
  });
}
function submit(path: string, body: unknown = {}, warning = "") {
  if (warning && !confirm(warning)) return;
  run(async () => {
    const reply = await call(path, body);
    if (path === "scan")
      return verify("scan", { revision: mesh.value.revision });
    pairing.value = "";
    clear.value = false;
    status.value = t("Accepted. Reload to check status.");
    info.value = await call("admin");
    if (path === "backup")
      status.value = t(
        info.value.snapshots.includes(reply.name) ? "confirmed" : "unknown",
      );
    if (path === "admin") {
      status.value = t("confirmed");
      emit("refresh");
    }
  });
}
function describe(resource: string, f: Record<string, any>) {
  const lines = [
    info.value.settings.project + " / " + info.value.settings.network,
    t(resource),
  ];
  if (f.index != null)
    lines.push(t("slot") + " " + f.index + " · " + (f.name ?? name.value));
  if (resource === "schedules") {
    if (f.remove) lines.push(t("delete"));
    else {
      const days = t("Mo Tu We Th Fr Sa Su")
        .split(" ")
        .filter((_, i) => f.days & (1 << i));
      const time = f.solar
        ? t("Time Sunrise Sunset").split(" ")[f.solar] +
          " " +
          (f.offset - 360) +
          " min"
        : hhmm(f.minute);
      lines.push(
        days.join(" ") + " · " + time,
        t("Device Group Scene").split(" ")[f.kind] +
          " " +
          places.value.find((r: any) => r[0] === f.slot)?.[1] +
          " · " +
          t("Auto On Off Brightness Scene").split(" ")[f.action] +
          (f.action === 3 ? " " + f.brightness + "%" : ""),
      );
      if (f.solar)
        lines.push(
          (f.lat - 90000) / 1000 + "°, " + (f.lon - 180000) / 1000 + "°",
        );
      if (!f.enabled) lines.push(t("disabled"));
    }
  } else if (resource === "groups" || resource === "scenes") {
    lines.push(t(f.action) + (f.value != null ? " · " + f.value : ""));
    if (f.roles) {
      const names = t("Motion LC Light Scene").split(" ");
      for (const m of mesh.value.members)
        lines.push(
          m.address +
            " → " +
            (names
              .filter((_, k) => parseInt(f.roles[m.id], 16) & (1 << k))
              .join(", ") || "—"),
        );
    }
    if (f.node != null)
      lines.push(
        mesh.value.members.find((m: any) => m.id === f.node)?.address +
          " · " +
          t(["Publication", "LC", "On/Off", "Dim", "Scene"][f.model - 2]),
      );
    if (f.replace)
      lines.push(
        t("Publication") +
          " " +
          f.replace +
          " → " +
          mesh.value.groups[f.index]?.[1],
      );
    if (f.targets)
      lines.push(
        t("targets") +
          " · " +
          mesh.value.members
            .filter((m: any) => f.targets & (1 << m.id))
            .map((m: any) => m.address)
            .join(", "),
      );
  } else lines.push(...Object.entries(f).map(([k, v]) => k + " · " + v));
  return lines.join("\n");
}
function preview(resource: string, fields: Record<string, any>) {
  run(async () => {
    const result = await call("edit", { resource, fields });
    if (
      !confirm(
        describe(resource, result.summary) + "\n" + t("Apply to gateway now?"),
      )
    )
      return;
    try {
      await call("edit/" + result.token, {});
    } catch {
      status.value = t("unknown");
      return;
    }
    if (["groups", "scenes", "schedules"].includes(resource))
      return verify(resource, fields);
    status.value = t("Submitted. Reload after completion to verify.");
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
    <summary>{{ t("Manage gateway") }}</summary>
    <button :disabled="busy" @click="open">
      {{ t("Reload") }}
    </button>
    <span role="status">{{ status || (busy ? " …" : "") }}</span>
    <template v-if="info">
      <p>
        {{ t(info.role) }} · {{ info.online ? "Online" : "Offline" }} ·
        {{ info.delegated ? "HA / Noise" : t("Manual") }} ·
        {{ info.transport === "https" ? "HTTPS" : "HTTP" }} ·
        {{ info.release?.version }}
      </p>
      <button
        v-if="mesh && ['operator', 'admin'].includes(info.role)"
        :disabled="busy || !canRetry(mesh)"
        @click="
          run(async () => {
            status = await retryMissing(p, t, mesh);
            mesh.retry = 0;
          })
        "
      >
        {{ t("retryMissing") }}
      </button>
      <fieldset :disabled="busy || info.role !== 'admin'">
        <template v-if="page === 1">
          <button
            @click="
              run(async () => {
                audit = await call('audit');
              })
            "
          >
            {{ t("audit") }} · UTC
          </button>
          <button
            @click="
              run(async () => {
                report = await call('resilience');
              })
            "
          >
            {{ t("resilience") }}
          </button>
          <article v-if="report">
            <p>
              {{ t("samples") }} {{ report.samples }} · Offline
              {{ report.offline }} · {{ t("restarts") }} {{ report.restarts }}
            </p>
            <p>
              Heap min {{ report.heap ?? "—" }} B · HTTP stack min
              {{ report.stack ?? "—" }} B · {{ t("alloc") }}
              {{ report.failures ?? "—" }}
            </p>
            <p v-for="(ok, id) in report.copies">
              {{ new Date(Number(id) / 1e6).toLocaleString() }} ·
              {{ ok ? "✓" : "✗" }}
            </p>
          </article>
          <details v-if="audit.length" open>
            <summary>{{ audit.length }}</summary>
            <p v-for="row in audit">{{ row.join(" · ") }}</p>
          </details>
          <aside
            v-if="
              !info.restricted ||
              info.release?.locked ||
              info.transport === 'http'
            "
          >
            <p v-if="!info.restricted">{{ t("roles") }}</p>
            <p v-if="info.release?.locked">{{ t("factory") }}</p>
            <p v-if="info.transport === 'http'">{{ t("http") }}</p>
          </aside>
          <label
            >{{ t("Project") }}
            <input v-model.trim="info.settings.project" maxlength="64"
          /></label>
          <label
            >{{ t("Network") }}
            <input v-model.trim="info.settings.network" maxlength="64"
          /></label>
          <label
            v-for="(label, key) in {
              journal: 'Journal',
              profile_writes: t('Allow profile writes'),
              automatic_backup: t('Daily backup'),
              https: 'HTTPS',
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
          <label v-if="info.settings.https"
            >gateway.pem<textarea
              v-model.trim="info.settings.certificate"
              maxlength="4096"
            ></textarea>
          </label>
          <label v-if="info.paired"
            ><input type="checkbox" v-model="clear" />{{
              t("Clear local pairing")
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
            {{ t("Save") }}
          </button>
          <template v-if="info.access">
            <button
              v-for="a in ['rotate', 'revoke']"
              @click="
                submit(
                  'access/' + a,
                  {},
                  a + ' · ' + t('Change access? Allow 45 seconds.'),
                )
              "
            >
              {{ a === "rotate" ? t("Rotate access") : t("Revoke access") }}
            </button>
          </template>
          <h3>{{ t("Local backups") }}</h3>
          <Recovery :base="base" :lang="lang" :snapshots="info.snapshots" />
          <button @click="submit('backup')">
            {{ t("Back up now") }}
          </button>
          <article v-for="id in info.snapshots">
            {{ new Date(Number(id) / 1e6).toLocaleString() }}
            <a
              v-for="part in ['archive', 'editor', 'configuration']"
              :href="base + 'snapshot/' + id + '/' + part"
              :download="
                id + '-' + part + (part === 'archive' ? '.lpcfg' : '.json')
              "
              >{{ t(part) }}</a
            >
            <button
              @click="
                submit(
                  'snapshot/' + id + '/restore',
                  {},
                  t('Replace local profiles and neighbors?'),
                )
              "
            >
              {{ t("Restore profiles and neighbors") }}
            </button>
          </article>
        </template>
        <template v-if="page === 10 && info.release">
          <p v-if="info.release.locked">
            {{ t("Change the gateway factory password first.") }}
          </p>
          <button v-else @click="preview('release', {})">
            {{ t("Check gateway update") }}
          </button>
        </template>
        <template v-if="page === 7 && info.lab">
          <p v-if="devices.length">
            {{
              t(
                "Test network only. Reset removes the lamp. Provision its replacement separately.",
              )
            }}
          </p>
          <button
            v-for="d in devices"
            @click="preview('remove', { address: d.address, uuid: d.uuid })"
          >
            {{ t("Reset") }} {{ d.address }} · {{ d.uuid }}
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
              {{ t("Check neighbors") }}
            </button>
            <p v-for="link in links">
              {{ link.origin }} → {{ link.target }} · {{ link.address }} ·
              {{ t(link.state) }}
              <button
                v-if="link.fields"
                @click="preview('groups', link.fields)"
              >
                {{ t("Review LC link") }}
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
            />{{ t("Schedule") }}</label
          >
          <template v-if="!plan">
            <button :disabled="!!mesh.busy" @click="submit('scan')">
              {{ t("Scan members") }}
            </button>
            <p>
              Revision {{ mesh.revision }} ·
              {{ mesh.busy ? "…" : mesh.failed ? "⚠" : "✓" }}
            </p>
          </template>
          <label
            >{{ t("slot") }}
            <select v-model="slot" @change="select">
              <option v-for="i in group ? 16 : 32" :value="i - 1">
                {{ i - 1 }} ·
                {{
                  plan
                    ? plans.find((a) => a[0] === i - 1)?.[1][0]
                    : group
                      ? mesh.groups[i - 1]?.[0]
                      : mesh.definitions.find((a: any) => a[0] === i - 1)?.[1]
                }}
              </option>
            </select></label
          >
          <label>{{ t("name") }} <input v-model="name" maxlength="32" /></label>
          <template v-if="plan">
            <label
              ><input
                type="checkbox"
                v-model="schedule.enabled"
                :true-value="1"
                :false-value="0"
              />{{ t("Enabled") }}</label
            >
            <label v-for="(day, i) in t('Mo Tu We Th Fr Sa Su').split(' ')"
              ><input
                type="checkbox"
                :checked="!!(schedule.days & (1 << i))"
                @change="schedule.days ^= 1 << i"
              />{{ day }}</label
            >
            <label
              v-for="(choices, key) in {
                kind: t('Device Group Scene'),
                action: t('Auto On Off Brightness Scene'),
                solar: t('Time Sunrise Sunset'),
              }"
              >{{ t(key) }}
              <select
                v-model="schedule[key]"
                @change="key === 'kind' && switchKind()"
                :disabled="key === 'action' && schedule.kind === 2"
              >
                <option
                  v-for="(c, i) in choices.split(' ')"
                  :value="i"
                  :disabled="key === 'action' && i === 4 && schedule.kind !== 2"
                >
                  {{ c }}
                </option>
              </select></label
            >
            <label
              >{{ t("targets") }}
              <select v-model="schedule.slot">
                <option v-for="place in places" :value="place[0]">
                  {{ place[1] }} · #{{ place[0] }}
                </option>
              </select></label
            >
            <label v-if="schedule.action === 3"
              >{{ t("brightness") }} %
              <input
                type="number"
                min="1"
                max="100"
                v-model.number="schedule.brightness"
            /></label>
            <label v-if="!schedule.solar"
              >{{ t("time") }} <input type="time" v-model="clock"
            /></label>
            <template v-else>
              <label
                >{{ t("offset") }}
                <input
                  type="number"
                  min="-360"
                  max="360"
                  v-model.number="schedule.offset"
              /></label>
              <label v-for="key in ['lat', 'lon'] as const"
                >{{ t(key === "lat" ? "latitude" : "longitude") }} °
                <input
                  type="number"
                  step="0.001"
                  :value="schedule[key] / 1000"
                  @change="
                    schedule[key] = Math.round(
                      ($event.target as HTMLInputElement).valueAsNumber * 1000,
                    )
                  "
                />
              </label>
            </template>
            <button
              v-if="plans.some((a) => a[0] === slot)"
              @click="preview('schedules', { index: slot, remove: 1 })"
            >
              {{ t("Delete") }}
            </button>
          </template>
          <template v-else>
            <label
              >{{ t("Action") }}
              <select v-model="action" @change="level = 0">
                <option
                  :value="op"
                  v-for="op in (group
                    ? 'save apply remove restore mode dim forget'
                    : 'create continue rename targets overwrite recall delete discard'
                  ).split(' ')"
                >
                  {{ t(op) }}
                </option>
              </select></label
            >
            <label v-if="!group || action === 'save'"
              >{{ group ? t("Group address") : t("Scene number") }}
              <input type="number" v-model.number="value"
            /></label>
            <template v-if="group">
              <template v-if="action === 'save'">
                <label
                  ><input type="checkbox" v-model="adopt" />{{
                    t("Adopt existing address")
                  }}</label
                >
                <article v-for="m in mesh.members">
                  {{ m.address }}
                  <label v-for="(r, k) in t('Motion LC Light Scene').split(' ')"
                    ><input
                      type="checkbox"
                      :checked="!!(roles[m.id] & (1 << k))"
                      @change="toggleRole(m.id, k)"
                    />{{ r }}</label
                  >
                </article>
              </template>
              <label v-else-if="action === 'mode'"
                >{{ t("mode") }}
                <select v-model="level">
                  <option
                    v-for="(v, i) in t('Auto On Off Brightness Scene')
                      .split(' ')
                      .slice(0, 3)"
                    :value="i"
                  >
                    {{ v }}
                  </option>
                </select></label
              >
              <label v-else-if="action === 'dim'"
                >{{ t("brightness") }} · 0–65535
                <input type="number" min="0" max="65535" v-model.number="level"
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
                    {{ t(v) }}
                  </option>
                </select>
                <p v-if="model === 2">
                  {{ t("Publication") }} → {{ member?.publication }}
                </p>
              </template>
            </template>
            <label v-else v-for="m in mesh.members"
              ><input type="checkbox" v-model="targets" :value="m.id" />{{
                m.address
              }}</label
            >
          </template>
          <button
            :disabled="
              plan
                ? !name.trim() ||
                  !schedule.days ||
                  !places.some((r: any) => r[0] === schedule.slot)
                : !!mesh.busy ||
                  (group &&
                    ['apply', 'remove', 'restore'].includes(action) &&
                    !member)
            "
            @click="edit"
          >
            {{ t("Preview") }}
          </button>
        </template>
      </fieldset>
    </template>
  </details>
</template>
<style scoped>
aside {
  padding: 0.4rem 1rem;
  border-inline-start: 4px solid #d99319;
  background: #d9931914;
}
aside p {
  margin: 0.5rem 0;
}
[role="status"] {
  font-weight: 600;
}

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
