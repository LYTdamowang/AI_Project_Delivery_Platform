"""
AI Project Delivery Platform - 数据库模型
定义项目、任务、执行实例等核心数据模型
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, Boolean, ForeignKey, Float
from sqlalchemy.orm import declarative_base
from datetime import datetime, UTC

Base = declarative_base()

_now = lambda: datetime.now(UTC)


class Project(Base):
    """项目模型"""
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    customer = Column(String(255), nullable=True)

    # 项目状态
    status = Column(String(50), default="initializing")

    # 优先级和交付信息
    priority = Column(String(20), default="normal")  # low, normal, high, critical
    due_date = Column(DateTime, nullable=True)

    # 技术信息（AI 识别出的技术栈标识，自由字符串，不做枚举限制）
    technology_type = Column(String(100), nullable=True)
    technology_stack = Column(JSON, nullable=True)

    # 路径信息
    project_path = Column(String(500), nullable=True)
    git_repository = Column(String(500), nullable=True)

    # 模板信息
    template_id = Column(Integer, nullable=True)
    template_name = Column(String(255), nullable=True)

    # 人工干预标记
    needs_human_review = Column(Boolean, default=False)
    human_reviewed = Column(Boolean, default=False)

    # 注意：metadata 是 SQLAlchemy Declarative 保留属性，不能作为列名
    extra_data = Column(JSON, default=dict)

    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)
    completed_at = Column(DateTime, nullable=True)


class Task(Base):
    """任务模型 - 项目中的具体工作任务"""
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    task_type = Column(String(50))  # requirement_analysis, design, development, testing, documentation

    status = Column(String(50), default="pending")  # pending, running, completed, failed, paused, review, cancelled
    priority = Column(Integer, default=0)

    depends_on = Column(JSON, nullable=True)   # 依赖的任务 ID 列表
    config = Column(JSON, nullable=True)

    # 任务级模型（V0.5 修正设计）
    stage = Column(String(50), nullable=True)          # 任务所属阶段（如 requirement_analysis / design / developing / testing）
    requires_review = Column(Boolean, default=False)   # 完成后是否需要人工验收（评审任务）
    files_scope = Column(JSON, nullable=True)          # 预计修改的文件/目录范围（并行冲突判定用；未声明视为可能冲突，串行）
    acceptance = Column(JSON, nullable=True)           # 验收标准（字符串列表）
    reject_reason = Column(Text, nullable=True)        # 最近一次打回原因

    created_at = Column(DateTime, default=_now)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=_now, onupdate=_now)


class AgentRun(Base):
    """Agent 执行实例模型 - 每次对任务的实际执行"""
    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)

    agent_type = Column(String(50))   # requirement_agent, design_agent, dev_agent, test_agent …
    run_type = Column(String(50))     # initial, retry, fix, verification

    status = Column(String(50), default="pending")  # pending, running, completed, failed, timeout
    error_message = Column(Text, nullable=True)

    # Codex 任务信息（具体字段待 TBD-04 核实后完善）
    codex_task_id = Column(String(255), nullable=True)
    codex_session_id = Column(String(255), nullable=True)

    # 额度用量统计（Plus 账号下记消耗量，不折算金额）
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    estimated_cost = Column(Float, nullable=True)

    config = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=_now)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=_now, onupdate=_now)


class Event(Base):
    """事件记录模型 - 记录所有重要事件，支持 FR-09 全程透明可视化"""
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    agent_run_id = Column(Integer, ForeignKey("agent_runs.id"), nullable=True)

    event_type = Column(String(100))  # task.created, agent.started, tool.called, test.failed …
    severity = Column(String(20), default="info")  # debug, info, warning, error, critical

    message = Column(Text, nullable=True)
    details = Column(JSON, nullable=True)
    context = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=_now)


class DocumentArtifact(Base):
    """文档产物模型 - 记录所有生成的文档和产物，支持 FR-08"""
    __tablename__ = "document_artifacts"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    agent_run_id = Column(Integer, ForeignKey("agent_runs.id"), nullable=True)

    document_type = Column(String(50))   # requirements, architecture, design, test_report, delivery
    document_name = Column(String(255))
    file_path = Column(String(500))
    file_url = Column(String(500), nullable=True)

    stage = Column(String(50), nullable=True)   # 需求分析, 技术设计 …
    version = Column(String(50), default="1.0")

    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)


class Template(Base):
    """项目模板模型 - 对应 FR-04 知识资产中心（来源待 OPEN-01 确认）"""
    __tablename__ = "templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)

    template_type = Column(String(50))  # project, component, module
    supported_technologies = Column(JSON, nullable=True)

    source_path = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    config = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)


class TechnologyAdapter(Base):
    """技术栈适配器模型 - 对应 FR-05 AI 技术栈适配中心"""
    __tablename__ = "technology_adapters"

    id = Column(Integer, primary_key=True, index=True)
    # 由 AI 生成的 Adapter 名称，自由字符串，不做枚举限制
    name = Column(String(100), nullable=False)
    version = Column(String(50), default="1.0")

    languages = Column(JSON, nullable=True)
    frameworks = Column(JSON, nullable=True)
    build_tools = Column(JSON, nullable=True)
    test_tools = Column(JSON, nullable=True)
    config = Column(JSON, nullable=True)

    # 只有通过实际验证的 Adapter 才能进入复用库（AC-05-1）
    is_verified = Column(Boolean, default=False)
    last_verified_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)


class TechnologyComponent(Base):
    """技术组件模型 - 一个 Project 可包含多个技术组件（V0.3-05，FR-05）

    例如企业管理系统可同时包含 Java 后端、Vue 前端、Python AI 服务，
    每个组件有自己的技术栈、工作目录与关联的 Adapter。
    """
    __tablename__ = "technology_components"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)

    name = Column(String(255), nullable=False)
    language = Column(String(100), nullable=True)
    framework = Column(String(100), nullable=True)
    build_tool = Column(String(100), nullable=True)
    test_tool = Column(String(100), nullable=True)
    work_dir = Column(String(500), nullable=True)   # 相对项目工作区的子目录
    adapter_id = Column(Integer, ForeignKey("technology_adapters.id"), nullable=True)
    config = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=_now)
