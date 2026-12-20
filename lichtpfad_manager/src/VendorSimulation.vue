<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { translate } from "./managerText";
const p = defineProps<{
  lang: string;
  request: (path: string, body?: unknown) => Promise<any>;
}>();
const t = (key: string) => translate(p.lang, key);
type Property = {
  field: number;
  name: string;
  minimum: number;
  maximum: number;
  codec: string;
  encodable: boolean;
  min_count?: number;
  max_count?: number;
};
type Value = number | number[];
type Review = {
  field: number;
  before: Value;
  target: Value;
  restore: boolean;
  session: string;
  token: string;
  get: string;
  set: string;
};
const fields = ref<Property[]>([]);
const field = ref(0),
  source = ref("0"),
  requested = ref("1"),
  drop = ref(false);
const chosen = computed(() =>
  fields.value.find((f) => f.field === field.value),
);
const busy = ref(false),
  failed = ref(false),
  review = ref<Review>(),
  session = ref(""),
  status = ref(""),
  actual = ref<Value>();
const isList = computed(() => chosen.value?.codec === "address_list");
function parse(input: string): Value | undefined {
  const property = chosen.value;
  if (!property) return;
  const items = isList.value ? (input.trim() ? input.split(",") : []) : [input];
  if (
    items.length < (property.min_count ?? 1) ||
    items.length > (property.max_count ?? 1)
  )
    return;
  if (items.some((item) => !/^\d+$/.test(item.trim()))) return;
  const values = items.map(Number);
  if (
    new Set(values).size !== values.length ||
    values.some(
      (v) =>
        !Number.isSafeInteger(v) ||
        v < property.minimum ||
        v > property.maximum,
    )
  )
    return;
  return isList.value ? values : values[0];
}
function same(a: Value, b: Value) {
  return JSON.stringify(a) === JSON.stringify(b);
}
function display(value?: Value) {
  return Array.isArray(value) ? "[" + value.join(", ") + "]" : value;
}
const before = computed(() => parse(String(source.value)));
const target = computed(() => parse(String(requested.value)));
const valid = computed(
  () =>
    before.value !== undefined &&
    target.value !== undefined &&
    !same(before.value, target.value),
);
const base = "api/simulation/vendor/";
function reset() {
  session.value = "";
  review.value = undefined;
  status.value = "";
  failed.value = false;
  actual.value = undefined;
}
function select() {
  if (!chosen.value) return;
  source.value = isList.value ? "1, 4660" : String(chosen.value.minimum);
  requested.value = isList.value
    ? "4660, 1, 32767"
    : String(chosen.value.maximum);
}
async function run(action: "catalog" | "preview" | "confirm" | "restore") {
  if (busy.value) return;
  busy.value = true;
  failed.value = false;
  const plan = review.value;
  try {
    const body =
      action === "catalog"
        ? undefined
        : action === "preview"
          ? {
              field: field.value,
              before: before.value,
              target: target.value,
              drop_reply: drop.value,
            }
          : action === "confirm"
            ? { session: session.value, token: plan?.token }
            : { session: session.value };
    const result = await p.request(base + action, body);
    if (result.simulation !== true) throw Error();
    if (action === "catalog") {
      fields.value = result.fields.filter(
        (f: Property) => f.encodable === true,
      );
      field.value = fields.value[0].field;
      select();
      return;
    }
    if (result.field !== field.value) throw Error();
    if (action === "confirm") {
      if (!plan || result.restore !== plan.restore) throw Error();
      const ok = result.verified === true && same(result.actual, plan.target);
      status.value = ok
        ? plan.restore
          ? "demoRestored"
          : "demoVerify"
        : "demoLost";
      actual.value = ok ? result.actual : undefined;
      review.value = undefined;
      return;
    }
    const undo = action === "restore";
    if (
      undo &&
      result.restore === true &&
      result.verified === true &&
      same(result.actual, before.value!)
    ) {
      status.value = "demoRestored";
      actual.value = result.actual;
      return;
    }
    if (
      result.restore !== undo ||
      !same(result.before, (undo ? target.value : before.value)!) ||
      !same(result.target, (undo ? before.value : target.value)!) ||
      !result.token ||
      !result.session ||
      (undo && result.session !== session.value)
    )
      throw Error();
    review.value = result;
    session.value = result.session;
  } catch {
    failed.value = true;
    if (action === "confirm") {
      review.value = undefined;
      status.value = "demoLost";
      actual.value = undefined;
    }
  } finally {
    busy.value = false;
  }
}
onMounted(() => run("catalog"));
</script>
<template>
  <article class="vendor-demo">
    <strong>{{ t("demoOnly") }}</strong>
    <p>{{ t("demoScope") }}</p>
    <fieldset :disabled="busy || !!session">
      <label
        >{{ t("demoField") }}
        <select v-model="field" @change="select">
          <option v-for="f in fields" :key="f.field" :value="f.field">
            {{ f.field }} · {{ f.name }}
          </option>
        </select>
      </label>
      <p v-if="chosen">
        {{ chosen.codec }} · {{ chosen.minimum }} – {{ chosen.maximum }}
      </p>
      <p v-if="isList">
        {{ t("demoList") }} ({{ chosen?.min_count }}–{{ chosen?.max_count }})
      </p>
      <div class="line">
        <label
          >{{ t("demoOriginal")
          }}<input
            type="text"
            :inputmode="isList ? 'text' : 'numeric'"
            maxlength="48"
            v-model="source"
        /></label>
        <label
          >{{ t("demoTarget")
          }}<input
            type="text"
            :inputmode="isList ? 'text' : 'numeric'"
            maxlength="48"
            v-model="requested"
        /></label>
      </div>
      <label
        ><input type="checkbox" v-model="drop" /> {{ t("demoDrop") }}</label
      >
      <button :disabled="!valid" @click="run('preview')">
        {{ t("demoPreview") }}
      </button>
    </fieldset>
    <p v-if="failed" role="alert">{{ t("demoFailed") }}</p>
    <p v-if="status" role="status">
      {{ t(status) }} <strong>{{ display(actual) }}</strong>
    </p>
    <div v-if="review">
      <p>
        <strong
          >{{ chosen?.name }} · {{ display(review.before) }} →
          {{ display(review.target) }}</strong
        >
      </p>
      <p>
        <code>SET {{ review.set }}</code> · <code>GET {{ review.get }}</code>
      </p>
      <p>{{ t("demoDuration") }}</p>
      <button :disabled="busy" @click="run('confirm')">
        {{ t(review.restore ? "demoRestore" : "demoCommit") }}
      </button>
    </div>
    <button
      v-else-if="session && status !== 'demoRestored'"
      :disabled="busy"
      @click="run('restore')"
    >
      {{ t("demoUndo") }}
    </button>
    <button v-if="session" :disabled="busy" @click="reset">
      {{ t("demoNew") }}
    </button>
    <button
      v-if="failed && !fields.length"
      :disabled="busy"
      @click="run('catalog')"
    >
      {{ t("demoNew") }}
    </button>
  </article>
</template>
<style scoped>
.vendor-demo {
  max-width: 42rem;
  overflow-wrap: anywhere;
}
.vendor-demo select,
.vendor-demo input {
  max-width: 100%;
  min-width: 0;
}
.vendor-demo label {
  display: block;
  min-width: 0;
  margin-bottom: 0.6rem;
}
</style>
