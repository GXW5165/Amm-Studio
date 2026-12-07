<script setup lang="ts">
import { computed, ref } from "vue";
import LabChart from "./LabChart.vue";
import { api, fmt, labels, timeUnits, type Spec, type Scene, type TimeUnit, type EventRow, type Task } from "../lab";
const { scenes, scene, authorized, results, notify, refresh } = defineProps<{
  visible: boolean; scenes: Record<string, Scene>; scene: (key: string) => void;
  authorized: (fn: () => Promise<void>, label: string) => boolean;
  results: (id: number, comparison?: number) => Promise<void>; notify: (message: string, error?: boolean) => void;
  refresh: () => Promise<void>; task: Task; busy: boolean; pending: string;
}>();
const spec = defineModel<Spec>("spec");
const parent = defineModel<number | null>("parent", { required: true });
const savedSpec = defineModel<string>("savedSpec", { required: true });
const editor = defineModel<string>("editor", { required: true });
const actorName = ref("");
const matchesVersion = computed(() => !!parent.value && JSON.stringify(spec.value) === savedSpec.value);
const sweepField = ref("depth"),
  sweepValues = ref("1, 2");
async function sweep() {
  if (!authorized(sweep, "批量运行")) return;
  const entries = sweepValues.value.split(/[,，]/).map(value => value.trim());
  if (entries.some(value => !value || !Number.isFinite(Number(value)))) {
    throw Error("每个取值都须为数字，请检查逗号之间的内容。");
  }
  const values = entries.map(Number);
  const r = await api<{ ids: number[] }>("sweep", {
    field: sweepField.value,
    values,
    spec: spec.value,
  });
  await refresh();
  await results(r.ids.at(-1)!, r.ids[0]);
  notify("已完成 " + r.ids.length + " 组实验");
}
const keys: Record<string, string[]> = {
  swap: ["amount_in"],
  add_liquidity: ["amount_x", "amount_y"],
  remove_liquidity: ["lp_share"],
  arbitrage: ["market_price", "max_amount"],
};
const captions: Record<string, string> = {
  amount_in: "输入量",
  amount_x: "X 数量",
  amount_y: "Y 数量",
  lp_share: "LP 份额",
  market_price: "市场价格",
  max_amount: "最大交易量",
};
async function execute() {
  if (!authorized(execute, "运行实验")) return;
  const input = matchesVersion.value ? { plan_id: parent.value } : spec.value;
  const r = await api<{ id: number }>("runs", input);
  await refresh();
  await results(r.id);
}
async function save() {
  if (!authorized(save, "保存方案")) return;
  const snapshot = JSON.stringify(spec.value);
  const p = await api<{ id: number }>("plans", { ...spec.value, parent: parent.value });
  savedSpec.value = snapshot;
  parent.value = p.id;
  await refresh();
  notify("已保存方案版本 #" + p.id);
}
function changeEvent(e: EventRow, type: string) {
  const base = { timestamp: e.timestamp ?? 0, user_id: e.user_id ?? "", event_type: type };
  Object.keys(e).forEach((k) => delete e[k]);
  Object.assign(e, base);
  for (const k of keys[type] || []) e[k] = k === "market_price" ? 1 : 10;
  if (type === "swap") e.direction = "x_to_y";
}
function addEvent() {
  const s = spec.value;
  if (!s) return;
  const e: EventRow = {
    timestamp: 1 + Number(s.events.at(-1)?.timestamp || 0),
    user_id: Object.keys(s.actors)[0] || "",
  };
  changeEvent(e, "swap");
  s.events.push(e);
}
function addActor() {
  const s = spec.value,
    k = actorName.value.trim();
  if (
    !s ||
    !k ||
    Object.hasOwn(s.actors, k) ||
    ["__proto__", "constructor", "prototype"].includes(k)
  ) {
    notify("请填写未使用的参与者名称", true);
    return;
  }
  s.actors[k] = { balance_x: 1000, balance_y: 1000 };
  actorName.value = "";
}
const triggerPct = ref(1);
const maxTrade = ref(100);
async function importPrices(event: Event) {
  const input = event.target as HTMLInputElement,
    file = input.files?.[0];
  input.value = "";
  if (file) await applyPrices(file);
}
async function applyPrices(file: File) {
  if (!spec.value || !authorized(() => applyPrices(file), "导入行情")) return;
  if (file.size > 400000) throw Error("CSV 须小于 400 KB");
  const r = await api<{ events: EventRow[] }>("price-events", { csv: await file.text(), trigger_pct: triggerPct.value, max_trade: maxTrade.value });
  spec.value.events = r.events;
  spec.value.actors.backtester = { balance_x: 10000, balance_y: 10000 };
  notify("已根据价格变化生成 " + r.events.length + " 笔交易");
  editor.value = "事件";
}
const preview = computed(() => {
  const s = spec.value;
  if (!s) return [];
  const x = s.reserve_x * s.depth,
    y = s.reserve_y * s.depth;
  return Array.from({ length: 61 }, (_, i) => (y * x) / (x * (0.6 + i * 0.02)));
});
</script>
<template>
  <section v-if="visible && spec">
    <div class="heading">
      <div>
        <h1>实验工作台</h1>
        <p>
          {{ scenes[spec.scene]?.label }} <span v-if="parent">· 版本 #{{ parent }}</span>
        </p>
      </div>
      <button class="primary run-button" :disabled="busy" @click="task(execute, 'run')">
        {{ pending === 'run' ? "运行中…" : "运行实验" }} <span aria-hidden="true">→</span>
      </button>
    </div>
    <div class="grid">
      <article class="inspector">
        <h2>实验参数</h2>
        <div class="segment">
          <button
            v-for="t in ['参数', '参与者', '事件']"
            :key="t"
            :class="{ selected: t === editor }"
            :aria-pressed="editor === t"
            @click="editor = t"
          >
            {{ t }}
          </button>
        </div>
        <div :key="editor" class="editor-body" role="region" :aria-label="editor + '编辑区'">
          <div v-if="editor === '参数'" class="fields">
            <label
              >场景模板<select
                :value="spec.scene"
                @change="scene(($event.target as HTMLSelectElement).value)"
              >
                <option v-for="(v, k) in scenes" :key="k" :value="k">{{ v.label }}</option>
              </select></label
            ><label>实验名称<input v-model="spec.title" maxlength="80" /></label>
            <label>初始储备 X<input type="number" v-model.number="spec.reserve_x" min="0" /></label
            ><label>初始储备 Y<input type="number" v-model.number="spec.reserve_y" min="0" /></label
            ><label>储备倍数<input type="number" v-model.number="spec.depth" step=".25" /></label
            ><label
              >手续费（%）<input type="number" v-model.number="spec.fee_pct" step=".05" /></label
            ><label
              >兑换订单倍率<input type="number" v-model.number="spec.order_scale" step=".1"
            /></label>
          </div>
          <div v-if="editor === '参与者'">
            <div class="wallet" v-for="(w, k) in spec.actors" :key="k">
              <b>{{ k }}</b><label>X 余额<input type="number" v-model.number="w.balance_x" /></label
              ><label>Y 余额<input type="number" v-model.number="w.balance_y" /></label>
            </div>
            <div class="actions">
              <input placeholder="新参与者名称" v-model="actorName" /><button @click="addActor">
                添加
              </button>
            </div>
          </div>
          <div v-if="editor === '事件'" class="event-editor">
            <label>时间字段单位
              <select :value="spec.time_unit ?? 'step'" @change="spec.time_unit = ($event.target as HTMLSelectElement).value as TimeUnit">
                <option v-for="(label, id) in timeUnits" :key="id" :value="id">{{ label }}</option>
              </select>
            </label>
            <p class="metric-note">事件序号只决定次序。选择实际时间单位后才能计算时长。</p>
            <div class="actions">
              <button @click="addEvent">＋ 添加事件</button
              >
            </div>
            <details>
              <summary>从行情 CSV 生成订单</summary>
              <div class="fields">
                <label>价格变化阈值 %<input type="number" min=".01" max="100" step=".01" v-model.number="triggerPct" /></label>
                <label>单笔输入上限<input type="number" min="1" max="10000" step="any" v-model.number="maxTrade" /></label>
              </div>
              <p class="metric-note">CSV 需包含 timestamp 和 price_y_per_x。导入会替换当前事件。</p>
              <label class="upload">选择价格 CSV
                <input type="file" accept=".csv" @change="task(() => importPrices($event))" />
              </label>
            </details>
            <div class="timeline">
              <details v-for="(e, i) in spec.events" :key="i">
                <summary>
                  {{ i + 1 }} · {{ labels[e.event_type!] }} · {{ e.user_id }}
                  <span>t = {{ e.timestamp }}</span>
                </summary>
                <div class="fields">
                  <label
                    >事件<select
                      :value="e.event_type"
                      @change="changeEvent(e, ($event.target as HTMLSelectElement).value)"
                    >
                      <option v-for="(v, k) in labels" :key="k" :value="k">{{ v }}</option>
                    </select></label
                  ><label
                    >参与者<select v-model="e.user_id">
                      <option v-for="(_, k) in spec.actors" :key="k">{{ k }}</option>
                    </select></label
                  ><label>时间<input type="number" v-model.number="e.timestamp" /></label
                  ><label v-if="e.event_type === 'swap'"
                    >方向<select v-model="e.direction">
                      <option value="x_to_y">X → Y</option>
                      <option value="y_to_x">Y → X</option>
                    </select></label
                  ><label v-for="k in keys[e.event_type!]" :key="k"
                    >{{ captions[k] }}<input type="number" step="any" v-model.number="e[k]"
                  /></label>
                </div>
                <button @click="spec.events.splice(i, 1)">移除此事件</button>
              </details>
            </div>
          </div>
          <details>
            <summary>批量参数实验</summary>
            <div class="fields">
              <label
                >变化的参数<select v-model="sweepField">
                  <option value="depth">储备倍数</option>
                  <option value="fee_pct">手续费 %</option>
                  <option value="order_scale">订单倍率</option>
                </select></label
              ><label>取值（逗号分隔）<input v-model="sweepValues" /></label>
            </div>
            <button :disabled="busy" @click="task(sweep)">运行并比较</button>
          </details>
        </div>
        <div class="foot">
          <button :disabled="busy || matchesVersion" @click="task(save, 'save')">{{ pending === 'save' ? "保存中…" : matchesVersion ? "已保存" : "保存方案版本" }}</button>
          <span v-if="parent">{{ matchesVersion ? "版本" : "已修改 · 基于" }} #{{ parent }}</span>
        </div>
      </article>
      <article class="pool">
        <div class="pool-heading">
          <div>
            <h2>恒定乘积曲线</h2>
            <p>X × Y = k · 圆点标出初始储备</p>
          </div>
          <div class="quote">
            <small>初始现货价</small>
            <div class="big">{{ fmt(spec.reserve_y / spec.reserve_x) }} <em>Y / X</em></div>
          </div>
        </div>
        <p class="axis-label chart-axis">Y 储备</p>
        <LabChart
          class="pool-chart" :marker-index="20"
          :series="[preview]"
          :x-range="[spec.reserve_x * spec.depth * 0.6, spec.reserve_x * spec.depth * 1.8]"
          unit="恒定乘积曲线，横轴 X 储备，纵轴 Y 储备"
        />
        <div class="axis-label">X 储备</div>
        <div class="stats pool-stats">
          <div>
            <small>初始 X 储备</small><b>{{ fmt(spec.reserve_x * spec.depth) }}</b>
          </div>
          <div>
            <small>初始 Y 储备</small><b>{{ fmt(spec.reserve_y * spec.depth) }}</b>
          </div>
          <div>
            <small>计划事件</small><b>{{ spec.events.length }}</b>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>
