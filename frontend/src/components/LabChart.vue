<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from "vue";
const props = defineProps<{ series: number[][]; unit: string; xRange?: [number, number]; markerIndex?: number }>();
const canvas = ref<HTMLCanvasElement>();
let observer: ResizeObserver | undefined;
function draw() {
  const c = canvas.value;
  if (!c) return;
  const w = c.clientWidth,
    h = c.clientHeight,
    ratio = window.devicePixelRatio || 1;
  if (!w || !h) return;
  c.width = w * ratio;
  c.height = h * ratio;
  const ctx = c.getContext("2d");
  if (!ctx) return;
  ctx.scale(ratio, ratio);
  const styles = getComputedStyle(c);
  const ink = styles.getPropertyValue("--chart-ink").trim();
  const reference = styles.getPropertyValue("--chart-reference").trim();
  const grid = styles.getPropertyValue("--chart-grid").trim();
  const values = props.series.flat().filter(Number.isFinite);
  if (!values.length) return;
  const min = Math.min(...values),
    max = Math.max(...values),
    spread = max - min || Math.abs(max) * 0.02 || 1;
  const low = min - spread * 0.08,
    high = max + spread * 0.08;
  const left = 54,
    right = w - 22,
    top = 12,
    bottom = h - (props.xRange ? 26 : 14);
  ctx.font = `12px ${styles.getPropertyValue("--font-sans").trim()}`;
  const label = (value: number) =>
    new Intl.NumberFormat("zh-CN", {
      notation: Math.abs(value) >= 10_000 ? "compact" : "standard",
      maximumFractionDigits: props.xRange ? 1 : 3,
    }).format(value);
  for (let i = 0; i < 4; i++) {
    const y = top + ((bottom - top) * i) / 3;
    ctx.strokeStyle = grid;
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(right, y);
    ctx.stroke();
    ctx.fillStyle = styles.getPropertyValue("--chart-caption").trim();
    ctx.fillText(label(high - ((high - low) * i) / 3), 2, y + 4);
  }
  if (props.xRange?.every(Number.isFinite)) {
    const [start, end] = props.xRange;
    ctx.textAlign = "center";
    for (let i = 0; i <= 4; i++) {
      const x = left + ((right - left) * i) / 4;
      ctx.strokeStyle = grid;
      ctx.beginPath();
      ctx.moveTo(x, top);
      ctx.lineTo(x, bottom);
      ctx.stroke();
      ctx.fillText(label(start + ((end - start) * i) / 4), x, bottom + 18);
    }
  }
  props.series.forEach((line, j) => {
    ctx.strokeStyle = j ? reference : ink;
    ctx.lineWidth = 2;
    ctx.setLineDash(j ? [6, 4] : []);
    ctx.beginPath();
    let previousValid = false;
    line.forEach((v, i) => {
      const x = left + (i * (right - left)) / Math.max(1, line.length - 1),
        y = bottom - ((v - low) * (bottom - top)) / (high - low);
      if (!Number.isFinite(v)) {
        previousValid = false;
        return;
      }
      if (previousValid) ctx.lineTo(x, y);
      else ctx.moveTo(x, y);
      previousValid = true;
    });
    ctx.stroke();
    ctx.setLineDash([]);
    // A sparse metric, such as swap slippage, can contain isolated observations.
    ctx.fillStyle = j ? reference : ink;
    line.forEach((value, index) => {
      if (!Number.isFinite(value) || Number.isFinite(line[index - 1]) || Number.isFinite(line[index + 1])) return;
      const x = left + (index * (right - left)) / Math.max(1, line.length - 1);
      const y = bottom - ((value - low) * (bottom - top)) / (high - low);
      ctx.beginPath();
      ctx.arc(x, y, 2.5, 0, Math.PI * 2);
      ctx.fill();
    });
    const markerIndex = props.markerIndex;
    if (markerIndex !== undefined && markerIndex < line.length) {
      const point = line[markerIndex];
      if (point !== undefined && Number.isFinite(point)) {
        const x = left + (markerIndex * (right - left)) / (line.length - 1);
        const y = bottom - ((point - low) * (bottom - top)) / (high - low);
        ctx.beginPath();
        ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fillStyle = styles.getPropertyValue("--chart-marker").trim();
        ctx.fill();
        ctx.strokeStyle = styles.getPropertyValue("--chart-marker-edge").trim();
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
    }
  });
}
onMounted(() => {
  observer = new ResizeObserver(draw);
  if (canvas.value) observer.observe(canvas.value);
  draw();
});
onBeforeUnmount(() => observer?.disconnect());
watch(() => props.series, draw, { deep: true, flush: "post" });
</script>
<template><canvas ref="canvas" :aria-label="unit" role="img"></canvas></template>
<style scoped>
canvas {
  display: block;
  width: 100%;
  height: 190px;
}
</style>
