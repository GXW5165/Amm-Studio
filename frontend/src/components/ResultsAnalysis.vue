<script setup lang="ts">
import { computed, ref, toRefs } from "vue";
import LabChart from "./LabChart.vue";
import { fmt, labels, timeUnits, type Entry, type Run, type Task } from "../lab";
const props = defineProps<{ visible: boolean; account: string; runs: Entry[]; more: boolean; busy: boolean; active?: Run; other?: Run;
  current: number; baseline: number; task: Task; results: (id: number, comparison?: number) => Promise<void> }>();
const { active, other, current } = toRefs(props);
const emit = defineEmits<{ reuse: [run: Run]; more: []; emptyAction: [] }>();
function printReport() {
  window.print();
}
const chartMetrics = [
  {field: "spot_price", label: "池内现货价", unit: "Y / X"},
  {field: "slippage_pct", label: "成交滑点", unit: "%"},
  {field: "reserve_x", label: "X 储备", unit: "X"},
  {field: "reserve_y", label: "Y 储备", unit: "Y"},
  {field: "invariant_after", label: "储备乘积", unit: "X × Y"},
] as const;
const chartMetric = ref(0);
const chartChoice = computed(() => chartMetrics[chartMetric.value]!);
const chartSeries = computed(() => [active.value, other.value].filter(run => run !== undefined)
  .map(run => run.records.map(record => {
    const value = record[chartChoice.value.field];
    return typeof value === "number" ? value : Number.NaN;
  })));
