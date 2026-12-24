"""
为演示用受管项目生成真实文档与产物（开发演示数据，仅本地 dev 库使用）。

- 通过 API 重命名演示项目
- 在项目工作区内写入 Markdown 文档 / HTML Demo，并登记为产物（幂等）
- 依赖后端已启动：http://127.0.0.1:8000

用法：cd server && .venv/Scripts/python.exe ../automation/scripts/seed_demo_artifacts.py
"""

from __future__ import annotations

from pathlib import Path

import httpx

API = "http://127.0.0.1:8000/api/v1"

# ─── 文档内容 ────────────────────────────────────────────────────────────────

REQ_SPEC = """# 需求规格说明书

## 1. 项目背景

企业官网后台用于维护官网内容（新闻、产品、案例）与线索收集，运营人员可自助发布内容。

## 2. 功能需求

| 编号 | 功能 | 说明 |
|------|------|------|
| FR-01 | 内容管理 | 新闻 / 产品 / 案例的增删改查、上下架 |
| FR-02 | 线索管理 | 访客留言列表、状态流转（待跟进 / 已联系 / 已关闭） |
| FR-03 | 账号与权限 | 管理员 / 运营 / 只读 三种角色 |
| FR-04 | 数据概览 | 访问量、线索数、内容数统计 |

## 3. 角色与权限

- **管理员**：全部功能，含账号管理
- **运营**：内容与线索管理，不可管理账号
- **只读**：仅查看数据概览

## 4. 验收标准

- AC-01：运营可创建并发布一条新闻，前台可见
- AC-02：线索状态变更后列表与详情一致
- AC-03：只读账号访问管理接口返回 403
- AC-04：数据概览数字与实际记录一致
"""

OPEN_QUESTIONS = """# 待确认问题清单

| 编号 | 问题 | 状态 |
|------|------|------|
| Q-01 | 新闻是否需要定时发布？ | 待确认 |
| Q-02 | 线索是否需要导出 Excel？ | 已确认：需要 |
| Q-03 | 是否需要多语言支持？ | 待确认 |
| Q-04 | 数据概览的统计口径（UV / PV）？ | 已确认：PV |
"""

ARCHITECTURE = """# 技术方案设计

## 1. 总体架构

```mermaid
graph LR
    Web[管理后台 React] --> API[FastAPI 服务]
    Site[官网前台] --> API
    API --> DB[(PostgreSQL)]
    API --> OSS[对象存储]
```

## 2. 模块划分

- `auth`：登录、JWT、角色校验
- `content`：新闻 / 产品 / 案例
- `lead`：访客留言与状态流转
- `stats`：数据概览

## 3. 技术选型

| 层 | 选型 | 理由 |
|----|------|------|
| 前端 | React 18 + TypeScript | 团队熟悉，生态成熟 |
| 后端 | Python + FastAPI | 开发效率高 |
| 数据库 | PostgreSQL | 事务与索引可靠 |

## 4. 非功能需求

- 列表接口响应 < 300ms（P95）
- 所有写操作记录操作日志
"""

DATA_MODEL = """# 数据库与接口设计

## 1. ER 图

```mermaid
erDiagram
    USER ||--o{ ARTICLE : creates
    ARTICLE }o--|| CATEGORY : belongs_to
    LEAD ||--o| USER : assigned_to
    USER { int id string name string role }
    ARTICLE { int id string title string status int category_id }
    LEAD { int id string name string phone string status }
```

## 2. 主要接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/articles` | 创建内容 |
| PATCH | `/api/articles/{id}` | 编辑内容 |
| GET | `/api/leads?status=` | 线索列表 |
| GET | `/api/stats/overview` | 数据概览 |

## 3. 索引设计

- `articles(status, published_at)` 联合索引
- `leads(status, created_at)` 联合索引
"""

