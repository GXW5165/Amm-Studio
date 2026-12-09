import { describe, expect, it } from "vitest";
import { fmt, parseSweepValues, splitPage } from "./lab";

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
