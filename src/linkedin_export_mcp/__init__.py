"""LinkedIn Export MCP — read-only MCP server over your LinkedIn data export."""

from .archive import ArchiveError, LinkedInArchive

__version__ = "0.1.0"
__all__ = ["LinkedInArchive", "ArchiveError", "__version__"]
