"""
AI Project Delivery Platform - Pydantic Schemas
定义API请求和响应的数据模型
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum


# ==================== 通用响应模型 ====================

class ResponseModel(BaseModel):
    """统一响应模型"""
    success: bool
    message: Optional[str] = None
    data: Optional[Any] = None


class PageResponseModel(BaseModel):
    """分页响应模型"""
    total: int
    page: int
    page_size: int
    total_pages: int
    items: List[Any]


# ==================== 项目相关模型 ====================

class ProjectStatus(str, Enum):
    """项目状态枚举（对应 FR-02 阶段状态机）"""
    INITIALIZING = "initializing"
    REQUIREMENT_ANALYSIS = "requirement_analysis"
    REQUIREMENT_REVIEW = "requirement_review"   # GAP-02：需求评审门禁
    DESIGN = "design"
    DESIGN_REVIEW = "design_review"             # GAP-02：设计评审门禁
    PROTOTYPING = "prototyping"
    DEVELOPING = "developing"
    FIXING = "fixing"                           # GAP-02：缺陷修复中
    TESTING = "testing"
    DELIVERING = "delivering"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ProjectPriority(str, Enum):
    """项目优先级枚举"""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class ProjectBase(BaseModel):
    """项目基础模型"""
    name: str = Field(..., description="项目名称")
    description: Optional[str] = Field(None, description="项目描述")
    customer: Optional[str] = Field(None, description="客户名称")
    priority: ProjectPriority = Field(default=ProjectPriority.NORMAL, description="优先级")
    due_date: Optional[datetime] = Field(None, description="交付日期")
    technology_type: Optional[str] = Field(None, description="技术类型")
    technology_stack: Optional[Dict[str, Any]] = Field(None, description="技术栈详情")
    template_id: Optional[int] = Field(None, description="模板ID")
    template_name: Optional[str] = Field(None, description="模板名称")
    requirement_text: Optional[str] = Field(None, description="客户需求文本（可选，创建项目时一并提交）")


class ProjectCreate(ProjectBase):
    """创建项目请求"""
    pass


class ProjectUpdate(BaseModel):
    """更新项目请求"""
    name: Optional[str] = None
    description: Optional[str] = None
    customer: Optional[str] = None
    status: Optional[ProjectStatus] = None
    priority: Optional[ProjectPriority] = None
    due_date: Optional[datetime] = None
    needs_human_review: Optional[bool] = None
    human_reviewed: Optional[bool] = None


class ProjectResponse(BaseModel):
    """项目响应模型"""
    id: int
    name: str
    description: Optional[str]
    customer: Optional[str]
    status: ProjectStatus
    priority: ProjectPriority
    due_date: Optional[datetime]
    technology_type: Optional[str]
    technology_stack: Optional[Dict[str, Any]]
    project_path: Optional[str]
    git_repository: Optional[str]
    template_id: Optional[int]
    template_name: Optional[str]
    needs_human_review: bool
    human_reviewed: bool
    extra_data: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]


# ==================== 任务相关模型 ====================

class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"
    REVIEW = "review"        # 执行完成，等待人工验收
    CANCELLED = "cancelled"


class TaskType(str, Enum):
    """任务类型枚举"""
    REQUIREMENT_ANALYSIS = "requirement_analysis"
    DESIGN = "design"
    DEVELOPMENT = "development"
    TESTING = "testing"
    DOCUMENTATION = "documentation"
    PROTOTYPE = "prototype"


class TaskBase(BaseModel):
    """任务基础模型"""
    name: str = Field(..., description="任务名称")
    description: Optional[str] = Field(None, description="任务描述")
    task_type: TaskType = Field(..., description="任务类型")
    priority: int = Field(default=0, description="任务优先级")
    depends_on: Optional[List[int]] = Field(default=[], description="依赖的任务ID列表")
    config: Optional[Dict[str, Any]] = Field(default={}, description="任务配置")
    stage: Optional[str] = Field(None, description="任务所属阶段")
    requires_review: bool = Field(default=False, description="完成后是否需要人工验收")
    files_scope: Optional[List[str]] = Field(None, description="预计修改的文件/目录范围（并行冲突判定用）")
    acceptance: Optional[List[str]] = Field(None, description="验收标准")


class TaskCreate(TaskBase):
    """创建任务请求"""
    project_id: int = Field(..., description="项目ID")


class TaskResponse(BaseModel):
    """任务响应模型"""
    id: int
    project_id: int
    name: str
    description: Optional[str]
    task_type: TaskType
    status: TaskStatus
    priority: int
    depends_on: Optional[List[int]] = None
    config: Optional[Dict[str, Any]] = None
    stage: Optional[str] = None
    requires_review: bool = False
    files_scope: Optional[List[str]] = None
    acceptance: Optional[List[str]] = None
    reject_reason: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    updated_at: datetime


# ==================== Agent执行相关模型 ====================

class AgentRunStatus(str, Enum):
    """Agent执行状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    WAITING = "waiting"  # Plus 额度触达上限，等待恢复（不计失败，ADR-003）
    CANCELLED = "cancelled"  # 人工取消


