<script setup lang="ts">
import type { Plan } from "../lab";
defineProps<{ plans: Plan[]; more: boolean; busy: boolean; account: string }>();
const emit = defineEmits<{ edit: [id: number]; run: [id: number]; more: []; emptyAction: [] }>();
</script>
<template>
  <section>
    <div class="heading">
      <div>
        <h1>我的方案</h1>
        <p>打开历史版本继续编辑，或按当时的参数重新运行。</p>
      </div>
    </div>
    <article>
      <p v-if="!plans.length">
        还没有保存的方案。{{
          account ? "在实验设计页保存第一个版本。" : "登录后可以查看自己的方案。"
        }}
      </p>
      <button v-if="!plans.length" class="empty-action" @click="emit('emptyAction')">{{ account ? "去设计实验" : "登录查看方案" }}</button>
      <div class="list" v-for="p in plans" :key="p.id">
        <div>
          <b>{{ p.title }}</b>
          <p>版本 #{{ p.id }} {{ p.parent ? " · 源自 #" + p.parent : "" }}</p>
        </div>
        <div class="actions">
          <button
            @click="emit('edit', p.id)"
          >
            编辑副本</button
          ><button
            :disabled="busy"
            @click="emit('run', p.id)"
          >
            按版本运行
          </button>
        </div>
      </div>
      <button v-if="more" :disabled="busy" @click="emit('more')">加载更多方案</button>
    </article>
  </section>
</template>
