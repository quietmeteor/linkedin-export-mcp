# linkedin-export-mcp

A small, read-only [Model Context Protocol](https://modelcontextprotocol.io) (MCP)
server that lets an AI client — Claude Desktop, Claude Code, Cursor, etc. — **read
and extract structured data from your own LinkedIn profile**.

It works entirely from the official data-export archive that LinkedIn lets you
download. There is **no scraping, no browser automation, and no account
credentials** — so it doesn't touch LinkedIn's servers and can't get your account
restricted. You download your data once; the server just parses the CSVs.

## Why this approach

LinkedIn's official API won't return rich profile data without partner approval,
and unofficial scraping violates LinkedIn's Terms of Service and risks your
account. The one fully sanctioned way to get complete access to *your own* profile
data is LinkedIn's data export — which is exactly what this server reads.

> This project is **read-only**. LinkedIn provides no supported way to *write* to
> profile fields (headline, about, experience) via API, so this server does not
> attempt it. Use it to read, analyze, and draft; apply changes on LinkedIn
> yourself.

## 1. Download your LinkedIn data

1. On LinkedIn: **Settings & Privacy → Data Privacy → Get a copy of your data**.
2. Choose the specific data (Profile, Positions, Education, Skills, Connections, …)
   or the full archive.
3. Request it and wait for the email (fast archives arrive in minutes; the full
   one can take up to 24h).
4. Download the ZIP (e.g. `Basic_LinkedInDataExport_....zip`).

You can point the server at the **ZIP directly** or at a folder you extracted it
into — both work.

## 2. Install

```bash
git clone https://github.com/quietmeteor/linkedin-export-mcp.git
cd linkedin-export-mcp
uv sync            # or: pip install -e .
```

## 3. Register the server (once)

You **don't** have to configure the archive path here — you point at the file
from the chat instead (see next section). The config just launches the server:

```json
{
  "mcpServers": {
    "linkedin-export": {
      "command": "uv",
      "args": ["run", "linkedin-export-mcp"],
      "cwd": "/absolute/path/to/linkedin-export-mcp"
    }
  }
}
```

## 4. Point it at your export — from the chat

No config editing, no restarts. Three ways, in order of convenience:

1. **Auto-detect** — just ask. If your export is in Downloads/Desktop, the
   server finds and loads the most recent one:
   > "Find my LinkedIn export and summarize my experience."

2. **Drop the path in the chat** — paste the file path and it loads + remembers
   it (persists across restarts, so you only do this once):
   > "Load my export at C:/Users/you/Downloads/Basic_LinkedInDataExport.zip"

3. **Environment variable** (optional default) — set `LINKEDIN_EXPORT_PATH` in
   the config `env` block if you prefer a fixed path.

> **Dragging the ZIP into the chat window** attaches its *contents* to the model,
> not to this server. The reliable move is to tell the assistant the file's
> **path** (or just say "find my export") — that's what `load_archive` /
> `autodetect_archive` use.

Resolution order: session-loaded → last remembered → `LINKEDIN_EXPORT_PATH` →
single auto-detected candidate.

## Tools

### Archive management

| Tool | Description |
|------|-------------|
| `load_archive(path)` | Load a ZIP/folder by path given in the chat. Remembered across restarts. |
| `autodetect_archive` | Scan Downloads/Desktop/… and load the export (or list candidates). |
| `current_archive` | Show which archive is active and where it resolved from. |
| `unload_archive` | Forget the active/remembered archive. |

### Profile data

| Tool | Description |
|------|-------------|
| `list_sections` | List sections/files present in the archive. |
| `get_profile` | Name, headline, summary/about, location, industry. |
| `get_experience` | Positions: company, title, dates, description. |
| `get_education` | Schools, degrees, fields, dates. |
| `get_skills` | Listed skills. |
| `get_certifications` | Licenses & certifications. |
| `get_projects` | Projects. |
| `get_recommendations` | Recommendations `received` (default) or `given`. |
| `get_connections` | Connections, with `limit` and `search` (can be large). |
| `get_section` | Raw rows for any section by name (languages, honors, …). |
| `get_resume` | Consolidated resume-style Markdown of the whole profile. |

### Example prompts

- "Find my LinkedIn export and list what's in it."
- "Load my export at C:/Users/me/Downloads/Basic_LinkedInDataExport.zip."
- "Summarize my work experience and suggest a tighter headline."
- "Build a resume from my profile as Markdown."
- "Find my connections who work at Google."

## Privacy

Your export contains personal data. The `.gitignore` deliberately excludes ZIPs,
CSVs, and extracted export folders so you never commit it by accident. Keep the
archive outside the repo, or anywhere the server can read it via
`LINKEDIN_EXPORT_PATH`.

## Development

```bash
uv sync --extra dev
uv run pytest
```

## License

MIT — see [LICENSE](LICENSE).
