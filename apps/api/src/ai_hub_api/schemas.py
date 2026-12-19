from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str = ""


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    hub_id: str
    role: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    role: str
    default_session_mode: str
    operator_mode_enabled: bool
    preferred_model_tier: str = "auto"
    thinking_level: str = "auto"
    active_conversation_id: uuid.UUID | None = None


class ConversationCreate(BaseModel):
    title: str = "New chat"
    session_mode: str = "ask"
    agent_id: str | None = None
    model_tier: str | None = None
    channel: str | None = None


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class InviteUserRequest(BaseModel):
    email: EmailStr
    password: str | None = Field(default=None, min_length=8)
    display_name: str = ""
    role: str = "member"


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    session_mode: str
    agent_id: str | None
    model_tier: str
    channel: str
    created_at: datetime | None = None
    active: bool = False


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    role: str
    is_active: bool
    telegram_user_id: str | None = None
    created_at: datetime | None = None


class AdminUserUpdate(BaseModel):
    password: str | None = Field(default=None, min_length=8)
    is_active: bool | None = None
    display_name: str | None = None
    role: str | None = None


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    channel: str = "web"
    created_at: datetime | None = None


class ChatRequest(BaseModel):
    conversation_id: uuid.UUID | None = None
    message: str = ""
    session_mode: str | None = None
    agent_id: str | None = None
    model_tier: str | None = None
    thinking_level: str | None = None
    boost: bool = False
    channel: str = "web"
    auto_route: bool = True
    # Skills: manual pin / disable / preset (procedures, not agents)
    skill_ids: list[str] | None = None
    disabled_skills: list[str] | None = None
    disable_auto_skills: bool = False
    skill_preset: str | None = None
    # Multimodal / files
    image_base64: str | None = None
    image_mime: str | None = "image/jpeg"
    file_ids: list[str] | None = None
    user_provider_id: uuid.UUID | None = None
    user_provider_model: str | None = None
    local_device_id: str | None = None
    local_model: str | None = None


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    reply: str
    agent_id: str | None
    session_mode: str
    model: str
    tier: str
    cost_usd: float
    mocked: bool = False
    pending_approvals: list[dict] | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    thinking_level: str = "auto"
    model_pref: str = "auto"
    provider: str | None = None
    usage_footer: str = ""
    attachments: list[dict] | None = None
    # Agent visibility: tool calls + model reasoning (when provider returns it)
    tool_trace: list[dict] | None = None
    reasoning: str | None = None
    request_id: str | None = None
    suggested_mode: str | None = None
    suggested_mode_reason: str | None = None
    applied_skills: list[dict] | None = None
    skill_intents: list[str] | None = None


class MemoryUpsert(BaseModel):
    scope: str
    content: str
    key: str = ""
    project_id: uuid.UUID | None = None


class ProfileUpdate(BaseModel):
    communication_style: str | None = None
    code_preferences: str | None = None
    review_preferences: str | None = None
    forbidden: list[str] | None = None
    favorite_stack: list[str] | None = None
    tasking_style: str | None = None
    confirmation_style: str | None = None
    default_session_mode: str | None = None
    notes: str | None = None


class ProjectCreate(BaseModel):
    name: str
    mode: str  # remote|local
    git_url: str | None = None
    local_alias: str | None = None
    upload_mode: str = "snippets"


class TaskCreate(BaseModel):
    title: str
    agent_id: str | None = None
    conversation_id: uuid.UUID | None = None
    needs_confirmation: bool = False
    handler: str = "echo"
    payload: dict[str, Any] | None = None
    idempotency_key: str | None = None
    project_id: uuid.UUID | None = None
    kind: str | None = None
    correlation_id: str | None = None
    requested_capabilities: list[str] | None = None
    max_attempts: int | None = None


class McpRegister(BaseModel):
    name: str
    transport: str = "stdio"
    config: dict[str, Any] = Field(default_factory=dict)


class McpServerUpdate(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    config: dict[str, Any] | None = None


class McpGrantIn(BaseModel):
    server_id: uuid.UUID
    # At least one of role / user_id required (validated in manager).
    role: str | None = None
    user_id: uuid.UUID | None = None
    # NULL = tenant-wide; set = project-scoped (exact match at enforcement).
    project_id: uuid.UUID | None = None
    tool_allow: list[str] = Field(default_factory=lambda: ["*"])
    tool_deny: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None


class McpInvokeIn(BaseModel):
    server_id: uuid.UUID
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    # Verified project membership only — never trust hub/user/role from arguments.
    project_id: uuid.UUID | None = None
    # Elevated MCP risk tools require explicit approval (or AIHUB_APPROVALS_MEMORY tests).
    approved: bool = False


class OperatorEnable(BaseModel):
    password: str
    ttl_minutes: int = 60


class SecretCardTest(BaseModel):
    provider: str
    value: str


class DeviceSessionCreate(BaseModel):
    device_name: str = "vscode"


class BridgeContextPreview(BaseModel):
    snippets: list[dict[str, Any]]
    allow_roots: list[str] = Field(default_factory=list)
