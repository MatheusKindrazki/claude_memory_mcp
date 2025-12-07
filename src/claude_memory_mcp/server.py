"""FastMCP server for Claude Memory MCP."""

from mcp.server.fastmcp import FastMCP

from .indexer import (
    find_code_snippets,
    get_project_summary,
    get_recent_sessions,
    search_conversations,
)
from .models import MessageType, SessionFormat
from .parser import (
    find_project,
    get_session_messages,
    list_projects,
    list_sessions,
)
from .utils import (
    format_code_block,
    format_duration,
    format_file_list,
    format_relative_time,
    format_timestamp,
    format_tools_summary,
    highlight_matches,
    truncate_text,
)


mcp = FastMCP("claude-memory")


@mcp.tool()
def memory_list_projects() -> str:
    """List all projects with Claude Code conversation history.

    Returns a list of projects with their names, paths, number of sessions,
    and last activity time.
    """
    projects = list_projects()

    if not projects:
        return "No projects found with conversation history."

    lines = ["# Claude Code Projects\n"]

    for proj in projects:
        lines.append(f"## {proj.name}")
        lines.append(f"- **Path**: `{proj.path}`")
        lines.append(f"- **Sessions**: {proj.session_count}")
        lines.append(f"- **Messages**: ~{proj.total_messages}")
        lines.append(f"- **Last Activity**: {format_relative_time(proj.last_activity)}")
        lines.append("")

    lines.append(f"\n*Total: {len(projects)} projects*")
    return "\n".join(lines)


@mcp.tool()
def memory_search(
    query: str,
    project: str | None = None,
    limit: int = 10,
    include_context: bool = True
) -> str:
    """Search through Claude Code conversation history.

    Args:
        query: The search term to look for
        project: Optional project name or path to filter results
        limit: Maximum number of results (default: 10)
        include_context: Include surrounding messages for context (default: True)

    Returns:
        Formatted search results with matches and context
    """
    if not query:
        return "Error: Please provide a search query."

    matches = search_conversations(
        query=query,
        project=project,
        limit=limit,
        include_context=include_context
    )

    if not matches:
        project_filter = f" in project '{project}'" if project else ""
        return f"No matches found for '{query}'{project_filter}."

    lines = [f"# Search Results for '{query}'\n"]

    for i, match in enumerate(matches, 1):
        lines.append(f"## Match {i}")
        lines.append(f"- **Project**: {match.project}")
        lines.append(f"- **Session**: `{match.session_id[:8]}...`")
        lines.append(f"- **Time**: {format_timestamp(match.timestamp)}")
        lines.append(f"- **Type**: {match.message_type}")

        if match.context_before:
            lines.append("\n**Context (before):**")
            for ctx in match.context_before:
                lines.append(f"> {truncate_text(ctx, 300)}")

        lines.append("\n**Matched text:**")
        highlighted = highlight_matches(match.matched_text, match.highlight_positions)
        lines.append(f"```\n{highlighted}\n```")

        if match.context_after:
            lines.append("\n**Context (after):**")
            for ctx in match.context_after:
                lines.append(f"> {truncate_text(ctx, 300)}")

        lines.append("\n---\n")

    lines.append(f"*Found {len(matches)} matches*")
    return "\n".join(lines)


@mcp.tool()
def memory_get_project_summary(project: str) -> str:
    """Get a summary of a project's conversation history.

    Args:
        project: Project name or path

    Returns:
        Summary including technologies, common topics, frequently edited files,
        and tool usage statistics
    """
    summary = get_project_summary(project)

    if not summary:
        return f"Project '{project}' not found."

    lines = [f"# Project Summary: {summary.project}\n"]

    lines.append(f"- **Total Sessions**: {summary.total_sessions}")
    lines.append(f"- **Total Messages**: {summary.total_messages}")

    if summary.date_range:
        start, end = summary.date_range
        lines.append(f"- **Date Range**: {format_timestamp(start)} to {format_timestamp(end)}")

    if summary.technologies:
        lines.append("\n## Technologies Detected")
        for tech, count in summary.technologies.items():
            lines.append(f"- {tech} ({count} mentions)")

    if summary.frequently_edited_files:
        lines.append("\n## Frequently Edited Files")
        lines.append(format_file_list(summary.frequently_edited_files))

    if summary.common_tools_used:
        lines.append("\n## Tool Usage")
        lines.append(format_tools_summary(summary.common_tools_used))

    return "\n".join(lines)


@mcp.tool()
def memory_get_recent_sessions(
    project: str,
    limit: int = 5
) -> str:
    """Get recent conversation sessions for a project.

    Args:
        project: Project name or path
        limit: Number of sessions to return (default: 5)

    Returns:
        List of recent sessions with timestamps, duration, and summaries
    """
    sessions = get_recent_sessions(project, limit=limit)

    if not sessions:
        return f"No sessions found for project '{project}'."

    lines = [f"# Recent Sessions\n"]

    for i, session in enumerate(sessions, 1):
        lines.append(f"## Session {i}: `{session.session_id[:12]}...`")
        lines.append(f"- **Time**: {format_timestamp(session.timestamp)}")
        lines.append(f"- **Duration**: {format_duration(session.duration_minutes)}")
        lines.append(f"- **Messages**: {session.message_count}")

        if session.git_branch:
            lines.append(f"- **Branch**: `{session.git_branch}`")

        if session.summary:
            lines.append(f"\n**Started with**: {truncate_text(session.summary, 200)}")

        if session.tools_used:
            lines.append(f"\n**Tools used**: {', '.join(session.tools_used[:5])}")

        if session.files_touched:
            lines.append(f"\n**Files touched**: {len(session.files_touched)}")
            for f in session.files_touched[:5]:
                lines.append(f"  - `{f}`")
            if len(session.files_touched) > 5:
                lines.append(f"  - ... and {len(session.files_touched) - 5} more")

        lines.append("\n---\n")

    return "\n".join(lines)


