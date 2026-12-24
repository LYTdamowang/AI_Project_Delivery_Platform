"""
V0.4 前端截图脚本：创建演示项目数据并用 Playwright 截图存档。

前置条件：后端 (127.0.0.1:8000) 与前端 dev server (127.0.0.1:3000) 已启动。
用法：cd server && .venv/Scripts/python.exe ../automation/scripts/screenshot_v04.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

API = "http://127.0.0.1:8000/api/v1"
WEB = "http://127.0.0.1:3000"
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "artifacts" / "screenshots" / "development"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 可选参数：指定已存在的项目 ID 直接截图（不新建演示项目）
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        pid = int(sys.argv[1])
    else:
        with httpx.Client(timeout=30, trust_env=False) as client:
            p = client.post(f"{API}/projects", json={
                "name": "V0.4 前端演示项目",
                "customer": "演示客户",
                "priority": "high",
                "technology_type": "web",
            }).json()
            pid = p["id"]
            ws = Path(p["project_path"])
            (ws / "docs").mkdir(exist_ok=True)
            (ws / "docs" / "req.md").write_text(
                "# 需求规格说明书\n\n## 功能清单\n\n- 用户登录\n- 订单管理\n\n## 验收标准\n\n1. 可创建订单\n",
                encoding="utf-8",
            )
            client.post(f"{API}/artifacts", params={
                "project_id": pid,
                "document_type": "requirements",
                "document_name": "需求规格说明书",
                "file_path": "docs/req.md",
                "stage": "requirement_analysis",
            })
            client.post(f"{API}/tasks", json={
                "project_id": pid, "name": "需求分析", "task_type": "requirement_analysis",
            })
            client.post(f"{API}/events", params={
                "project_id": pid, "event_type": "project.created", "message": "项目创建",
            })
            client.post(f"{API}/events", params={
                "project_id": pid, "event_type": "workspace.initialized",
                "message": "工作区初始化完成",
            })

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})

        # 1. 项目总览卡片（只截首屏：本地 dev 库可能累积很多项目，full_page 会过长）
        page.goto(f"{WEB}/#/", wait_until="domcontentloaded")
        page.wait_for_selector(".project-card", timeout=10000)
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT_DIR / "v04-project-list.png"))

        # 2. 项目仪表盘（阶段 stepper / 统计 / 任务 / 产物 / 事件 + 实时连接）
        page.goto(f"{WEB}/#/projects/{pid}", wait_until="domcontentloaded")
        page.wait_for_selector(".dashboard-header", timeout=10000)
        page.wait_for_timeout(800)
        page.screenshot(path=str(OUT_DIR / "v04-dashboard.png"), full_page=True)

        # 3. 文档产物浏览（点击 Markdown 文档卡片 → 渲染 Markdown）
        page.click(".artifact-card:has-text('需求规格说明书')")
        page.wait_for_selector(".artifact-viewer .markdown", timeout=10000)
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT_DIR / "v04-artifact-viewer.png"), full_page=True)

        # 4. Codex 设置页
        page.goto(f"{WEB}/#/settings", wait_until="domcontentloaded")
        page.wait_for_selector(".settings-form", timeout=10000)
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT_DIR / "v04-settings.png"), full_page=True)

        browser.close()

    print(f"截图已保存到 {OUT_DIR}")
    print(f"演示项目 ID: {pid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
