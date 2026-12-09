import { describe, expect, it } from "vitest";
import { fmt, parseSweepValues, refreshPageRange, splitPage } from "./lab";

describe("批量实验取值", () => {
  it("接受中英文逗号和空白", () => {
    expect(parseSweepValues(" 0.25, 1，2 ")).toEqual([0.25, 1, 2]);
  });
  it.each(["", "1,,2", "1，错误", "Infinity,2"])("拒绝无效输入 %s", input => {
    expect(() => parseSweepValues(input)).toThrow("每个取值都须为数字");
  });
});

it("展示数值并标记缺失值", () => {
  expect(fmt(1234.123456)).toBe("1,234.1235");
  expect(fmt(null)).toBe("—");
});

it("仅在有下一条记录时显示加载更多", () => {
  const rows = Array.from({ length: 50 }, (_, i) => 100 - i);
  expect(splitPage(rows)).toEqual({ rows, more: false });
  expect(splitPage([...rows, 50])).toEqual({ rows, more: true });
});

it.each([false, true])("刷新保留展开范围并更新顶部记录（此前已到底 %s）", async exhausted => {
  const all = Array.from({ length: exhausted ? 122 : 170 }, (_, i) => ({ id: 200 - i }));
  const previous = all.slice(22, 122);
  const page = async (before = Infinity) => all.filter(row => row.id < before).slice(0, 51);
  expect(await refreshPageRange(page, previous)).toEqual({ rows: all.slice(0, 122), more: !exhausted });
  expect(await refreshPageRange(page, [])).toEqual({ rows: all.slice(0, 50), more: true });
});