@mcp.tool()
def memory_get_session_detail(
    session_id: str,
    format: str = "summary"
) -> str:
    """Get details of a specific conversation session.

    Args:
        session_id: Session ID (can be partial, at least 8 characters)
        format: Output format - "full", "summary", or "code_only"

    Returns:
        Session content in the requested format
    """
    # Find the session
    target_session = None
    target_project = None

    for proj in list_projects():
        for session in list_sessions(proj):
            if session.id.startswith(session_id) or session_id in session.id:
                target_session = session
                target_project = proj
                break
        if target_session:
            break

    if not target_session:
        return f"Session '{session_id}' not found."

    messages = get_session_messages(target_session)

    lines = [f"# Session: `{target_session.id}`"]
    lines.append(f"- **Project**: {target_project.name}")
    lines.append(f"- **Path**: `{target_project.path}`")
    lines.append(f"- **Messages**: {len(messages)}")

    if target_session.first_timestamp:
        lines.append(f"- **Started**: {format_timestamp(target_session.first_timestamp)}")
    if target_session.git_branch:
        lines.append(f"- **Branch**: `{target_session.git_branch}`")

    lines.append("\n---\n")

    try:
        output_format = SessionFormat(format.lower())
    except ValueError:
        output_format = SessionFormat.SUMMARY

    if output_format == SessionFormat.CODE_ONLY:
        lines.append("## Code Snippets\n")
        code_count = 0
        for msg in messages:
            if msg.type == MessageType.ASSISTANT:
                for lang, code in msg.code_blocks:
                    code_count += 1
                    lines.append(f"### Snippet {code_count} ({lang})")
                    lines.append(format_code_block(code, lang))
                    lines.append("")

        if code_count == 0:
            lines.append("*No code snippets found in this session.*")

    elif output_format == SessionFormat.FULL:
        lines.append("## Full Conversation\n")
        for msg in messages:
            if msg.type == MessageType.USER:
                lines.append(f"### User ({format_timestamp(msg.timestamp)})")
                lines.append(msg.text_content)
                lines.append("")
            elif msg.type == MessageType.ASSISTANT:
                lines.append(f"### Assistant ({format_timestamp(msg.timestamp)})")
                text = msg.text_content
                # Truncate very long responses
                if len(text) > 2000:
                    lines.append(text[:2000])
                    lines.append("\n*[Truncated - response too long]*")
                else:
                    lines.append(text)
                lines.append("")

    else:  # SUMMARY
        lines.append("## Conversation Summary\n")

        user_messages = [m for m in messages if m.type == MessageType.USER]
        assistant_messages = [m for m in messages if m.type == MessageType.ASSISTANT]

        lines.append(f"- **User messages**: {len(user_messages)}")
        lines.append(f"- **Assistant messages**: {len(assistant_messages)}")

        # Show first few user messages as topics
        lines.append("\n### Topics Discussed")
        for msg in user_messages[:5]:
            lines.append(f"- {truncate_text(msg.text_content, 150)}")

        # Show tools used
        all_tools: list[str] = []
        for msg in messages:
            all_tools.extend([t.name for t in msg.tool_uses])

        if all_tools:
            from collections import Counter
            tool_counts = Counter(all_tools)
            lines.append("\n### Tools Used")
            for tool, count in tool_counts.most_common(10):
                lines.append(f"- {tool}: {count}x")

    return "\n".join(lines)


@mcp.tool()
def memory_find_code_snippets(
    query: str,
    language: str | None = None,
    project: str | None = None,
    limit: int = 10
) -> str:
    """Find code snippets from conversation history.

    Args:
        query: Search term (function name, pattern, etc.)
        language: Optional language filter (python, typescript, etc.)
        project: Optional project filter
        limit: Maximum results (default: 10)

    Returns:
        List of matching code snippets with context
    """
    snippets = find_code_snippets(
        query=query,
        language=language,
        project=project,
        limit=limit
    )

    if not snippets:
        filters = []
        if language:
            filters.append(f"language={language}")
        if project:
            filters.append(f"project={project}")
        filter_str = f" ({', '.join(filters)})" if filters else ""
        return f"No code snippets found for '{query}'{filter_str}."

    lines = [f"# Code Snippets for '{query}'\n"]

    for i, snippet in enumerate(snippets, 1):
        lines.append(f"## Snippet {i}")
        lines.append(f"- **Project**: {snippet.project}")
        lines.append(f"- **Session**: `{snippet.session_id[:8]}...`")
        lines.append(f"- **Time**: {format_timestamp(snippet.timestamp)}")
        lines.append(f"- **Language**: {snippet.language}")

        if snippet.context:
            lines.append(f"\n**Context**: {truncate_text(snippet.context, 200)}")

        lines.append("\n**Code:**")
        lines.append(format_code_block(snippet.code, snippet.language))
        lines.append("\n---\n")

    lines.append(f"*Found {len(snippets)} code snippets*")
    return "\n".join(lines)


def main():
    """Run the MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
