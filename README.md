# FAHIM AI — Personal Business Workspace

**FAHIM AI v6.5-beta** is an existing Streamlit application for AI-assisted work, business research and the Fahim Graphic Design lead workflow. This branch extends the current application; it is not a rebuild.

## Core capabilities

- Multi-provider chat through configured NaraRouter, Gemini, Groq, OpenRouter and Claude integrations.
- Free-first Auto routing through configured NaraRouter, Groq and zero-published-price OpenRouter models. Provider pricing can change; set spending limits with each provider.
- Conversation context, file uploads, web search and image search.
- Client Finder for Portugal and UK business candidates. A candidate is retained only after a public website fetch and category-term match.
- Lead Pipeline with statuses, follow-up drafts, JSON backup/restore and optional Supabase persistence.
- Seven-stage Agent Team that retains completed outputs if a later stage fails.
- Restricted public URL fetching that blocks local/private/reserved destinations, validates redirects and limits response size.

The app does not send emails, WhatsApp messages or social DMs, publish designs, or purchase services.

## Seven-agent workflow

1. **Research Agent** — supplied facts, sources and evidence gaps.
2. **Business Strategy Agent** — service fit and value proposition.
3. **Lead Discovery Agent** — further public evidence to seek; no fabricated leads.
4. **Lead Qualification Agent** — transparent evidence/readiness scoring.
5. **Outreach Agent** — first-contact draft.
6. **Follow-up Agent** — conditional follow-up plan and draft.
7. **Performance Analysis Agent** — supplied outcome analysis or a tracking framework.

Transient provider failures receive one bounded retry. Auto routing falls through the configured free-first providers. Completed agent stages remain in Streamlit session state and can be downloaded as a partial JSON report. Agent-run history is not yet stored in a dedicated database table.

See [AGENT_TEAM_README.md](AGENT_TEAM_README.md).

## Prospect evidence and scoring

Client Hunter and Client Finder separate fetched page evidence from AI suggestions. The evidence score measures research completeness, not purchase intent or conversion probability. Text/HTML checks do not verify visual design quality. Manually inspect the website and current creative assets before contacting a business.

Public email addresses, phone numbers and social links are included only when found on the checked public page. A search result or website fetch does not prove buying intent.

See [CLIENT_HUNTER_README.md](CLIENT_HUNTER_README.md).

## Private workspace access

The app requires a shared workspace password configured in Streamlit Secrets.

For Streamlit Community Cloud, open **Settings → Secrets** and add:

```toml
APP_PASSWORD = "replace-with-a-long-random-password"
```

Use a long, unique password. Never commit it to GitHub or put it in source code. If `APP_PASSWORD` is missing, the app remains locked. A successful login is remembered for the current Streamlit session only. This is shared-password access control, not individual accounts or role-based authentication.

## Supabase configuration

Configure these values in Streamlit Secrets:

```toml
SUPABASE_URL = "https://your-project.supabase.co"
SUPABASE_SECRET_KEY = "your-server-side-service-role-key"
```

Keep the server-side key secret. Do not expose it in client-side code.

### Chat history

The existing table is preserved:

`chat_history(session_id, role, content, created_at)`

Chat sessions use a UUID in the `?chat=` URL parameter. On a first visit without that parameter, the app attempts to restore the most recently active conversation from the existing table.

### Lead persistence

The additive migration is at:

`supabase/migrations/20261222_create_fahim_leads.sql`

After reviewing it, run it in the Supabase SQL Editor to create `public.fahim_leads`. It does not alter or delete `chat_history` or any other existing table. Row-level security is enabled and no public policies are created. The app needs the server-side Supabase key to read/write leads.

Until the migration is applied and the server-side key is configured, lead storage falls back to the current Streamlit session and JSON backup/restore.

## Installation

Python 3.11 is recommended.

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Automated checks

The upgrade branch includes a GitHub Actions workflow that compiles the Python modules and runs regression tests:

```bash
python -m compileall -q app.py agent_team.py client_hunter.py pipeline.py safe_web.py
python -m unittest discover -v
```

## Project structure

```text
app.py
agent_team.py
client_hunter.py
pipeline.py
safe_web.py
requirements.txt
AGENT_TEAM_README.md
CLIENT_HUNTER_README.md
supabase/migrations/
tests/
.github/workflows/
```

## Known limitations

- The shared password gate is not a full identity or role-based access system.
- Chat persistence requires the existing Supabase `chat_history` table.
- Lead persistence requires applying the new SQL migration and configuring the server-side key.
- Agent-run history is downloadable but not yet persisted in a dedicated database table.
- Website scores are heuristics based on page HTML/text; they do not measure visual quality, purchase intent or likelihood to convert.
- AI output can be inaccurate and must be reviewed.
- Public website fetches may fail because of rate limits, site restrictions or safe-URL validation.

## Developer

**Mahfijur Rahman Fahim**  
Brand: **FAHIM GRAPHIC DESIGN**  
Location: Portugal

Portfolio: https://mahfijurrahmanfahim-ctrl.github.io/fahim-graphic-design-portfolio/

Fiverr services:
- Restaurant menu design: https://www.fiverr.com/s/X00EVme
- Social media design: https://www.fiverr.com/s/qbbQr6y

**Creative Design. Professional Results.**