TEST_REPORT = """# 测试报告

- 执行时间：2026-12-24
- 执行命令：`pytest -q`

## 结果汇总

| 类型 | 用例数 | 通过 | 失败 |
|------|--------|------|------|
| 单元测试 | 48 | 48 | 0 |
| 接口测试 | 22 | 21 | 1 |
| E2E 测试 | 8 | 8 | 0 |

## 失败用例

- `test_leads_export_excel`：导出接口返回 500，原因是缺少 openpyxl 依赖
  - 修复记录：补充依赖后复测通过

## 结论

修复后全量 78/78 通过，可进入交付阶段。
"""

DELIVERY_REPORT = """# 交付报告

## 1. 交付范围

- 管理后台（React + TypeScript）
- 后端 API 服务（FastAPI）
- 部署文档与运维手册

## 2. 需求覆盖矩阵

| 需求 | 实现 | 测试证据 |
|------|------|----------|
| FR-01 内容管理 | `content` 模块 | test_content.py |
| FR-02 线索管理 | `lead` 模块 | test_lead.py |
| FR-03 账号权限 | `auth` 模块 | test_auth.py |
| FR-04 数据概览 | `stats` 模块 | test_stats.py |

## 3. 遗留问题

无阻塞问题。Q-01（定时发布）与 Q-03（多语言）确认为二期需求。
"""

