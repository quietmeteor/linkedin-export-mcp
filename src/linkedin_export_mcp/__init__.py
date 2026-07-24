"""LinkedIn Export MCP — read-only MCP server over your LinkedIn data export."""

from .archive import ArchiveError, LinkedInArchive
from .resolver import ArchiveResolver

__version__ = "0.2.0"
__all__ = ["LinkedInArchive", "ArchiveError", "ArchiveResolver", "__version__"]
