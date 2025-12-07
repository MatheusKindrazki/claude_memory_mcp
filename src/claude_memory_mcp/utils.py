"""Utility functions for Claude Memory MCP."""

from datetime import datetime


def format_timestamp(dt: datetime | None) -> str:
    """Format a datetime for display."""
    if dt is None:
        return "Unknown"
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def format_relative_time(dt: datetime | None) -> str:
    """Format a datetime as relative time (e.g., '2 hours ago')."""
    if dt is None:
        return "Unknown"

    now = datetime.now(dt.tzinfo)
    delta = now - dt

    seconds = delta.total_seconds()
    if seconds < 60:
        return "just now"
    elif seconds < 3600:
        minutes = int(seconds / 60)
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    elif seconds < 86400:
        hours = int(seconds / 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    elif seconds < 604800:
        days = int(seconds / 86400)
        return f"{days} day{'s' if days != 1 else ''} ago"
    else:
        return format_timestamp(dt)


def truncate_text(text: str, max_length: int = 200, suffix: str = "...") -> str:
    """Truncate text to a maximum length."""
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def highlight_matches(text: str, positions: list[tuple[int, int]], marker: str = "**") -> str:
    """Add highlight markers around matched positions in text."""
    if not positions:
        return text

    # Sort positions by start
    sorted_positions = sorted(positions, key=lambda x: x[0])

    result = []
    last_end = 0

    for start, end in sorted_positions:
        # Add text before this match
        result.append(text[last_end:start])
        # Add highlighted match
        result.append(f"{marker}{text[start:end]}{marker}")
        last_end = end

    # Add remaining text
    result.append(text[last_end:])

    return "".join(result)


def format_file_list(files: list[str], max_items: int = 10) -> str:
    """Format a list of files for display."""
    if not files:
        return "No files"

    display_files = files[:max_items]
    result = "\n".join(f"  - {f}" for f in display_files)

    if len(files) > max_items:
        result += f"\n  ... and {len(files) - max_items} more"

    return result


def format_tools_summary(tools: dict[str, int]) -> str:
    """Format a tools usage summary."""
    if not tools:
        return "No tools used"

    lines = [f"  - {name}: {count}x" for name, count in sorted(tools.items(), key=lambda x: -x[1])]
    return "\n".join(lines)


def format_duration(minutes: int | None) -> str:
    """Format a duration in minutes."""
    if minutes is None:
        return "Unknown duration"

    if minutes < 1:
        return "< 1 minute"
    elif minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    else:
        hours = minutes // 60
        remaining_minutes = minutes % 60
        if remaining_minutes == 0:
            return f"{hours} hour{'s' if hours != 1 else ''}"
        return f"{hours}h {remaining_minutes}m"


def format_code_block(code: str, language: str = "") -> str:
    """Format code as a markdown code block."""
    return f"```{language}\n{code}\n```"


def clean_text_for_display(text: str) -> str:
    """Clean text for display by removing excessive whitespace."""
    import re
    # Replace multiple newlines with double newline
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Replace multiple spaces with single space
    text = re.sub(r" {2,}", " ", text)
    return text.strip()