DEMO_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>官网后台 · 原型 Demo</title>
  <style>
    body { font-family: system-ui, sans-serif; background:#f6f7f9; margin:0; padding:32px; color:#1f2937; }
    .card { background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:20px; max-width:640px; }
    h1 { font-size:20px; margin:0 0 8px; }
    ul { margin:8px 0 0; padding-left:20px; }
  </style>
</head>
<body>
  <div class="card">
    <h1>官网后台 · 原型 Demo</h1>
    <p>用于演示页面原型与交互说明。</p>
    <ul>
      <li>数据概览：访问量 / 线索数 / 内容数</li>
      <li>内容管理：列表、编辑、发布</li>
      <li>线索管理：跟进状态流转</li>
    </ul>
  </div>
</body>
</html>
"""

ORDER_REQ = """# 需求规格说明书（订单管理系统）

## 功能清单

- FR-01 订单创建与查询
- FR-02 订单状态机（待支付 → 已支付 → 已发货 → 已完成 / 已取消）
- FR-03 库存扣减与回滚
- FR-04 订单导出

## 验收标准

- AC-01：下单成功扣减库存，取消订单回滚库存
- AC-02：非法状态流转返回 409
- AC-03：导出文件列与列表一致
"""

ORDER_ARCH = """# 技术方案设计（订单管理系统）

## 架构

```mermaid
graph LR
    Admin[运营后台] --> API[订单服务]
    API --> MQ[消息队列]
    MQ --> Stock[库存服务]
    API --> DB[(MySQL)]
```

## 关键设计

- 订单状态机集中管理，非法迁移统一返回 409
- 库存扣减通过消息队列异步执行，失败重试 3 次
"""

ORDER_TEST = """# 测试报告（订单管理系统）

| 类型 | 用例数 | 通过 | 失败 |
|------|--------|------|------|
| 单元测试 | 36 | 36 | 0 |
| 接口测试 | 18 | 18 | 0 |

结论：全量通过。
"""

DASH_REQ = """# 需求规格说明书（数据可视化平台）

## 功能清单

- FR-01 数据源接入（MySQL / CSV 上传）
- FR-02 图表配置（折线 / 柱状 / 饼图）
- FR-03 仪表盘分享链接
- FR-04 定时刷新

## 验收标准

- AC-01：CSV 上传后 5 秒内生成预览
- AC-02：分享链接无需登录可只读访问
"""

DASH_ARCH = """# 技术方案设计（数据可视化平台）

## 架构

- 前端：React + ECharts
- 后端：FastAPI + SQLAlchemy
- 查询引擎：DuckDB（CSV 即席查询）

## 风险

- 大文件上传需要分片与进度提示
"""

CRM_REQ = """# 需求规格说明书（客户关系管理系统）

## 功能清单

- FR-01 客户档案
- FR-02 跟进记录
- FR-03 商机阶段管理
- FR-04 提醒（到期跟进）

## 验收标准

- AC-01：新建客户后可立即添加跟进记录
- AC-02：到期跟进在首页提醒列表出现
"""

# (项目名, 文档列表: (document_type, document_name, file_path, stage, content))
SEEDS: dict[str, list[tuple[str, str, str, str, str]]] = {
    "企业官网后台": [
        ("requirements", "需求规格说明书", "docs/requirements/requirement-spec.md", "requirement_analysis", REQ_SPEC),
        ("requirements", "待确认问题清单", "docs/requirements/open-questions.md", "requirement_analysis", OPEN_QUESTIONS),
        ("architecture", "技术方案设计", "docs/architecture/architecture.md", "design", ARCHITECTURE),
        ("design", "数据库与接口设计", "docs/architecture/data-model.md", "design", DATA_MODEL),
        ("test_report", "测试报告", "docs/testing/test-report.md", "testing", TEST_REPORT),
        ("delivery", "交付报告", "docs/delivery/delivery-report.md", "delivering", DELIVERY_REPORT),
        ("demo", "官网后台原型 Demo", "artifacts/demo/index.html", "prototyping", DEMO_HTML),
    ],
    "订单管理系统": [
        ("requirements", "需求规格说明书", "docs/requirements/requirement-spec.md", "requirement_analysis", ORDER_REQ),
        ("architecture", "技术方案设计", "docs/architecture/architecture.md", "design", ORDER_ARCH),
        ("test_report", "测试报告", "docs/testing/test-report.md", "testing", ORDER_TEST),
    ],
    "数据可视化平台": [
        ("requirements", "需求规格说明书", "docs/requirements/requirement-spec.md", "requirement_analysis", DASH_REQ),
        ("architecture", "技术方案设计", "docs/architecture/architecture.md", "design", DASH_ARCH),
    ],
    "客户关系管理系统": [
        ("requirements", "需求规格说明书", "docs/requirements/requirement-spec.md", "requirement_analysis", CRM_REQ),
    ],
}

# 项目 id → 重命名（仅演示项目，用户创建的 hhh 不动）
RENAMES = {
    63: "客户关系管理系统",
    65: "订单管理系统",
    66: "数据可视化平台",
    67: "企业官网后台",
}


def main() -> None:
    with httpx.Client(timeout=30, trust_env=False) as client:
        # 1. 重命名演示项目
        for pid, name in RENAMES.items():
            r = client.patch(f"{API}/projects/{pid}", json={"name": name})
            print(f"rename {pid} -> {name}: {r.status_code}")

        # 2. 写文档 + 登记产物
        projects = client.get(f"{API}/projects").json()
        by_name = {p["name"]: p for p in projects}
        for proj_name, docs in SEEDS.items():
            project = by_name.get(proj_name)
            if project is None:
                print(f"skip (project not found): {proj_name}")
                continue
            pid = project["id"]
            ws = Path(project["project_path"])
            existing = {
                a["document_name"]
                for a in client.get(f"{API}/artifacts", params={"project_id": pid}).json()
            }
            for doc_type, doc_name, file_path, stage, content in docs:
                target = ws / file_path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content.encode("utf-8"))
                if doc_name in existing:
                    continue
                r = client.post(f"{API}/artifacts", params={
                    "project_id": pid,
                    "document_type": doc_type,
                    "document_name": doc_name,
                    "file_path": file_path,
                    "stage": stage,
                })
                print(f"artifact {proj_name} / {doc_name}: {r.status_code}")

        # 3. 给「企业官网后台」补几条任务，让任务区更真实
        project = by_name.get("企业官网后台")
        if project:
            pid = project["id"]
            existing_tasks = {t["name"] for t in client.get(f"{API}/tasks", params={"project_id": pid}).json()}
            for name, ttype in [
                ("技术方案设计", "design"),
                ("开发内容管理接口", "development"),
                ("接口测试", "testing"),
            ]:
                if name in existing_tasks:
                    continue
                r = client.post(f"{API}/tasks", json={
                    "project_id": pid, "name": name, "task_type": ttype,
                })
                print(f"task {name}: {r.status_code}")

    print("done")


if __name__ == "__main__":
    main()