class AgentType(str, Enum):
    """Agent类型枚举"""
    REQUIREMENT_AGENT = "requirement_agent"
    DESIGN_AGENT = "design_agent"
    DEV_AGENT = "dev_agent"
    TEST_AGENT = "test_agent"
    DOCUMENT_AGENT = "document_agent"
    FIX_AGENT = "fix_agent"


class RunType(str, Enum):
    """运行类型枚举"""
    INITIAL = "initial"
    RETRY = "retry"
    VERIFICATION = "verification"


class AgentRunBase(BaseModel):
    """Agent执行基础模型"""
    agent_type: AgentType = Field(..., description="Agent类型")
    run_type: RunType = Field(default=RunType.INITIAL, description="运行类型")
    config: Optional[Dict[str, Any]] = Field(default={}, description="执行配置")


class AgentRunResponse(BaseModel):
    """Agent执行响应模型"""
    id: int
    task_id: int
    project_id: int
    agent_type: AgentType
    run_type: RunType
    status: AgentRunStatus
    error_message: Optional[str]
    codex_task_id: Optional[str]
    codex_session_id: Optional[str]
    input_tokens: int
    output_tokens: int
    estimated_cost: Optional[float]
    config: Optional[Dict[str, Any]] = None
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    updated_at: datetime


# ==================== 事件相关模型 ====================

class EventSeverity(str, Enum):
    """事件严重程度枚举"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class EventResponse(BaseModel):
    """事件响应模型"""
    id: int
    project_id: int
    task_id: Optional[int]
    agent_run_id: Optional[int]
    event_type: str
    severity: EventSeverity
    message: Optional[str]
    details: Optional[Dict[str, Any]] = None
    context: Optional[Dict[str, Any]] = None
    created_at: datetime


# ==================== 文档产物相关模型 ====================

class DocumentType(str, Enum):
    """文档类型枚举"""
    REQUIREMENTS = "requirements"
    ARCHITECTURE = "architecture"
    DESIGN = "design"
    TEST_REPORT = "test_report"
    DELIVERY = "delivery"
    DEMO = "demo"


class DocumentArtifactResponse(BaseModel):
    """文档产物响应模型"""
    id: int
    project_id: int
    task_id: Optional[int]
    agent_run_id: Optional[int]
    document_type: DocumentType
    document_name: str
    file_path: str
    file_url: Optional[str]
    stage: Optional[str]
    version: str
    created_at: datetime
    updated_at: datetime


# ==================== 模板相关模型 ====================

class TemplateType(str, Enum):
    """模板类型枚举"""
    PROJECT = "project"
    COMPONENT = "component"
    MODULE = "module"


class TemplateResponse(BaseModel):
    """模板响应模型"""
    id: int
    name: str
    description: Optional[str]
    template_type: TemplateType
    supported_technologies: Optional[Dict[str, Any]] = None
    source_path: Optional[str]
    is_active: bool
    config: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime


# ==================== 请求模型 ====================

class ProjectInitializeRequest(BaseModel):
    """项目初始化请求"""
    name: str
    description: Optional[str] = None
    customer: Optional[str] = None
    technology_type: Optional[str] = None
    technology_stack: Optional[Dict[str, Any]] = None
    template_id: Optional[int] = None
    template_name: Optional[str] = None
