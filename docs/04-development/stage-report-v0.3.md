# 阶段报告 — V0.3（第一批：环境检测、质量执行器、Adapter 中心）

- 日期：2026-12-24
- 对应需求：FR-05（AI 技术栈适配）、FR-06（执行环境管理）、FR-07（自动化质量中心）

## 执行内容

1. **执行环境检测**（V0.3-01）
   - `services/environment.py`：`LocalEnvironmentVerifier`
     - 检测 python / node / npm / java / mvn / gradle / go / git / gh / xcodebuild / adb
     - 可用时读取版本；缺失时给出安装提示；`xcodebuild` 在非 macOS 上明确提示「需要 macOS + Xcode」
   - `api/environment.py`：`GET /environment/check`
2. **质量执行器**（V0.3-02）
   - `services/quality.py`：`SubprocessQualityRunner`
     - 在指定工作区执行 build / test / lint 命令（shell 子进程，支持超时）
     - 解析 pytest 风格输出中的 passed / failed 计数
     - 可选报告落盘（`report_dir`）
   - `core/interfaces.py`：`EnvCheckResult`、`EnvironmentVerifier`、`QualityResult`、`QualityRunner`
3. **Adapter 中心**（V0.3-03）
   - `services/adapters.py`：
     - `detect_stack()`：根据 pyproject/package.json/go.mod/pom.xml/AndroidManifest/Package.swift/Cargo.toml 等文件启发式识别
     - `generate_adapter_spec()`：生成声明式 Adapter 规格（非插件代码；TBD-04 后可由 AI 适配 Agent 产出）
     - `AdapterManager`：`create_adapter`（初始 is_verified=false）、`verify_adapter`（环境检测 + 实际执行 build/test，全部通过才 is_verified=true 并记录 last_verified_at）、`list_adapters(verified_only)`
   - `api/adapter.py`：`GET /adapters`、`POST /adapters`、`POST /adapters/detect`、`POST /adapters/{id}/verify`、`GET /adapters/{id}`
4. 文档同步：api-design.md、task-list.md、PROJECT_STATUS.md

## 产生的文件

- `server/src/services/environment.py`、`quality.py`、`adapters.py`
- `server/src/api/environment.py`、`adapter.py`
- `server/tests/test_v03_environment.py`、`test_v03_quality.py`、`test_v03_adapters.py`
- 修改：`server/src/core/interfaces.py`、`server/src/api/__init__.py`

## 测试结果

```
107 passed, 2 warnings in 40.27s
```

新增 27 个用例：
- 环境检测：可用/缺失/版本读取、macOS 专属提示、check_all、API 端点
- 质量执行器：成功、失败、报告落盘、超时、空命令、passed/failed 计数解析（真实子进程 + 假 runner）
- Adapter：7 种技术栈识别（python-fastapi / web-react / go / java-maven / android / rust / unknown）、规格生成、创建默认未验证、AC-05-1 未验证不可复用、验证成功入库、验证失败不入库、detect API、AC-05-2 未知技术栈（rust）识别→生成→验证给出明确缺失环境结论

## 验收状态

V0.3-01 / V0.3-02 / V0.3-03 ✅ 完成。
V0.3-04（自动构建/自动测试接入工作流）、V0.3-05（TechnologyComponent 模型）待下一批。

---

## 追加：V0.3-04 自动构建/测试接入工作流 & V0.3-05 TechnologyComponent（2026-12-24）

### 执行内容

1. **TechnologyComponent 模型**（V0.3-05）
   - `models/database.py`：新增 `technology_components` 表（project_id / name / language / framework / build_tool / test_tool / work_dir / adapter_id / config）
   - `api/component.py`：`GET /components?project_id=`、`POST /components`（校验项目与 Adapter 存在）
2. **QualityCenter**（V0.3-04）
   - `services/quality_center.py`：`QualityCenter.run(project_id)`
     - 解析 Adapter：优先技术组件关联的 adapter_id，其次按 technology_type 匹配已验证 Adapter
     - 拒绝未验证 Adapter（AC-05-1）
     - 依次执行 build → test → lint，某步失败即停止后续步骤
     - 事件：`build.started/passed/failed`、`test.started/passed/failed`、`lint.completed`
     - 测试通过时登记 `test_report` 产物（供阶段门禁 testing→delivering 使用）
   - `api/quality.py`：`POST /projects/{id}/quality/run`
3. 测试：`tests/test_v03_components.py`（4 用例）、`tests/test_v03_quality_center.py`（6 用例）

### 测试结果

```
117 passed, 2 warnings in 44.27s
```

### 验收状态

V0.3-04 ✅、V0.3-05 ✅ 完成。**V0.3 全部完成。**
