# linkedin-export-mcp

[![tests](https://github.com/quietmeteor/linkedin-export-mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/quietmeteor/linkedin-export-mcp/actions/workflows/tests.yml)

A small, read-only [Model Context Protocol](https://modelcontextprotocol.io) (MCP)
server that lets an AI client (Claude Desktop, Claude Code, Cursor and others)
**read and extract structured data from your own LinkedIn profile**.

It reads your data through **official, sanctioned channels only**: no scraping,
no browser automation, no account passwords, so it can't get your account
restricted. There are two data sources, and every tool works the same against
either:

- **Local export archive** (anyone, anywhere): parse the ZIP/CSV archive
  LinkedIn lets you download.
- **Live Member Data Portability API** (EU/EEA and Switzerland members): read
  your data straight from LinkedIn over OAuth, always current, no manual export.

## Why this approach

LinkedIn's official API won't return rich profile data without partner approval,
and unofficial scraping violates LinkedIn's Terms of Service and risks your
account. The one fully sanctioned way to get complete access to *your own*
profile data is LinkedIn's data export, which is exactly what this server reads.

> This project is **read-only**. LinkedIn provides no supported way to *write*
> to profile fields (headline, about, experience) via API, so this server does
> not attempt it. Use it to read, analyze and draft; apply changes on LinkedIn
> yourself.

## Which source should I use?

| | Local export archive | Live API (Member Data Portability) |
|---|---|---|
| Who can use it | Anyone | EU/EEA and Switzerland members only |
| Freshness | Snapshot at export time | Live, always current |
| One-time setup | Download a ZIP | Register a dev app and generate a token |
| How you point at it | `load_archive` / auto-detect | `connect_api(token)` |

If you're in the EU and want zero manual downloads, use the API (below).
Otherwise use the archive.

---

# Option A: local export archive

## 1. Download your LinkedIn data

1. On LinkedIn: **Settings & Privacy → Data Privacy → Get a copy of your data**.
2. Choose the specific data (Profile, Positions, Education, Skills,
   Connections, …) or the full archive.
3. Request it and wait for the email (fast archives arrive in minutes; the full
   one can take up to 24h).
4. Download the ZIP (e.g. `Basic_LinkedInDataExport_....zip`).

You can point the server at the **ZIP directly** or at a folder you extracted it
into. Both work.

## 2. Install

```bash
git clone https://github.com/quietmeteor/linkedin-export-mcp.git
cd linkedin-export-mcp
uv sync            # or: pip install -e .
```

## 3. Register the server (once)

You **don't** have to configure the archive path here; you point at the file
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

## 4. Point it at your export, from the chat

No config editing, no restarts. Three ways, in order of convenience:

1. **Auto-detect.** Just ask. If your export is in Downloads or Desktop, the
   server finds and loads the most recent one:
   > "Find my LinkedIn export and summarize my experience."

2. **Drop the path in the chat.** Paste the file path and it loads and
   remembers it (persists across restarts, so you only do this once):
   > "Load my export at C:/Users/you/Downloads/Basic_LinkedInDataExport.zip"

3. **Environment variable** (optional default). Set `LINKEDIN_EXPORT_PATH` in
   the config `env` block if you prefer a fixed path.

> **Dragging the ZIP into the chat window** attaches its *contents* to the
> model, not to this server. The reliable move is to tell the assistant the
> file's **path** (or just say "find my export"); that's what `load_archive` /
> `autodetect_archive` use.

Resolution order: session-loaded → last remembered → `LINKEDIN_EXPORT_PATH` →
single auto-detected candidate.

---

# Option B: live API (EU/EEA and Switzerland)

LinkedIn's **Member Data Portability API** (built for the EU Digital Markets
Act) lets you read your own data over OAuth: no downloads, always current.
Same tools, live data.

## 1. Create a developer app (one time)

1. Go to <https://developer.linkedin.com> → **Create app**.
2. **Important:** associate it with the special page
   **"Member Data Portability (Member) Default Company"** (do *not* make a new
   Company Page). Access is only granted to apps using that page.
3. On the app's **Products** tab, click **Request access** for
   **Member Data Portability API (Member)** and accept the terms.

## 2. Generate an access token

1. In the developer portal: **Docs and tools → OAuth Token Tools → Create token**.
2. Select your app, choose scope **`r_dma_portability_self_serve`**, and click
   **Request access token**.
3. Log in and **Allow** the consent screen. Copy the token.

## 3. Connect from the chat

> "Connect to the LinkedIn API with token `AQV...`"

That calls `connect_api(token)`. The token is remembered across restarts, and
LinkedIn then serves your live data. You can also set it via the
`LINKEDIN_ACCESS_TOKEN` env var.

> **Notes.** Available only to members in the EEA/Switzerland. After you first
> consent, some domains (e.g. posts/history) are collated by LinkedIn and may
> take a little while to become available. Tokens expire: if a tool reports a
> 401, generate a fresh token and `connect_api` again.

---

## Tools

### Data-source management

| Tool | Description |
|------|-------------|
| `load_archive(path)` | Load a ZIP/folder by path given in the chat. Remembered across restarts. |
| `autodetect_archive` | Scan Downloads/Desktop/… and load the export (or list candidates). |
| `connect_api(token)` | Connect the live Member Data Portability API (EU). Remembered across restarts. |
| `current_archive` | Show which source is active and where it resolved from. |
| `unload_archive` / `disconnect_api` | Forget the active/remembered source or token. |

> Resolution across restarts prefers whichever source you used **last** (API or
> archive), then env vars, then auto-detection.

### Profile data

| Tool | Description |
|------|-------------|
| `list_sections` | List sections/files present in the archive. |
| `get_profile` | Name, headline, summary/about, location, industry. |
| `get_experience` | Positions: company, title, dates, description. |
| `get_education` | Schools, degrees, fields, dates. |
| `get_skills` | Listed skills. |
| `get_certifications` | Licenses and certifications. |
| `get_projects` | Projects. |
| `get_recommendations` | Recommendations `received` (default) or `given`. The live API returns both together, and the result says so. |
| `get_connections` | Connections, with `limit` and `search` (can be large). |
| `get_section` | Raw rows for any section by name (languages, honors, …). |
| `get_resume` | Consolidated resume-style Markdown of the whole profile. |

### Example prompts

- "Find my LinkedIn export and list what's in it."
- "Load my export at C:/Users/me/Downloads/Basic_LinkedInDataExport.zip."
- "Connect to the LinkedIn API with token AQV… and build my resume." (EU)
- "Summarize my work experience and suggest a tighter headline."
- "Build a resume from my profile as Markdown."
- "Find my connections who work at Google."

## Privacy

Your export contains personal data. The `.gitignore` deliberately excludes ZIPs,
CSVs and extracted export folders so you never commit it by accident. Keep the
archive outside the repo, or anywhere the server can read it via
`LINKEDIN_EXPORT_PATH`.

The server remembers your archive path and API token in
`~/.linkedin-export-mcp/state.json`. On macOS and Linux that file is created
readable by your user only (mode 0600, in a 0700 folder). A token you paste
into the chat also ends up in the conversation history of your AI client; if
you'd rather keep it out, set `LINKEDIN_ACCESS_TOKEN` in the server's `env`
block instead. `disconnect_api` deletes the saved token.

## Development

```bash
uv sync --extra dev
uv run pytest
```

## License

MIT. See [LICENSE](LICENSE).
