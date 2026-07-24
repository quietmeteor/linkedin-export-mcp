"""LinkedIn Export MCP — read-only MCP server over your LinkedIn data.

Two data sources, same tools:
  * a local data-export archive (ZIP/folder), and
  * the live Member Data Portability API (EU/EEA members).
"""

from .api import ApiError, LinkedInApiSource
from .archive import ArchiveError, LinkedInArchive
from .resolver import SourceResolver

# Backwards-compatible alias.
ArchiveResolver = SourceResolver

__version__ = "0.3.0"
__all__ = [
    "LinkedInArchive",
    "ArchiveError",
    "LinkedInApiSource",
    "ApiError",
    "SourceResolver",
    "ArchiveResolver",
    "__version__",
]
