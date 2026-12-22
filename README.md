# 🤖 FAHIM CUSTOM AI AGENT BUILDER PRO

### Build Your Own Personal AI Assistant

Create your own AI assistant using your personal profile, business information, skills, and custom instructions.

## 💼 Business Growth Workspace

FAHIM AI includes a revenue-focused Client Finder for Fahim Graphic Design.

- Search public web results for independent businesses in Portugal or the UK.
- Target cafes/restaurants, salons/barbers, gyms, boutiques and other small businesses.
- Review source links and search snippets before treating a result as a lead.
- Prepare a tailored outreach prompt for each prospect.
- No automatic messages are sent.
- Search results are leads to verify, not confirmed buying intent.

The app's Auto provider routing excludes Claude because Claude API use may incur charges. OpenRouter discovery only selects models whose published prompt and completion prices are both zero. This is a pricing filter, not a guarantee against every possible provider-side charge; keep provider spending limits enabled.

## 🤖 FAHIM AI Agent Team

The existing Streamlit app includes a seven-agent, approval-first workflow:

1. Research Agent — supplied facts, sources and evidence gaps.
2. Business Strategy Agent — service fit and value proposition.
3. Lead Discovery Agent — further public evidence to seek; no fabricated leads.
4. Lead Qualification Agent — transparent evidence/readiness scoring.
5. Outreach Agent — first-contact draft.
6. Follow-up Agent — conditional follow-up plan and draft.
7. Performance Analysis Agent — supplied outcome analysis or a tracking framework.

Each stage is retained in the current Streamlit session as soon as it completes. If a later stage fails, completed work remains visible and can be downloaded as a partial JSON report. Transient provider failures receive one bounded retry. Auto routing uses the configured free-first providers; paid providers are not added to Auto routing.

The agents do not independently browse, send messages, publish designs, or prove purchase intent. See [AGENT_TEAM_README.md](AGENT_TEAM_README.md).

## 🚀 Features

- Create personalized AI assistants.
- Paste your own personal or business profile.
- Customize assistant name and role.
- Choose response language.
- Select communication style.
- Add custom AI instructions.
- Chat with your AI assistant.
- View conversation history.
- Download conversations as text files.
- Free open-source AI model.
- No paid AI API key required.

## 🧠 AI Model

Powered by:

`google/flan-t5-small`

Model provided by Hugging Face Transformers.

## 🛠️ Technologies

- Python 3.11
- Streamlit
- Hugging Face Transformers
- PyTorch
- SentencePiece

## 📂 Project Structure

```text
fahim-custom-ai-agent-builder/
│
├── app.py
├── requirements.txt
├── runtime.txt
└── README.md
```

## 🔐 Private Workspace Access

The app requires a workspace password configured in Streamlit Secrets.

For Streamlit Community Cloud:
1. Open the app's **Settings → Secrets**.
2. Add the following TOML entry, replacing the placeholder with a strong, unique password:

```toml
APP_PASSWORD = "replace-with-a-long-random-password"
```

3. Save the Secrets configuration and reload the app.

Do not commit the password to GitHub, place it in source code, or share it in screenshots or logs. If `APP_PASSWORD` is missing, the app remains locked. A successful login is remembered only for the current Streamlit session; a new session requires login again.

## 💾 Persistent Chat and Lead Storage

- Chat sessions are identified by a UUID in the `?chat=` URL parameter, so refreshing or bookmarking a chat restores the same conversation.
- On a first visit without a chat URL parameter, the app attempts to restore the most recently active conversation from the existing `chat_history` table.
- The existing `chat_history(session_id, role, content, created_at)` table is not modified.
- Lead records are stored in the new `public.fahim_leads` table. JSON export/import remains available as a backup.
- To enable persistent leads, review and run `supabase/migrations/20261222_create_fahim_leads.sql` in the Supabase SQL Editor.
- Configure `SUPABASE_URL` and a server-side `SUPABASE_SECRET_KEY` in Streamlit Secrets. The lead table has RLS enabled and no public policies; do not expose a service-role key in client-side code.
- If the migration has not been applied or the server-side key is unavailable, the app reports that persistent lead storage is unavailable and retains session-level functionality.

## ⚙️ Installation

Install the dependencies:

```bash
pip install -r requirements.txt
```

Run the application:

```bash
streamlit run app.py
```

## ☁️ Deployment

Deploy using Streamlit Community Cloud:

https://share.streamlit.io/

Select your GitHub repository and set:

Main file path: `app.py`

## 👨‍💻 Developer

**Mahfijur Rahman Fahim**

Brand: FAHIM GRAPHIC DESIGN

Location: Portugal

## 🌐 Portfolio

https://mahfijurrahmanfahim-ctrl.github.io/fahim-graphic-design-portfolio/

## 🎨 Fiverr Services

Restaurant Menu Design:

https://www.fiverr.com/s/X00EVme

Social Media Design:

https://www.fiverr.com/s/qbbQr6y

## 📌 Project Vision

To make personalized AI assistant creation accessible to everyone.

Users can provide their own information and configure an assistant for personal, professional, and business tasks.

## ⚠️ Limitations

- Profiles are not permanently stored.
- Conversation history is session-based.
- Free hosting has resource limitations.
- The AI model may produce inaccurate answers.
- Workspace password gate is provided through Streamlit Secrets; this is shared-password access control, not individual user accounts or role-based authentication.

---

**FAHIM CUSTOM AI AGENT BUILDER PRO**

Creative Design. Professional Results.

## v6.5-beta
Lead Pipeline: rule-based website checks, lead statuses, follow-up drafts, JSON backup. No database changes. Nothing is sent.
