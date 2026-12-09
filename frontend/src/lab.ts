export type EventRow = Record<string, string | number>;
export type Wallet = { balance_x: number; balance_y: number; lp_shares?: number };
export type Scene = {
  label: string;
  fee_pct: number;
  reserve_x: number;
  reserve_y: number;
  actors: Record<string, Wallet>;
  events: EventRow[];
};
export type TimeUnit = "step" | "hours" | "days" | "seconds";
export type Spec = Omit<Scene, "label"> & {
  scene: string;
  title: string;
  depth: number;
  fee_pct: number;
  order_scale: number;
  time_unit?: TimeUnit;
};
export type Entry = { id: number; name: string; created: string };
export type Plan = { id: number; title: string; parent: number | null };
export type Run = {
  spec: Spec;
  model_version?: number;
  depth_at_2pct?: Record<"x_to_y" | "y_to_x", number>;
  title: string;
  plan_id: number | null;
  summary: Record<string, unknown> & {
    user_pnl: Record<
      string,
      { final_total_value_in_y: number; total_pnl_in_y: number; lp_position_value_in_y: number }
    >;
  };
  records: Record<string, string | number | boolean | null>[];
};
export async function api<T>(path: string, data?: unknown): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30_000);
  try {
    const response = await fetch("/api/" + path, {
      signal: controller.signal, cache: "no-store",
      ...(data === undefined ? {} : {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
      }),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => null);
      throw new Error(error?.error || "请求失败（" + response.status + "）");
    }
    return await response.json();
  } catch (error) {
    if (controller.signal.aborted) throw new Error("请求超时，请查看历史记录确认操作结果。");
    if (error instanceof TypeError) throw new Error("无法连接实验台，请检查网络和服务状态。");
    throw error;
  } finally {
    clearTimeout(timer);
  }
}
export const fmt = (v: unknown) =>
  typeof v === "number" ? v.toLocaleString("zh-CN", { maximumFractionDigits: 4 }) : "—";

export type Task = (fn: () => Promise<void>, operation?: string) => Promise<void>;
export const labels: Record<string, string> = {
  swap: "兑换",
  add_liquidity: "添加流动性",
  remove_liquidity: "撤出流动性",
  arbitrage: "套利",
};
export const timeUnits: Record<TimeUnit, string> = {
  step: "事件序号", hours: "小时", days: "天", seconds: "秒",
};

export function parseSweepValues(input: string): number[] {
  const entries = input.split(/[,，]/).map(value => value.trim());
  if (entries.some(value => !value || !Number.isFinite(Number(value)))) {
    throw Error("每个取值都须为数字，请检查逗号之间的内容。");
  }
  return entries.map(Number);
}

// 多取一条判断是否还有下一页；下一页游标取最后一条已展示记录的 id。
export const PAGE_SIZE = 50;
export function splitPage<T>(page: T[]) {
  return { rows: page.slice(0, PAGE_SIZE), more: page.length > PAGE_SIZE };
}

export async function refreshPageRange<T extends { id: number }>(
  fetchPage: (before?: number) => Promise<T[]>, previous: T[],
) {
  // 展开过列表时，保留直到上次最末记录的范围，即使顶部插入了多条新记录。
  const oldest = previous.length > PAGE_SIZE ? previous.at(-1)?.id : undefined;
  const rows: T[] = [];
  let cursor: number | undefined;
  while (true) {
    const page = await fetchPage(cursor);
    const next = splitPage(page);
    const visible = oldest === undefined ? next.rows : next.rows.filter(row => row.id >= oldest);
    rows.push(...visible);
    if (oldest === undefined || !next.more || page[PAGE_SIZE]!.id < oldest) {
      return { rows, more: next.more || visible.length < next.rows.length };
    }
    cursor = next.rows.at(-1)!.id;
  }
}
