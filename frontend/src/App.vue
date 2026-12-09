<script setup lang="ts">
import { type Ref, ref, watch, nextTick, onMounted, onBeforeUnmount } from "vue";
import { api, PAGE_SIZE, splitPage, refreshPageRange, type Scene, type Spec, type Entry, type Run, type Plan } from "./lab";
import { useNotice } from "./composables/useNotice";
import { useAuth } from "./composables/useAuth";
import AuthDialog from "./components/AuthDialog.vue";
import DesignWorkspace from "./components/DesignWorkspace.vue";
import PlansLibrary from "./components/PlansLibrary.vue";
import ResultsAnalysis from "./components/ResultsAnalysis.vue";

const scenes = ref<Record<string, Scene>>({});
const spec = ref<Spec>();
const parent = ref<number | null>(null), savedSpec = ref(""), editor = ref("参数");
const busy = ref(false), pending = ref("");
const plans = ref<Plan[]>([]), runs = ref<Entry[]>([]);
const active = ref<Run>(), other = ref<Run>(), current = ref(0), baseline = ref(0);
const { msg, isError, dismiss, notify } = useNotice();
const session = useAuth(refresh, notify);
const { account, authorized, openAuth, authDialog, authError } = session;
const pages = { "设计": "design", "方案库": "plans", "结果分析": "results" } as const;
type Page = keyof typeof pages;
function pageFromHash(): Page {
  return (Object.keys(pages) as Page[]).find(page => "#" + pages[page] === location.hash) ?? "设计";
}
const tab = ref<Page>(pageFromHash());
function navigate(page: Page) {
  if (page !== tab.value) location.hash = pages[page];
  tab.value = page;
}
function syncPage() { tab.value = pageFromHash(); }
watch(tab, async page => {
  document.title = page + " · AMM Studio";
  await nextTick();
  window.scrollTo(0, 0);
});
onMounted(() => window.addEventListener("hashchange", syncPage));
onBeforeUnmount(() => {
  window.removeEventListener("hashchange", syncPage);
});
function reloadAfterLogout() { window.location.reload(); }
const tabs = Object.keys(pages) as Page[];
function scene(key: string) {
  const s = scenes.value[key];
  if (!s) return;
  spec.value = {
    ...JSON.parse(JSON.stringify(s)),
    scene: key,
    title: s.label,
    depth: 1,
    fee_pct: s.fee_pct,
    order_scale: 1,
  };
  parent.value = null;
}
const morePlans = ref(false), moreRuns = ref(false);
async function loadPage<T extends { id: number }>(
  path: string, rows: Ref<T[]>, more: Ref<boolean>, append = false,
) {
  const fetchPage = (cursor?: number) =>
    api<T[]>(path + "?limit=" + (PAGE_SIZE + 1) + (cursor ? "&before_id=" + cursor : ""));
  const next = append
    ? splitPage(await fetchPage(rows.value.at(-1)?.id))
    : await refreshPageRange(fetchPage, rows.value);
  rows.value = append ? [...rows.value, ...next.rows] : next.rows;
  more.value = next.more;
}
async function refresh() {
  await Promise.all([loadPage("plans", plans, morePlans), loadPage("runs", runs, moreRuns)]);
}
function morePlanRows() { return task(() => loadPage("plans", plans, morePlans, true)); }
function moreRunRows() { return task(() => loadPage("runs", runs, moreRuns, true)); }
async function task(fn: () => Promise<void>, operation = "") {
  if (busy.value) return;
  busy.value = true;
  pending.value = operation;
  dismiss();
  try {
    await fn();
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    if (authDialog.value?.open) authError.value = detail;
    else notify(detail, true);
  } finally {
    busy.value = false;
    pending.value = "";
  }
}
async function results(id: number, comparison = 0) {
  const [a, b] = await Promise.all([
    api<Run>("runs/" + id),
    comparison ? api<Run>("runs/" + comparison) : Promise.resolve(undefined),
  ]);
  active.value = a;
  other.value = b;
  current.value = id;
  baseline.value = comparison;
  navigate("结果分析");
}
function emptyAction() {
  if (account.value) navigate("设计");
  else openAuth();
}
function editPlan(id: number) {
  return task(async () => {
    spec.value = await api<Spec>("plans/" + id);
    parent.value = id;
    savedSpec.value = JSON.stringify(spec.value);
    navigate("设计");
  });
}
function runPlan(id: number) {
  return task(async () => {
    const run = await api<{ id: number }>("runs", { plan_id: id });
    await refresh();
    await results(run.id);
  });
}
function reuse(run: Run) {
  spec.value = JSON.parse(JSON.stringify(run.spec));
  parent.value = run.plan_id;
  savedSpec.value = "";
  editor.value = "参数";
  navigate("设计");
}
onMounted(() =>
  task(async () => {
    scenes.value = await api("scenes");
    document.title = tab.value + " · AMM Studio";
    scene("default");
    account.value = (await api<{ name: string | null }>("account")).name || "";
    if (account.value) await refresh();
  }),
);
</script>
<template>
  <header>
    <div class="bar">
      <b class="brand">AMM Studio</b>
      <nav aria-label="实验台页面">
        <a v-for="t in tabs" :key="t" :href="'#' + pages[t]"
          :aria-current="tab === t ? 'page' : undefined">{{ t === "设计" ? "实验设计" : t }}</a>
      </nav>
      <div class="account-area">
        <template v-if="account">
          <button class="account-button" popovertarget="account-panel" aria-label="账户选项">
            <span class="avatar" aria-hidden="true">{{ account.slice(0, 1).toUpperCase() }}</span>
            <span class="account-name">{{ account }}</span><span class="account-chevron" aria-hidden="true"></span>
          </button>
          <div popover id="account-panel">
            <button :disabled="busy" @click="task(async () => { await api('auth/logout', {}); reloadAfterLogout(); })">退出登录</button>
          </div>
        </template>
        <button v-else class="login-trigger" @click="openAuth()">登录</button>
      </div>
    </div>
  </header>
  <main>
    <Transition name="feedback"><div v-if="msg" class="toast" :class="{ error: isError }">
      <span aria-hidden="true">{{ isError ? "!" : "✓" }}</span>
      <span :role="isError ? 'alert' : 'status'">{{ msg }}</span>
      <button aria-label="关闭提示" @click="dismiss">×</button>
    </div></Transition>
    <DesignWorkspace :visible="tab === '设计'" v-model:spec="spec" v-model:parent="parent"
      v-model:saved-spec="savedSpec" v-model:editor="editor" :scenes="scenes" :scene="scene"
      :authorized="authorized" :results="results" :notify="notify" :refresh="refresh"
      :task="task" :busy="busy" :pending="pending" />
    <PlansLibrary v-if="tab === '方案库'" :plans="plans" :busy="busy" :account="account"
      :more="morePlans" @more="morePlanRows" @edit="editPlan" @run="runPlan" @empty-action="emptyAction" />
    <ResultsAnalysis :visible="tab === '结果分析'" :account="account" :runs="runs" :active="active"
      :other="other" :current="current" :baseline="baseline" :task="task" :results="results"
      :more="moreRuns" :busy="busy" @more="moreRunRows" @reuse="reuse" @empty-action="emptyAction" />
  </main>
  <AuthDialog :session="session" :busy="busy" :task="task" />
</template>
