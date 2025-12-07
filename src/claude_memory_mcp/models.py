"""Pydantic models for Claude Memory MCP."""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class MessageType(str, Enum):
    """Type of message in a session."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    FILE_HISTORY = "file-history-snapshot"


class SessionFormat(str, Enum):
    """Format for session output."""
    FULL = "full"
    SUMMARY = "summary"
    CODE_ONLY = "code_only"


class ToolUse(BaseModel):
    """Represents a tool use in an assistant message."""
    id: str
    name: str
    input: dict[str, Any] = Field(default_factory=dict)


class MessageContent(BaseModel):
    """Content element in an assistant message."""
    type: str
    text: str | None = None
    thinking: str | None = None
    tool_use: ToolUse | None = None


class Message(BaseModel):
    """A single message in a conversation."""
    uuid: str
    parent_uuid: str | None = None
    session_id: str
    timestamp: datetime
    type: MessageType
    subtype: str | None = None
    role: str | None = None
    content: str | list[dict[str, Any]] = ""
    cwd: str | None = None
    git_branch: str | None = None

    @property
    def text_content(self) -> str:
        """Extract plain text content from message."""
        if isinstance(self.content, str):
            return self.content

        texts = []
        for item in self.content:
            if item.get("type") == "text":
                texts.append(item.get("text", ""))
            elif item.get("type") == "thinking":
                texts.append(f"[Thinking: {item.get('thinking', '')[:200]}...]")
        return "\n".join(texts)

    @property
    def code_blocks(self) -> list[tuple[str, str]]:
        """Extract code blocks from content. Returns list of (language, code)."""
        import re
        text = self.text_content
        pattern = r"```(\w*)\n(.*?)```"
        matches = re.findall(pattern, text, re.DOTALL)
        return [(lang or "text", code.strip()) for lang, code in matches]

    @property
    def tool_uses(self) -> list[ToolUse]:
        """Extract tool uses from assistant messages."""
        if isinstance(self.content, str):
            return []

        tools = []
        for item in self.content:
            if item.get("type") == "tool_use":
                tools.append(ToolUse(
                    id=item.get("id", ""),
                    name=item.get("name", ""),
                    input=item.get("input", {})
                ))
        return tools


class Session(BaseModel):
    """A conversation session."""
    id: str
    project_path: str
    project_name: str
    file_path: str
    first_timestamp: datetime | None = None
    last_timestamp: datetime | None = None
    message_count: int = 0
    is_agent: bool = False
    git_branch: str | None = None
    cwd: str | None = None


class Project(BaseModel):
    """A Claude Code project with conversation history."""
    name: str
    path: str
    encoded_path: str
    session_count: int = 0
    last_activity: datetime | None = None
    total_messages: int = 0


class SearchMatch(BaseModel):
    """A search result match."""
    project: str
    session_id: str
    timestamp: datetime
    message_type: str
    matched_text: str
    context_before: list[str] = Field(default_factory=list)
    context_after: list[str] = Field(default_factory=list)
    highlight_positions: list[tuple[int, int]] = Field(default_factory=list)


class CodeSnippet(BaseModel):
    """A code snippet from conversations."""
    project: str
    session_id: str
    timestamp: datetime
    language: str
    code: str
    context: str = ""


class ProjectSummary(BaseModel):
    """Summary of a project's conversation history."""
    project: str
    total_sessions: int
    total_messages: int
    date_range: tuple[datetime, datetime] | None = None
    technologies: dict[str, int] = Field(default_factory=dict)
    main_topics: list[str] = Field(default_factory=list)
    frequently_edited_files: list[str] = Field(default_factory=list)
    common_tools_used: dict[str, int] = Field(default_factory=dict)


class SessionSummary(BaseModel):
    """Summary of a single session."""
    session_id: str
    timestamp: datetime
    duration_minutes: int | None = None
    message_count: int
    summary: str = ""
    files_touched: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    git_branch: str | None = None
