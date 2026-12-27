"""Capture portfolio screenshots from the actual UI using fictional API fixtures.

Run against Vite after installing Playwright; no real keys or private data.
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from ui_smoke import DEFAULT, STATUS, SCHEMA, RESULT
out=Path(__file__).resolve().parents[2] / "docs" / "screenshots"
out.mkdir(parents=True, exist_ok=True)
result={**RESULT,
        "sql":"SELECT DATE_FORMAT(o.order_date, '%Y-%m') AS month, SUM(oi.quantity * oi.unit_price) AS completed_revenue FROM orders AS o JOIN order_items AS oi ON o.order_id = oi.order_id WHERE o.status = 'Completed' GROUP BY 1 ORDER BY 1 LIMIT 500",
        "explanation":"Group completed orders by month and sum the quantity multiplied by unit price from each order item.",
        "columns":["month","completed_revenue"],
        "rows":[["2025-03","168500.00"],["2025-04","84000.00"],["2025-05","93000.00"]],
        "row_count":3,"duration_ms":15,"chart":"line","result_summary":"The query returned 3 rows.",
        "schema_retrieval":{"total_tables":4,"selected_tables":["customers","orders","order_items","products"],"partial":False,"context_bytes":100},
        "business_insights":{"scope":"Based on 3 returned aggregate rows.","findings":[{"kind":"measure","title":"completed_revenue","detail":"Highest returned month: 2025-03; lowest returned month: 2025-04."}],"recommendations":["Compare completed revenue by product category."],"recommendation_mode":"local"}}
with sync_playwright() as pw:
    options={"headless":True,"args":["--no-sandbox"]}
    if os.environ.get("CHROMIUM_EXECUTABLE"):
        options["executable_path"]=os.environ["CHROMIUM_EXECUTABLE"]
    browser=pw.chromium.launch(**options)
    page=browser.new_page(viewport={"width":1440,"height":1000}, device_scale_factor=1)
    chats=[]
    def route_api(route):
        path=route.request.url.split("/api",1)[1].split("?",1)[0]
        fixtures={"/auth/login":{"access_token":"fictional-demo-token"},"/auth/me":{"id":1,"name":"Portfolio Demo","email":"demo@example.com"},"/connections":{"default":DEFAULT,"connections":[],"postgresql":{"host":"127.0.0.1","port":5432}},"/database/status":STATUS,"/conversations":chats,"/database/schema":SCHEMA}
        if path=="/chat":
            chats[:]=[{"id":1,"title":"Monthly completed sales trends","connection_id":None}]
            route.fulfill(json=result)
        elif path in fixtures: route.fulfill(json=fixtures[path])
        else: route.fulfill(status=404,json={"detail":"Unavailable in portfolio UI fixture"})
    page.route("**/api/**",route_api)
    page.goto(os.environ.get("QUERYMIND_UI_URL", "http://127.0.0.1:5173"))
    page.get_by_label("Email").fill("demo@example.com")
    page.get_by_label("Password").fill("fictional-demo-password")
    page.get_by_role("button",name="Sign in",exact=True).click()
    expect(page.get_by_role("heading",name="What would you like to discover?")).to_be_visible()
    expect(page.locator(".chat-header .status-dot")).to_have_class("status-dot online")
    page.screenshot(path=str(out/"workspace.jpg"),type="jpeg",quality=85)
    page.get_by_label("Your database question").fill("Show monthly completed sales trends")
    page.get_by_role("button",name="Send",exact=False).click()
    expect(page.get_by_text("3 returned rows",exact=False)).to_be_visible()
    expect(page.locator(".recharts-wrapper")).to_be_visible()
    page.locator(".chat-content").evaluate("(el) => el.scrollTop = 0")
    page.get_by_role("button",name="SQL · MySQL",exact=False).click()
    expect(page.locator(".sql-block pre")).to_be_visible()
    page.wait_for_timeout(800)
    page.screenshot(path=str(out/"query-results.jpg"),type="jpeg",quality=85)
    page.get_by_role("button",name="SQL · MySQL",exact=False).click()
    page.locator(".result-chart").scroll_into_view_if_needed()
    page.locator(".chat-content").evaluate("(el) => el.scrollTop = el.scrollHeight")
    page.wait_for_timeout(1000)
    page.screenshot(path=str(out/"analytics-chart.jpg"),type="jpeg",quality=85)
    browser.close()