const chartHasData = computed(() => chartSeries.value.some(series => series.some(Number.isFinite)));
function pairName(direction: unknown) {
  if (direction === "x_to_y") return "X → Y";
  if (direction === "y_to_x") return "Y → X";
  return "—";
}
const aligned = computed(() => {
  const a = active.value?.records,
    b = other.value?.records;
  return (
    a &&
    b &&
    a.length === b.length &&
    a.every((e, i) =>
      ["event_id", "timestamp", "user_id", "event_type", "direction"].every(
        (k) => e[k] === b[i]?.[k],
      ),
    )
  );
});
const metrics = [
  ["impermanent_loss_pct", "无常损失 · %"],
  ["total_fees_in_y", "手续费收入 · Y"],
  ["average_slippage_pct", "平均滑点 · %"],
  ["final_pool_value_in_y", "最终池价值 · Y"],
] as const;
function csv() {
  const rows = active.value?.records;
  if (!rows?.length) return;
  const fields = Object.keys(rows[0]!);
  const quote = (v: unknown) =>
    '"' +
    (typeof v === "number" ? String(v) : String(v ?? "").replace(/^[=+@-]/, "'$&")).replaceAll(
      '"',
      '""',
    ) +
    '"';
  const text = [fields, ...rows.map((r) => fields.map((k) => r[k]))]
    .map((r) => r.map(quote).join(","))
    .join("\r\n");
  const url = URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "amm-" + current.value + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
</script>
<template>
  <section v-if="visible">
    <div class="heading">
      <div>
        <h1>结果分析</h1>
        <p>回看交易明细，比较不同实验条件下的结果。</p>
      </div>
      <div v-if="active" class="actions result-actions" role="group" aria-label="实验结果操作">
        <button :disabled="!active.records.length" @click="csv">CSV</button><a :href="'/api/runs/' + current + '/excel'">Excel</a
        ><button @click="printReport">打印 / PDF</button
        ><button
          @click="emit('reuse', active)"
        >
          复用参数
        </button>
      </div>
    </div>
    <article class="run-selector">
      <div v-if="runs.length" class="fields">
        <label
          >当前实验<select
            :value="current"
            @change="task(() => results(Number(($event.target as HTMLSelectElement).value)))"
          >
            <option disabled value="0">选择实验</option>
            <option v-for="r in runs" :value="r.id" :key="r.id">
              #{{ r.id }} · {{ r.name }} · {{ r.created }} UTC
            </option>
          </select></label
        ><label
          >对照实验<select
            :disabled="!current"
            :value="baseline"
            @change="
              task(() => results(current, Number(($event.target as HTMLSelectElement).value)))
            "
          >
            <option value="0">不比较</option>
            <option v-for="r in runs.filter((r) => r.id !== current)" :value="r.id" :key="r.id">
              #{{ r.id }} · {{ r.name }}
            </option>
          </select></label
        >
      </div>
      <template v-else><p>{{ account ? "运行一次实验后，可在这里查看结果。" : "登录后可以查看已运行的实验。" }}</p>
      <button class="empty-action" @click="emit('emptyAction')">{{ account ? "去设计实验" : "登录查看结果" }}</button></template>
      <button v-if="more" :disabled="busy" @click="emit('more')">加载更多实验</button>
    </article>
    <template v-if="active"
      ><article>
        <h2>{{ active.title }}</h2>
        <p>
          当前实验 · 储备 {{ active.spec.depth }} 倍 · 费率 {{ active.spec.fee_pct }}% · 订单
          {{ active.spec.order_scale }} 倍
        </p>
        <p v-if="other">
          对照 · {{ other.title }} · 储备 {{ other.spec.depth }} 倍 · 费率
          {{ other.spec.fee_pct }}%
        </p>
        <p v-if="other && (active.model_version ?? 1) !== (other.model_version ?? 1)" class="notice">
          两次运行的模型版本不同，指标计算口径可能有差异。要比较参数影响，请复用历史参数后重新运行。
        </p>
        <div class="stats">
          <div v-for="[k, label] in metrics" :key="k">
            <small>{{ label }}</small><b>{{ fmt(active.summary[k]) }}</b
            ><em v-if="other">对照 {{ fmt(other.summary[k]) }}</em>
          </div>
        </div>
        <div class="analysis-chart">
          <div class="analysis-chart-header">
            <h3>运行轨迹 <span class="print-metric">{{ chartChoice.label }} · </span><span>{{ chartChoice.unit }}</span></h3>
            <label>绘图指标
              <select v-model.number="chartMetric">
                <option v-for="(metric, i) in chartMetrics" :key="metric.field" :value="i">{{ metric.label }}</option>
              </select>
            </label>
          </div>
          <p class="chart-legend">
            <span>当前实验</span>
            <span v-if="other" class="reference">对照实验</span>
          </p>
          <LabChart v-if="chartHasData" :series="chartSeries" :x-range="[0, 100]" :unit="chartChoice.label + '，横轴为事件进度百分比'" />
          <p v-if="chartHasData" class="axis-label">事件进度 %</p>
          <p v-else class="metric-note">当前所选实验没有这个指标的有效数据。</p>
        </div>
        <details class="model-details">
          <summary>指标口径和模型版本</summary>
          <p>时间单位为 {{ timeUnits[active.spec.time_unit ?? 'step'] }}。滑点按成交均价相对成交前池价计算，含手续费。</p>
          <p>无常损失为池初末价格的理论基准。参与者盈亏按期末池价折算，手续费估计已经包含在相应的池内资产里。</p>
          <p v-if="active.depth_at_2pct">期末 2% 滑点时最多输入 {{ fmt(active.depth_at_2pct.x_to_y) }} X 或 {{ fmt(active.depth_at_2pct.y_to_x) }} Y。</p>
          <p>当前模型版本 {{ active.model_version ?? 1 }}<template v-if="other"> · 对照版本 {{ other.model_version ?? 1 }}</template>。</p>
        </details>
      </article>
      <article>
        <h2>参与者收益</h2>
        <p>总盈亏按期末池价比较钱包与 LP 仓位的合计价值。增减流动性会在两者间转移本金。</p>
        <div class="scroll">
          <table>
            <thead>
              <tr>
                <th>参与者</th>
                <th>期末总价值 · Y</th>
                <th>总盈亏 · Y</th>
                <th>LP 仓位 · Y</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(wallet, user) in active.summary.user_pnl" :key="user">
                <td>{{ user }}</td>
                <td>{{ fmt(wallet.final_total_value_in_y) }}</td>
                <td>{{ fmt(wallet.total_pnl_in_y) }}</td>
                <td>{{ fmt(wallet.lp_position_value_in_y) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </article>
      <article>
        <h2>逐笔事件</h2>
        <p v-if="other && !aligned">两次运行的事件序列不同，下表显示当前实验。</p>
        <div class="scroll">
          <table>
            <thead>
              <tr>
                <th
                  v-for="h in [
                    '时间',
                    '参与者',
                    '事件',
                    '方向',
                    '输入量',
                    '输出量',
                    '滑点 %',
                    '现货价',
                    '套利毛利 · Y',
                  ]"
                  :key="h"
                >
                  {{ h }}
                </th>
                <th v-if="aligned">对照输出量</th>
                <th v-if="aligned">对照滑点 %</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(e, i) in active.records" :key="i">
                <td>{{ e.timestamp }}</td>
                <td>{{ e.user_id }}</td>
                <td>{{ labels[String(e.event_type)] }}</td>
                <td>{{ pairName(e.direction) }}</td>
                <td>{{ fmt(e.amount_in) }}</td>
                <td>{{ fmt(e.amount_out) }}</td>
                <td>{{ fmt(e.slippage_pct) }}</td>
                <td>{{ fmt(e.spot_price) }}</td>
                <td>{{ fmt(e.arbitrage_profit) }}</td>
                <td v-if="aligned">{{ fmt(other?.records[i]?.amount_out) }}</td>
                <td v-if="aligned">{{ fmt(other?.records[i]?.slippage_pct) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </article></template
    >
  </section>
</template>
