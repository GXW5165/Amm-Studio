from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import os
import secrets
import csv

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(os.environ.get("AMM_QA_OUTPUT", ROOT / "data/output"))
OUTPUT.mkdir(parents=True, exist_ok=True)
name = os.environ.get("AMM_QA_USER") or "qa-" + secrets.token_hex(8)
with sync_playwright() as p:
    browser=p.chromium.launch(channel="chrome", headless=True)
    page=browser.new_page(viewport={"width":1360,"height":940})
    errors=[]
    page.on("pageerror",lambda error: errors.append(str(error)))
    page.goto(os.environ.get("AMM_QA_URL", "http://127.0.0.1:8765/"))
    expect(page.get_by_role("heading",name="实验工作台")).to_be_visible()
    page.get_by_role("button",name="登录",exact=True).click()
    page.get_by_role("button",name="注册账户").click()
    page.get_by_label("用户名",exact=True).fill(name)
    page.get_by_label("密码",exact=True).fill(secrets.token_urlsafe(20))
    page.get_by_role("button",name="注册并登录",exact=True).click()
    expect(page.get_by_role("dialog")).to_be_hidden()
    page.get_by_role("button",name="保存方案版本").click()
    expect(page.get_by_role("status")).to_contain_text("已保存")
    page.get_by_role("link",name="方案库",exact=True).click()
    page.get_by_role("button",name="编辑副本").click()
    page.get_by_label("实验名称").fill("池深对照")
    page.get_by_role("button",name="保存方案版本").click()
    expect(page.get_by_role("status")).to_contain_text("已保存")
    page.locator("summary",has_text="批量参数实验").click()
    page.get_by_role("button",name="运行并比较").click()
    expect(page.get_by_role("heading",name="逐笔事件")).to_be_visible()
    row=page.locator("article").filter(has=page.get_by_role("heading",name="逐笔事件")).locator("tbody tr").first
    assert "77.6944" in row.inner_text() and "75.733" in row.inner_text(),row.inner_text()
    with page.expect_download() as csvfile:
        page.get_by_role("button",name="CSV",exact=True).click()
    assert len(list(csv.DictReader(Path(csvfile.value.path()).read_text(encoding="utf-8-sig").splitlines())))==23
    with page.expect_download() as excel:
        page.get_by_role("link",name="Excel",exact=True).click()
    assert Path(excel.value.path()).read_bytes()[:2]==b"PK"
    page.screenshot(path=OUTPUT / "studio-analysis.png",full_page=True)
    page.get_by_role("link",name="实验设计",exact=True).click()
    page.get_by_role("button",name="事件",exact=True).click()
    page.get_by_text("从行情 CSV 生成订单",exact=True).click()
    page.locator('input[type=file]').set_input_files(ROOT / "data/volatile_market.csv")
    expect(page.get_by_role("status")).to_contain_text("生成")
    page.get_by_role("button",name="参与者",exact=True).click()
    balance = page.locator(".wallet").filter(has_text="backtester").get_by_label("X 余额")
    balance.fill("12345")
    page.get_by_role("button",name="事件",exact=True).click()
    with page.expect_response("**/api/price-events") as imported:
        page.locator('input[type=file]').set_input_files(ROOT / "data/volatile_market.csv")
    assert imported.value.ok
    page.get_by_role("button",name="参与者",exact=True).click()
    expect(balance).to_have_value("12345")
    page.get_by_role("button",name="运行实验").click()
    expect(page.get_by_role("heading",name="参与者收益")).to_be_visible()
    page.reload()
    page.get_by_role("link",name="方案库",exact=True).click()
    expect(page.get_by_role("button",name="按版本运行")).to_have_count(2)
    page.get_by_role("button",name="按版本运行").first.click()
    expect(page.get_by_role("heading",name="逐笔事件")).to_be_visible()
    page.set_viewport_size({"width":390,"height":844})
    page.get_by_role("link",name="实验设计",exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=OUTPUT / "studio-mobile.png", full_page=True)
    assert not errors,errors
    browser.close()
print("Chrome: version history, parameter sweep, aligned trades, exports, CSV backtest, reload and mobile width passed")
