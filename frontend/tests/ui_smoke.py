"""Browser smoke test with fictional API fixtures; run against a local Vite server.

Optional dev dependency: pip install playwright && python -m playwright install chromium.
Set QUERYMIND_UI_URL and CHROMIUM_EXECUTABLE if needed.
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

URL = os.environ.get("QUERYMIND_UI_URL", "http://127.0.0.1:5173")
DEFAULT = {"id": None, "label": "Default database", "database": "querymind_sales",
           "dialect": "mysql", "host": "127.0.0.1", "port": 3306}
STATUS = {"application": {"connected": True, "name": "querymind_app"},
          "business": {"connected": True, "name": "querymind_sales"}}
TABLE = {"name": "orders", "columns": [{"name": "order_id", "type": "INTEGER", "nullable": False, "primary_key": True}],
         "primary_key": ["order_id"], "foreign_keys": []}
SCHEMA = {"dialect": "mysql", "database": "querymind_sales", "table_count": 2,
          "tables": [TABLE, {**TABLE, "name": "customers"}], "relationships": []}
RESULT = {"intent": "query", "dialect": "mysql", "sql": "SELECT city, SUM(amount) FROM sales GROUP BY city",
          "explanation": "Revenue grouped by city.", "columns": ["city", "total_revenue"],
          "rows": [["Mumbai", 4200], ["Pune", 3200]] + [[f"City {i}", i * 20 + 100] for i in range(23)],
          "row_count": 25, "duration_ms": 15, "limit_reached": False, "chart": "bar", "conversation_id": 1,
          "correction_attempts": 0, "result_summary": "The query returned 25 rows.", "history_preview": False,
          "schema_retrieval": {"total_tables": 2, "selected_tables": ["orders", "customers"], "partial": False, "context_bytes": 100},
          "business_insights": {"scope": "Based on fictional returned rows.", "findings": [
              {"kind": "measure", "title": "total_revenue", "detail": "Maximum: 4200. Highest returned label: Mumbai."}],
              "recommendations": ["Compare the returned values by category."], "recommendation_mode": "local"}}


def run(page, mobile=False):
    chats = []
    def mock(route):
        path = route.request.url.split("/api", 1)[1].split("?", 1)[0]
        responses = {
            "/auth/login": {"access_token": "fictional-local-smoke-token"},
            "/auth/me": {"id": 1, "name": "Demo User", "email": "demo@example.com"},
            "/connections": {"default": DEFAULT, "connections": [], "postgresql": {"host": "127.0.0.1", "port": 5432}},
            "/database/status": STATUS, "/database/schema": SCHEMA, "/conversations": chats,
            "/analytics": {"successful_queries": 1, "returned_rows": 25, "average_duration_ms": 15, "conversations": 1,
                           "recent": [{"id": 1, "title": "Revenue by city", "sql": RESULT["sql"], "created_at": "2025-01-01T12:00:00", "row_count": 25, "duration_ms": 15}]}}
        if path == "/chat":
            chats[:] = [{"id": 1, "title": "Revenue by city", "connection_id": None}]
            route.fulfill(json=RESULT)
        elif path == "/conversations/1":
            route.fulfill(json={"messages": [{"role":"user","question":"Show revenue by city"},{"role":"assistant","result":RESULT}], "older_messages": False})
        elif path in responses:
            route.fulfill(json=responses[path])
        else:
            route.fulfill(status=404, json={"detail": "Unexpected mock endpoint"})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.route("**/api/**", mock)
    page.goto(URL)
    expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
    page.get_by_label("Email").fill("demo@example.com")
    page.get_by_label("Password").fill("demo-password")
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="What would you like to discover?")).to_be_visible()
    expect(page.locator(".chat-header .status-dot")).to_have_class("status-dot online")
    screenshot_dir = os.environ.get("QUERYMIND_SCREENSHOTS")
    if screenshot_dir:
        page.screenshot(path=str(Path(screenshot_dir) / ("mobile-home.png" if mobile else "desktop-home.png")))
    if mobile:
        page.get_by_role("button", name="Show chat history").click()
        expect(page.get_by_role("complementary", name="Chat history")).to_be_visible()
        page.get_by_role("button", name="Close chat history panel").click()
        expect(page.get_by_role("complementary", name="Chat history")).not_to_be_visible()
    page.get_by_label("Your database question").fill("Show revenue by city")
    page.get_by_role("button", name="Send", exact=False).click()
    expect(page.get_by_text("25 returned rows", exact=False)).to_be_visible()
    expect(page.get_by_role("heading", name="Business insights")).to_be_attached()
    expect(page.get_by_role("region", name="Query result table")).to_be_visible()
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.get_by_text("21–25 of 25 matching rows")).to_be_visible()
    page.get_by_label("Filter result rows").fill("Mumbai")
    expect(page.get_by_role("region", name="Query result table").get_by_role("cell", name="Mumbai")).to_be_visible()
    expect(page.get_by_role("region", name="Query result table").get_by_role("cell", name="Pune")).not_to_be_visible()
    page.get_by_label("Filter result rows").fill("")
    page.get_by_label("Wrap cells").check()
    expect(page.locator(".result-table")).to_have_class("table-scroll result-table wrap-cells")
    page.get_by_role("button", name="SQL · MySQL", exact=False).click()
    expect(page.locator(".sql-block pre")).to_contain_text("SELECT city")
    page.get_by_role("button", name="SQL · MySQL", exact=False).click()
    expect(page.locator(".sql-block pre")).not_to_be_visible()
    if screenshot_dir:
        page.locator(".chat-content").evaluate("(el) => el.scrollTop = 0")
        page.screenshot(path=str(Path(screenshot_dir) / ("mobile-answer.png" if mobile else "desktop-answer.png")))
    page.get_by_role("button", name="Switch to dark mode").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    if screenshot_dir and not mobile:
        page.screenshot(path=str(Path(screenshot_dir) / "desktop-dark.png"))
    page.get_by_role("button", name="Schema Explorer", exact=True).click()
    expect(page.get_by_role("heading", name="Schema explorer")).to_be_visible()
    expect(page.get_by_role("button", name="customers", exact=True)).to_be_visible()
    page.get_by_label("Filter schema tables").fill("orders")
    expect(page.get_by_role("button", name="customers", exact=True)).not_to_be_visible()
    page.get_by_role("button", name="Databases", exact=True).click()
    expect(page.get_by_role("heading", name="Upload a dataset")).to_be_visible()
    page.get_by_role("button", name="Analytics", exact=True).click()
    expect(page.get_by_role("heading", name="Query analytics")).to_be_visible()
    page.get_by_role("button", name="AI Chat", exact=True).click()
    expect(page.get_by_text("25 returned rows", exact=False)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Unexpected horizontal viewport overflow"
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        options = {"headless": True, "args": ["--no-sandbox"]}
        if os.environ.get("CHROMIUM_EXECUTABLE"):
            options["executable_path"] = os.environ["CHROMIUM_EXECUTABLE"]
        browser = pw.chromium.launch(**options)
        for width, height in [(1440, 900), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            run(page, mobile=width < 760)
            page.close()
            print(f"Passed UI smoke test at {width}×{height}")
        browser.close()
