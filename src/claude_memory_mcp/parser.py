"""Parser for Claude Code JSONL conversation files."""

import json
import os
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path

from .models import Message, MessageType, Project, Session


CLAUDE_PROJECTS_DIR = Path.home() / ".claude" / "projects"


def decode_project_path(encoded_path: str) -> str:
    """Decode a project directory name back to the original path.

    Example: -Users-john-myproject -> /Users/john/myproject
    """
    if encoded_path.startswith("-"):
        return "/" + encoded_path[1:].replace("-", "/")
    return encoded_path.replace("-", "/")


def encode_project_path(path: str) -> str:
    """Encode a project path to directory name format.

    Example: /Users/john/myproject -> -Users-john-myproject
    """
    return path.replace("/", "-")


def get_project_name(path: str) -> str:
    """Extract a friendly project name from a path."""
    return Path(path).name


def list_projects() -> list[Project]:
    """List all projects with conversation history."""
    if not CLAUDE_PROJECTS_DIR.exists():
        return []

    projects = []
    for item in CLAUDE_PROJECTS_DIR.iterdir():
        if not item.is_dir() or item.name.startswith("."):
            continue

        decoded_path = decode_project_path(item.name)
        project_name = get_project_name(decoded_path)

        # Count sessions and find last activity
        session_files = list(item.glob("*.jsonl"))
        session_count = len(session_files)

        if session_count == 0:
            continue

        # Get last modified time
        last_activity = None
        total_messages = 0

        for sf in session_files:
            mtime = datetime.fromtimestamp(sf.stat().st_mtime)
            if last_activity is None or mtime > last_activity:
                last_activity = mtime

            # Count non-empty lines for message count estimate
            if sf.stat().st_size > 0:
                with open(sf, "r", encoding="utf-8", errors="ignore") as f:
                    total_messages += sum(1 for line in f if line.strip())

        projects.append(Project(
            name=project_name,
            path=decoded_path,
            encoded_path=item.name,
            session_count=session_count,
            last_activity=last_activity,
            total_messages=total_messages
        ))

    # Sort by last activity
    min_dt = datetime.min.replace(tzinfo=timezone.utc)
    projects.sort(key=lambda p: p.last_activity.replace(tzinfo=timezone.utc) if p.last_activity else min_dt, reverse=True)
    return projects


def find_project(query: str) -> Project | None:
    """Find a project by name or path (partial match)."""
    projects = list_projects()
    query_lower = query.lower()

    # Exact match first
    for project in projects:
        if project.name.lower() == query_lower or project.path.lower() == query_lower:
            return project

    # Partial match
    for project in projects:
        if query_lower in project.name.lower() or query_lower in project.path.lower():
            return project

    return None


def get_project_dir(project: Project) -> Path:
    """Get the directory path for a project."""
    return CLAUDE_PROJECTS_DIR / project.encoded_path


def list_sessions(project: Project) -> list[Session]:
    """List all sessions for a project."""
    project_dir = get_project_dir(project)
    if not project_dir.exists():
        return []

    sessions = []
    for jsonl_file in project_dir.glob("*.jsonl"):
        if jsonl_file.stat().st_size == 0:
            continue

        session_id = jsonl_file.stem
        is_agent = session_id.startswith("agent-")

        # Parse first and last messages for timestamps
        first_ts = None
        last_ts = None
        message_count = 0
        git_branch = None
        cwd = None

        try:
            with open(jsonl_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                        message_count += 1

                        ts_str = data.get("timestamp")
                        if ts_str:
                            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                            if first_ts is None:
                                first_ts = ts
                            last_ts = ts

                        if git_branch is None:
                            git_branch = data.get("gitBranch")
                        if cwd is None:
                            cwd = data.get("cwd")
                    except (json.JSONDecodeError, ValueError):
                        continue
        except Exception:
            continue

        sessions.append(Session(
            id=session_id,
            project_path=project.path,
            project_name=project.name,
            file_path=str(jsonl_file),
            first_timestamp=first_ts,
            last_timestamp=last_ts,
            message_count=message_count,
            is_agent=is_agent,
            git_branch=git_branch,
            cwd=cwd
        ))

    # Sort by last timestamp
    min_dt = datetime.min.replace(tzinfo=timezone.utc)
    sessions.sort(key=lambda s: s.last_timestamp if s.last_timestamp else min_dt, reverse=True)
    return sessions


def parse_messages(session: Session) -> Generator[Message, None, None]:
    """Parse all messages from a session file. Uses generator for memory efficiency."""
    file_path = Path(session.file_path)
    if not file_path.exists():
        return

    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if not line.strip():
                continue

            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue

            msg_type_str = data.get("type", "")
            try:
                msg_type = MessageType(msg_type_str)
            except ValueError:
                continue  # Skip unknown types

            # Extract content
            message_data = data.get("message", {})
            role = message_data.get("role") if message_data else None
            content = message_data.get("content", "") if message_data else data.get("content", "")

            # Parse timestamp
            ts_str = data.get("timestamp")
            try:
                timestamp = datetime.fromisoformat(ts_str.replace("Z", "+00:00")) if ts_str else datetime.now(timezone.utc)
            except ValueError:
                timestamp = datetime.now(timezone.utc)

            yield Message(
                uuid=data.get("uuid", ""),
                parent_uuid=data.get("parentUuid"),
                session_id=data.get("sessionId", session.id),
                timestamp=timestamp,
                type=msg_type,
                subtype=data.get("subtype"),
                role=role,
                content=content,
                cwd=data.get("cwd"),
                git_branch=data.get("gitBranch")
            )


def get_session_messages(session: Session) -> list[Message]:
    """Get all messages from a session as a list."""
    return list(parse_messages(session))


def search_in_session(
    session: Session,
    query: str,
    case_sensitive: bool = False
) -> Generator[tuple[Message, list[tuple[int, int]]], None, None]:
    """Search for a query in session messages. Yields (message, match_positions)."""
    import re

    flags = 0 if case_sensitive else re.IGNORECASE
    pattern = re.compile(re.escape(query), flags)

    for message in parse_messages(session):
        text = message.text_content
        matches = list(pattern.finditer(text))

        if matches:
            positions = [(m.start(), m.end()) for m in matches]
            yield message, positions
