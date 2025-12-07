"""Indexer and search functionality for Claude Memory MCP."""

import re
from collections import Counter
from datetime import datetime

from .models import (
    CodeSnippet,
    Message,
    MessageType,
    Project,
    ProjectSummary,
    SearchMatch,
    Session,
    SessionSummary,
)
from .parser import (
    find_project,
    get_session_messages,
    list_projects,
    list_sessions,
    parse_messages,
    search_in_session,
)


def search_conversations(
    query: str,
    project: str | None = None,
    limit: int = 10,
    include_context: bool = True,
    context_lines: int = 2
) -> list[SearchMatch]:
    """Search for a query across all conversations.

    Args:
        query: Search term
        project: Optional project name/path to filter by
        limit: Maximum number of results
        include_context: Whether to include surrounding messages
        context_lines: Number of context messages before/after

    Returns:
        List of search matches
    """
    matches: list[SearchMatch] = []

    # Get projects to search
    if project:
        proj = find_project(project)
        projects = [proj] if proj else []
    else:
        projects = list_projects()

    for proj in projects:
        sessions = list_sessions(proj)

        for session in sessions:
            if session.is_agent:  # Skip agent sessions for cleaner results
                continue

            # Get all messages for context
            all_messages = get_session_messages(session) if include_context else []
            message_index = {m.uuid: i for i, m in enumerate(all_messages)}

            for message, positions in search_in_session(session, query):
                if len(matches) >= limit:
                    break

                # Get context
                context_before: list[str] = []
                context_after: list[str] = []

                if include_context and message.uuid in message_index:
                    idx = message_index[message.uuid]

                    # Get previous messages
                    for i in range(max(0, idx - context_lines), idx):
                        msg = all_messages[i]
                        if msg.type in (MessageType.USER, MessageType.ASSISTANT):
                            context_before.append(
                                f"[{msg.type.value}]: {msg.text_content[:200]}..."
                                if len(msg.text_content) > 200
                                else f"[{msg.type.value}]: {msg.text_content}"
                            )

                    # Get next messages
                    for i in range(idx + 1, min(len(all_messages), idx + context_lines + 1)):
                        msg = all_messages[i]
                        if msg.type in (MessageType.USER, MessageType.ASSISTANT):
                            context_after.append(
                                f"[{msg.type.value}]: {msg.text_content[:200]}..."
                                if len(msg.text_content) > 200
                                else f"[{msg.type.value}]: {msg.text_content}"
                            )

                # Extract matched text with some surrounding context
                text = message.text_content
                if positions:
                    start = max(0, positions[0][0] - 100)
                    end = min(len(text), positions[-1][1] + 100)
                    matched_text = text[start:end]
                    if start > 0:
                        matched_text = "..." + matched_text
                    if end < len(text):
                        matched_text = matched_text + "..."
                else:
                    matched_text = text[:300] + "..." if len(text) > 300 else text

                matches.append(SearchMatch(
                    project=proj.name,
                    session_id=session.id,
                    timestamp=message.timestamp,
                    message_type=message.type.value,
                    matched_text=matched_text,
                    context_before=context_before,
                    context_after=context_after,
                    highlight_positions=positions
                ))

            if len(matches) >= limit:
                break

        if len(matches) >= limit:
            break

    return matches


def find_code_snippets(
    query: str,
    language: str | None = None,
    project: str | None = None,
    limit: int = 10
) -> list[CodeSnippet]:
    """Find code snippets matching a query.

    Args:
        query: Search term (function name, pattern, etc.)
        language: Optional language filter
        project: Optional project filter
        limit: Maximum results

    Returns:
        List of matching code snippets
    """
    snippets: list[CodeSnippet] = []
    pattern = re.compile(re.escape(query), re.IGNORECASE)

    # Get projects to search
    if project:
        proj = find_project(project)
        projects = [proj] if proj else []
    else:
        projects = list_projects()

    for proj in projects:
        sessions = list_sessions(proj)

        for session in sessions:
            for message in parse_messages(session):
                if message.type != MessageType.ASSISTANT:
                    continue

                for lang, code in message.code_blocks:
                    # Filter by language if specified
                    if language and lang.lower() != language.lower():
                        continue

                    # Check if query matches
                    if not pattern.search(code):
                        continue

                    # Get context (the text around the code block)
                    context = message.text_content[:200]
                    if "```" in context:
                        context = context.split("```")[0].strip()

                    snippets.append(CodeSnippet(
                        project=proj.name,
                        session_id=session.id,
                        timestamp=message.timestamp,
                        language=lang,
                        code=code,
                        context=context
                    ))

                    if len(snippets) >= limit:
                        break

                if len(snippets) >= limit:
                    break
            if len(snippets) >= limit:
                break
        if len(snippets) >= limit:
            break

    return snippets


