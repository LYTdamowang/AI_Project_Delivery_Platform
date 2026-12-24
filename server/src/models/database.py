"""
AI Project Delivery Platform - 数据库模型
定义项目、任务、执行实例等核心数据模型
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, Boolean, ForeignKey, Float
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()


class Project(Base):
    """项目模型"""
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    customer = Column(String(255), nullable=True)

    # 项目状态
    status = Column(String(50), default="initializing")  # initializing,需求分析, design, prototyping, developing, testing, delivering, completed, cancelled

    # 优先级和交付信息
    priority = Column(String(20), default="normal")  # low, normal, high, critical
    due_date = Column(DateTime, nullable=True)

    # 技术信息
    technology_type = Column(String(100), nullable=True)  # java, go, web, android, ios, ai
    technology_stack = Column(JSON, nullable=True)  # 详细技术栈信息

    # 路径信息
    project_path = Column(String(500), nullable=True)
    git_repository = Column(String(500), nullable=True)

    # 模板信息
    template_id = Column(Integer, nullable=True)
    template_name = Column(String(255), nullable=True)

    # 人工干预标记
    needs_human_review = Column(Boolean, default=False)
    human_reviewed = Column(Boolean, default=False)

    # 元数据
    # 注意：metadata 是 SQLAlchemy Declarative 保留属性，不能作为列名属性
    extra_data = Column(JSON, default=dict)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)


class Task(Base):
    """任务模型 - 项目中的具体工作任务"""
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)

    # 任务基本信息
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    task_type = Column(String(50))  # requirement_analysis, design, development, testing, documentation

    # 执行信息
    status = Column(String(50), default="pending")  # pending, running, completed, failed, paused
    priority = Column(Integer, default=0)

    # 依赖关系
    depends_on = Column(JSON, nullable=True)  # 依赖的任务ID列表

    # 执行配置
    config = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AgentRun(Base):
    """Agent执行实例模型 - 每次对任务的实际执行"""
    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)

    # 执行基本信息
    agent_type = Column(String(50))  # requirement_agent, design_agent, dev_agent, test_agent
    run_type = Column(String(50))  # initial, retry,修复, verification

    # 执行状态
    status = Column(String(50), default="pending")  # pending, running, completed, failed, timeout
    error_message = Column(Text, nullable=True)

    # Codex任务信息
    codex_task_id = Column(String(255), nullable=True)
    codex_session_id = Column(String(255), nullable=True)

    # Token和成本统计
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    estimated_cost = Column(Float, nullable=True)

    # 执行配置
    config = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Event(Base):
    """事件记录模型 - 记录所有重要事件"""
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    agent_run_id = Column(Integer, ForeignKey("agent_runs.id"), nullable=True)

    # 事件信息
    event_type = Column(String(100))  # task.created, agent.started, tool.called, test.failed, etc.
    severity = Column(String(20), default="info")  # debug, info, warning, error, critical

    # 事件内容
    message = Column(Text, nullable=True)
    details = Column(JSON, nullable=True)

    # 上下文
    context = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)


class DocumentArtifact(Base):
    """文档产物模型 - 记录所有生成的文档和产物"""
    __tablename__ = "document_artifacts"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    agent_run_id = Column(Integer, ForeignKey("agent_runs.id"), nullable=True)

    # 产物信息
    document_type = Column(String(50))  # requirements, architecture, design, test_report, delivery
    document_name = Column(String(255))
    file_path = Column(String(500))
    file_url = Column(String(500), nullable=True)

    # 关联信息
    stage = Column(String(50), nullable=True)  # 需求分析, 技术设计, etc.
    version = Column(String(50), default="1.0")

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Template(Base):
    """项目模板模型"""
    __tablename__ = "templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)

    # 模板类型
    template_type = Column(String(50))  # project, component, module
    supported_technologies = Column(JSON, nullable=True)

    # 模板路径
    source_path = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)

    # 配置
    config = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TechnologyAdapter(Base):
    """技术栈适配器模型"""
    __tablename__ = "technology_adapters"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)  # java, go, web, android, ios
    version = Column(String(50), default="1.0")

    # 支持的技术栈
    languages = Column(JSON, nullable=True)
    frameworks = Column(JSON, nullable=True)
    build_tools = Column(JSON, nullable=True)
    test_tools = Column(JSON, nullable=True)

    # 适配器配置
    config = Column(JSON, nullable=True)

    # 验证状态
    is_verified = Column(Boolean, default=False)
    last_verified_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