def get_project_summary(project_query: str) -> ProjectSummary | None:
    """Generate a summary of a project's conversation history.

    Args:
        project_query: Project name or path

    Returns:
        ProjectSummary or None if project not found
    """
    proj = find_project(project_query)
    if not proj:
        return None

    sessions = list_sessions(proj)

    # Collect statistics
    all_timestamps: list[datetime] = []
    technologies: Counter[str] = Counter()
    tools_used: Counter[str] = Counter()
    files_edited: Counter[str] = Counter()
    topics: Counter[str] = Counter()
    total_messages = 0

    # Technology detection patterns
    tech_patterns = {
        "Python": r"\b(python|\.py|pip|pytest|fastapi|django|flask)\b",
        "TypeScript": r"\b(typescript|\.tsx?|npm|yarn|react|next\.?js)\b",
        "JavaScript": r"\b(javascript|\.js|node|npm|yarn)\b",
        "Rust": r"\b(rust|cargo|\.rs)\b",
        "Go": r"\b(golang|\.go|go mod)\b",
        "Docker": r"\b(docker|dockerfile|container|podman)\b",
        "PostgreSQL": r"\b(postgres|postgresql|psql)\b",
        "MongoDB": r"\b(mongodb|mongo)\b",
        "Redis": r"\b(redis)\b",
        "AWS": r"\b(aws|s3|ec2|lambda|dynamodb)\b",
        "Git": r"\b(git|github|gitlab)\b",
    }

    for session in sessions:
        for message in parse_messages(session):
            total_messages += 1
            all_timestamps.append(message.timestamp)

            text = message.text_content.lower()

            # Detect technologies
            for tech, pattern in tech_patterns.items():
                if re.search(pattern, text, re.IGNORECASE):
                    technologies[tech] += 1

            # Count tool uses
            for tool in message.tool_uses:
                tools_used[tool.name] += 1

                # Track files from Read/Write/Edit tools
                if tool.name in ("Read", "Write", "Edit"):
                    file_path = tool.input.get("file_path") or tool.input.get("path")
                    if file_path:
                        files_edited[file_path] += 1

    # Calculate date range
    date_range = None
    if all_timestamps:
        date_range = (min(all_timestamps), max(all_timestamps))

    return ProjectSummary(
        project=proj.name,
        total_sessions=len(sessions),
        total_messages=total_messages,
        date_range=date_range,
        technologies=dict(technologies.most_common(10)),
        main_topics=[],  # Could be enhanced with NLP
        frequently_edited_files=[f for f, _ in files_edited.most_common(10)],
        common_tools_used=dict(tools_used.most_common(15))
    )


def get_session_summary(session: Session) -> SessionSummary:
    """Generate a summary of a single session.

    Args:
        session: The session to summarize

    Returns:
        SessionSummary
    """
    messages = get_session_messages(session)

    # Calculate duration
    duration = None
    if session.first_timestamp and session.last_timestamp:
        delta = session.last_timestamp - session.first_timestamp
        duration = int(delta.total_seconds() / 60)

    # Collect tools and files
    tools: Counter[str] = Counter()
    files: set[str] = set()

    # Get first user message as summary
    summary = ""
    for msg in messages:
        if msg.type == MessageType.USER and msg.text_content:
            summary = msg.text_content[:300]
            if len(msg.text_content) > 300:
                summary += "..."
            break

    for msg in messages:
        for tool in msg.tool_uses:
            tools[tool.name] += 1

            if tool.name in ("Read", "Write", "Edit"):
                file_path = tool.input.get("file_path") or tool.input.get("path")
                if file_path:
                    files.add(file_path)

    return SessionSummary(
        session_id=session.id,
        timestamp=session.first_timestamp or datetime.now(),
        duration_minutes=duration,
        message_count=len(messages),
        summary=summary,
        files_touched=list(files)[:20],
        tools_used=[t for t, _ in tools.most_common(10)],
        git_branch=session.git_branch
    )


def get_recent_sessions(
    project_query: str,
    limit: int = 5,
    include_agents: bool = False
) -> list[SessionSummary]:
    """Get recent sessions for a project with summaries.

    Args:
        project_query: Project name or path
        limit: Maximum number of sessions
        include_agents: Whether to include agent sessions

    Returns:
        List of session summaries
    """
    proj = find_project(project_query)
    if not proj:
        return []

    sessions = list_sessions(proj)

    # Filter out agents if requested
    if not include_agents:
        sessions = [s for s in sessions if not s.is_agent]

    # Take only the most recent
    sessions = sessions[:limit]

    return [get_session_summary(s) for s in sessions]
