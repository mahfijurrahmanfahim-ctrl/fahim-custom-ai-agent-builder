
# ================================================================
# FAHIM AI v6.0 - FULL REBUILT EDITION
# Hybrid Multi-Provider AI Assistant
#
# NaraRouter + Gemini + Groq + OpenRouter
# Supabase Persistent Chat History
# Web Search + Image Search
# Multiple Image / Audio / PDF / Text Uploads
# Automatic Model Discovery
# Free-model-first provider routing
# Quota and API error handling
#
# Existing Supabase table is preserved:
# chat_history(session_id, role, content, created_at)
# ================================================================

import streamlit as st
import requests
import json
import time
import uuid
import mimetypes
import traceback
import hmac

from datetime import datetime, timezone

from agent_team import AgentTeamError, AGENT_STAGES, run_agent_team
from pipeline import render as render_pipeline
from safe_web import safe_get
from bs4 import BeautifulSoup

# ================================================================
# OPTIONAL LIBRARIES
# ================================================================

try:
    from supabase import create_client
    SUPABASE_AVAILABLE = True
except Exception:
    SUPABASE_AVAILABLE = False

try:
    from ddgs import DDGS
    DDGS_AVAILABLE = True
except Exception:
    DDGS_AVAILABLE = False

try:
    from google import genai
    from google.genai import types
    GEMINI_AVAILABLE = True
except Exception:
    GEMINI_AVAILABLE = False

try:
    from pypdf import PdfReader
    from io import BytesIO
    PDF_AVAILABLE = True
except Exception:
    PDF_AVAILABLE = False


# ================================================================
# PAGE CONFIGURATION
# ================================================================

st.set_page_config(
    page_title="FAHIM AI",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ================================================================
# ACCESS CONTROL — PASSWORD GATE
# ================================================================

def require_app_password():
    """
    Protect the app before provider credentials or database clients
    are initialised. Configure APP_PASSWORD in Streamlit Secrets.
    Authentication is scoped to the current Streamlit session.
    """
    try:
        configured_password = st.secrets.get("APP_PASSWORD", "")
    except Exception:
        configured_password = ""

    if not isinstance(configured_password, str):
        configured_password = str(configured_password or "")

    if not configured_password:
        st.error(
            "FAHIM AI is locked because APP_PASSWORD is not configured. "
            "Add APP_PASSWORD to Streamlit Secrets, then reload the app."
        )
        st.stop()

    if st.session_state.get("authenticated", False):
        return

    st.title("FAHIM AI")
    st.subheader("Private workspace")
    st.caption("Enter the workspace password to continue.")

    with st.form("fahim_ai_login"):
        entered_password = st.text_input(
            "Password",
            type="password",
            autocomplete="current-password"
        )
        submitted = st.form_submit_button(
            "Unlock FAHIM AI",
            use_container_width=True
        )

    if submitted:
        if hmac.compare_digest(
            entered_password.encode("utf-8"),
            configured_password.encode("utf-8")
        ):
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password.")

    st.stop()


require_app_password()


# ================================================================
# APPLICATION CONSTANTS
# ================================================================

APP_NAME = "FAHIM AI"
APP_VERSION = "6.5-beta"

NARA_BASE_URL = "https://router.bynara.id/v1"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

SYSTEM_PROMPT = """
You are FAHIM AI, a helpful hybrid multimodal AI assistant.

Your responsibilities:
- Answer accurately and clearly.
- Support English and Bengali.
- Explain technical subjects step by step.
- Help with Python, Streamlit, AI, graphic design and business.
- Analyse supplied documents and supported media.
- Never invent facts, prices, links or search results.
- Clearly explain uncertainty.
- If live search results are supplied, use them and identify relevant dates.
- If live search fails or returns no results, say only that live search
  did not return usable results for this request. Do not claim that you
  cannot browse the web in general, and do not invent a training cutoff.
- Do not claim to have viewed an image or file unless it
  was actually supplied to a model that supports it.
"""


# ================================================================
# SECRET MANAGEMENT
# ================================================================

def get_secret(name, default=""):
    try:
        value = st.secrets.get(name, default)
        return str(value).strip() if value else default
    except Exception:
        return default


NARA_API_KEY = get_secret("NARA_API_KEY")
GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
GROQ_API_KEY = get_secret("GROQ_API_KEY")
OPENROUTER_API_KEY = get_secret("OPENROUTER_API_KEY")
CLAUDE_API_KEY = (
    get_secret("ANTHROPIC_API_KEY")
    or get_secret("CLAUDE_API_KEY")
)

SUPABASE_URL = get_secret("SUPABASE_URL")
SUPABASE_KEY = get_secret("SUPABASE_KEY")
# Preferred for server-side Streamlit database operations.
# Keep this key only in Streamlit Secrets; never expose it in client code.
SUPABASE_SECRET_KEY = get_secret("SUPABASE_SECRET_KEY")
SUPABASE_ACTIVE_KEY = SUPABASE_SECRET_KEY or SUPABASE_KEY

GEMINI_MODEL = get_secret(
    "GEMINI_MODEL",
    DEFAULT_GEMINI_MODEL
)

NARA_MODEL_SETTING = get_secret(
    "NARA_MODEL",
    ""
)

GROQ_MODEL_SETTING = get_secret(
    "GROQ_MODEL",
    ""
)

OPENROUTER_MODEL_SETTING = get_secret(
    "OPENROUTER_MODEL",
    ""
)

CLAUDE_MODEL_SETTING = get_secret(
    "CLAUDE_MODEL",
    ""
)

DEFAULT_CLAUDE_MODEL = "claude-sonnet-5-5"


# ================================================================
# SESSION STATE
# ================================================================

def initialize_state():

    query_session_id = st.query_params.get("chat")
    try:
        query_session_id = str(uuid.UUID(str(query_session_id))) if query_session_id else None
    except (ValueError, TypeError, AttributeError):
        query_session_id = None

    defaults = {
        "session_id": query_session_id or str(uuid.uuid4()),
        "session_id_from_url": bool(query_session_id),
        "messages": [],
        "provider": "Auto",
        "last_provider": None,
        "last_model": None,
        "nara_models": [],
        "groq_models": [],
        "openrouter_models": [],
        "claude_models": [],
        "provider_errors": [],
        "gemini_quota_blocked": False,
        "web_search_enabled": False,
        "image_search_enabled": False,
        "show_settings": False,
        "history_loaded": False,
        "input_counter": 0,
        "last_latency": None
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


initialize_state()


# ================================================================
# SUPABASE CONNECTION
# ================================================================

@st.cache_resource(show_spinner=False)
def get_supabase_client(url, key):

    if not SUPABASE_AVAILABLE:
        return None

    if not url or not key:
        return None

    try:
        return create_client(url, key)
    except Exception:
        return None


supabase = get_supabase_client(
    SUPABASE_URL,
    SUPABASE_ACTIVE_KEY
)


# ================================================================
# DATABASE FUNCTIONS
# ================================================================

def save_message(role, content):

    if not supabase:
        return False

    try:

        record = {
            "session_id": st.session_state.session_id,
            "role": role,
            "content": str(content)
        }

        supabase.table("chat_history").insert(
            record
        ).execute()

        return True

    except Exception as error:

        st.warning(
            "Chat could not be saved to Supabase: "
            + str(error)
        )

        return False


def load_chat_history():

    if not supabase:
        return []

    try:

        response = (
            supabase.table("chat_history")
            .select("role,content,created_at")
            .eq(
                "session_id",
                st.session_state.session_id
            )
            .order("created_at")
            .limit(100)
            .execute()
        )

        return response.data or []

    except Exception as error:

        st.warning(
            "Could not load chat history: "
            + str(error)
        )

        return []


def initialize_chat_history():

    if st.session_state.history_loaded:
        return

    # A chat ID in the URL survives a browser refresh and can be bookmarked.
    # On a first visit without a URL ID, restore the latest existing chat.
    if supabase and not st.session_state.get("session_id_from_url", False):
        try:
            latest = (
                supabase.table("chat_history")
                .select("session_id")
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            if latest.data:
                latest_id = latest.data[0].get("session_id")
                if latest_id:
                    st.session_state.session_id = str(latest_id)
        except Exception as error:
            st.warning("Could not locate the latest saved chat: " + str(error))

    st.query_params["chat"] = st.session_state.session_id
    rows = load_chat_history()

    if rows:
        st.session_state.messages = [
            {"role": row["role"], "content": row["content"]}
            for row in rows
            if row.get("role") in ("user", "assistant")
        ]

    st.session_state.history_loaded = True


initialize_chat_history()


# ================================================================
# API RESPONSE HELPERS
# ================================================================

def extract_error(response):

    try:
        data = response.json()

        if isinstance(data, dict):

            error = data.get("error", data)

            if isinstance(error, dict):
                return str(
                    error.get("message")
                    or error.get("detail")
                    or error
                )

            return str(error)

        return str(data)

    except Exception:
        return response.text[:1000]


def extract_chat_text(data):

    try:

        choices = data.get("choices", [])

        if not choices:
            raise ValueError("No choices returned by provider.")

        message = choices[0].get("message", {})

        content = message.get("content", "")

        if isinstance(content, str):
            return content.strip()

        if isinstance(content, list):

            parts = []

            for item in content:

                if isinstance(item, dict):
                    text = item.get("text")

                    if text:
                        parts.append(text)

            return "\n".join(parts).strip()

        return str(content).strip()

    except Exception as error:
        raise RuntimeError(
            "Invalid AI response: " + str(error)
        )


# ================================================================
# NARAROUTER MODEL DISCOVERY
# ================================================================

def discover_nara_models(force=False):

    # Reuse the authenticated model list between chat turns.
    # The sidebar refresh button can explicitly bypass this cache.
    if st.session_state.nara_models and not force:
        return st.session_state.nara_models

    if not NARA_API_KEY:
        return []

    try:

        response = requests.get(
            NARA_BASE_URL + "/models",
            headers={
                "Authorization": (
                    "Bearer " + NARA_API_KEY
                )
            },
            timeout=15
        )

        if response.status_code != 200:
            raise RuntimeError(
                "Nara model discovery failed: "
                + extract_error(response)
            )

        data = response.json()

        models = data.get("data", [])

        result = []

        for item in models:

            if isinstance(item, dict):

                model_id = item.get("id")

                if model_id:
                    result.append(model_id)

        st.session_state.nara_models = result

        return result

    except Exception as error:

        st.session_state.provider_errors.append(
            "Nara model discovery: " + str(error)
        )

        return []


def choose_nara_model(models):

    if NARA_MODEL_SETTING:
        if NARA_MODEL_SETTING in models:
            return NARA_MODEL_SETTING

    if not models:
        return None

    # Prefer the free model explicitly shown on the
    # user's NaraRouter Free plan.
    preferences = [
        "laguna-s-2.1",
        "Laguna S 2.1",
        "auto/bynara"
    ]

    for preferred in preferences:

        for model in models:

            if model.lower() == preferred.lower():
                return model

    # The authenticated model list is the authority
    # for models available to this API key.
    return models[0]


# ================================================================
# NARAROUTER TEXT REQUEST
# ================================================================

def generate_nara(messages):

    if not NARA_API_KEY:
        raise RuntimeError("NARA_API_KEY is missing.")

    models = discover_nara_models()

    model = choose_nara_model(models)

    if not model:

        raise RuntimeError(
            "NaraRouter returned no available models. "
            "Check your API key and /v1/models access."
        )

    # Minimal payload:
    # no unsupported temperature,
    # no response_format,
    # no tools,
    # no image or audio payload.
    payload = {
        "model": model,
        "messages": messages
    }

    response = requests.post(
        NARA_BASE_URL + "/chat/completions",
        headers={
            "Authorization": (
                "Bearer " + NARA_API_KEY
            ),
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=60
    )

    if response.status_code != 200:

        raise RuntimeError(
            "NaraRouter HTTP "
            + str(response.status_code)
            + ": "
            + extract_error(response)
        )

    answer = extract_chat_text(response.json())

    if not answer:
        raise RuntimeError(
            "NaraRouter returned an empty response."
        )

    return answer, model


# ================================================================
# GROQ MODEL DISCOVERY
# ================================================================

def discover_groq_models():

    if not GROQ_API_KEY:
        return []

    try:

        response = requests.get(
            GROQ_BASE_URL + "/models",
            headers={
                "Authorization": (
                    "Bearer " + GROQ_API_KEY
                )
            },
            timeout=15
        )

        if response.status_code != 200:
            raise RuntimeError(extract_error(response))

        data = response.json()

        result = []

        for item in data.get("data", []):

            model_id = item.get("id")

            if not model_id:
                continue

            lowered = model_id.lower()

            excluded = (
                "whisper",
                "embedding",
                "speech",
                "guard",
                "moderation"
            )

            if any(word in lowered for word in excluded):
                continue

            result.append(model_id)

        st.session_state.groq_models = result

        return result

    except Exception as error:

        st.session_state.provider_errors.append(
            "Groq model discovery: " + str(error)
        )

        return []


def choose_groq_model(models):

    if GROQ_MODEL_SETTING:
        if GROQ_MODEL_SETTING in models:
            return GROQ_MODEL_SETTING

    preferences = [
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant"
    ]

    for preferred in preferences:

        if preferred in models:
            return preferred

    return models[0] if models else None


# ================================================================
# GROQ TEXT REQUEST
# ================================================================

def generate_groq(messages):

    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is missing.")

    models = discover_groq_models()

    model = choose_groq_model(models)

    if not model:
        raise RuntimeError(
            "No accessible Groq chat model was found."
        )

    payload = {
        "model": model,
        "messages": messages
    }

    response = requests.post(
        GROQ_BASE_URL + "/chat/completions",
        headers={
            "Authorization": (
                "Bearer " + GROQ_API_KEY
            ),
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=45
    )

    if response.status_code != 200:

        raise RuntimeError(
            "Groq HTTP "
            + str(response.status_code)
            + ": "
            + extract_error(response)
        )

    answer = extract_chat_text(response.json())

    if not answer:
        raise RuntimeError("Groq returned an empty answer.")

    return answer, model


# ================================================================
# OPENROUTER FREE MODEL DISCOVERY
# ================================================================

def discover_openrouter_models():

    if not OPENROUTER_API_KEY:
        return []

    try:

        response = requests.get(
            OPENROUTER_BASE_URL + "/models",
            headers={
                "Authorization": (
                    "Bearer " + OPENROUTER_API_KEY
                )
            },
            timeout=20
        )

        if response.status_code != 200:
            raise RuntimeError(extract_error(response))

        data = response.json()

        free_models = []

        for item in data.get("data", []):

            model_id = item.get("id")

            pricing = item.get("pricing", {})

            if not model_id:
                continue

            prompt_price = str(
                pricing.get("prompt", "")
            )

            completion_price = str(
                pricing.get("completion", "")
            )

            try:

                if (
                    float(prompt_price) == 0
                    and float(completion_price) == 0
                ):
                    free_models.append(model_id)

            except Exception:
                continue

        st.session_state.openrouter_models = free_models

        return free_models

    except Exception as error:

        st.session_state.provider_errors.append(
            "OpenRouter model discovery: " + str(error)
        )

        return []


def choose_openrouter_model(models):

    if OPENROUTER_MODEL_SETTING:
        if OPENROUTER_MODEL_SETTING in models:
            return OPENROUTER_MODEL_SETTING

    if not models:
        return None

    # Prefer Laguna if the exact free endpoint is listed.
    for model in models:

        if "laguna-s-2.1" in model.lower():
            return model

    return models[0]


# ================================================================
# OPENROUTER TEXT REQUEST
# ================================================================

def generate_openrouter(messages):

    if not OPENROUTER_API_KEY:
        raise RuntimeError(
            "OPENROUTER_API_KEY is missing."
        )

    models = discover_openrouter_models()

    model = choose_openrouter_model(models)

    if not model:
        raise RuntimeError(
            "No zero-price OpenRouter model was found."
        )

    response = requests.post(
        OPENROUTER_BASE_URL + "/chat/completions",
        headers={
            "Authorization": (
                "Bearer " + OPENROUTER_API_KEY
            ),
            "Content-Type": "application/json"
        },
        json={
            "model": model,
            "messages": messages
        },
        timeout=60
    )

    if response.status_code != 200:

        raise RuntimeError(
            "OpenRouter HTTP "
            + str(response.status_code)
            + ": "
            + extract_error(response)
        )

    answer = extract_chat_text(response.json())

    if not answer:
        raise RuntimeError(
            "OpenRouter returned an empty response."
        )

    return answer, model


# ================================================================
# CLAUDE MODEL DISCOVERY AND TEXT REQUEST
# ================================================================

def discover_claude_models():

    if not CLAUDE_API_KEY:
        return []

    try:

        response = requests.get(
            "https://api.anthropic.com/v1/models",
            headers={
                "x-api-key": CLAUDE_API_KEY,
                "anthropic-version": "2023-06-01"
            },
            timeout=20
        )

        if response.status_code != 200:
            raise RuntimeError(
                "Claude model discovery HTTP "
                + str(response.status_code)
                + ": "
                + extract_error(response)
            )

        data = response.json()
        models = [
            item.get("id")
            for item in data.get("data", [])
            if isinstance(item, dict) and item.get("id")
        ]

        st.session_state.claude_models = models
        return models

    except Exception as error:

        st.session_state.provider_errors.append(
            "Claude model discovery: " + str(error)
        )
        return []


def choose_claude_model(models):

    if CLAUDE_MODEL_SETTING:
        if CLAUDE_MODEL_SETTING in models:
            return CLAUDE_MODEL_SETTING

    if DEFAULT_CLAUDE_MODEL in models:
        return DEFAULT_CLAUDE_MODEL

    return models[0] if models else None


def generate_claude(messages):

    if not CLAUDE_API_KEY:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is missing from Streamlit Secrets."
        )

    models = discover_claude_models()
    model = choose_claude_model(models)

    if not model:
        raise RuntimeError(
            "Claude returned no available models. "
            "Check the API key, account access, and API billing."
        )

    system_parts = []
    conversation = []

    for item in messages:

        role = item.get("role")
        content = item.get("content", "")

        if role == "system":
            if content:
                system_parts.append(str(content))
        elif role in ("user", "assistant"):
            conversation.append({
                "role": role,
                "content": str(content)
            })

    if not conversation:
        raise RuntimeError("Claude request has no user messages.")

    payload = {
        "model": model,
        "max_tokens": 2048,
        "messages": conversation
    }

    if system_parts:
        payload["system"] = "\n\n".join(system_parts)

    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": CLAUDE_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        },
        json=payload,
        timeout=90
    )

    if response.status_code != 200:
        raise RuntimeError(
            "Claude API HTTP "
            + str(response.status_code)
            + ": "
            + extract_error(response)
        )

    data = response.json()
    answer = "\n".join(
        block.get("text", "")
        for block in data.get("content", [])
        if isinstance(block, dict) and block.get("type") == "text"
    ).strip()

    if not answer:
        raise RuntimeError("Claude returned an empty response.")

    return answer, model


# ================================================================
# GEMINI MULTIMODAL REQUEST
# ================================================================

def generate_gemini(prompt, uploaded_files=None):

    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing.")

    if not GEMINI_AVAILABLE:
        raise RuntimeError(
            "Install google-genai to use Gemini."
        )

    if st.session_state.gemini_quota_blocked:
        raise RuntimeError(
            "Gemini is temporarily disabled because "
            "its free daily quota was exhausted."
        )

    client = genai.Client(
        api_key=GEMINI_API_KEY
    )

    contents = [prompt]

    for uploaded in uploaded_files or []:

        file_bytes = uploaded.getvalue()

        mime_type = (
            uploaded.type
            or mimetypes.guess_type(uploaded.name)[0]
            or "application/octet-stream"
        )

        supported = (
            mime_type.startswith("image/")
            or mime_type.startswith("audio/")
            or mime_type == "application/pdf"
        )

        if not supported:

            raise RuntimeError(
                "Gemini attachment type is not supported: "
                + uploaded.name
            )

        contents.append(
            types.Part.from_bytes(
                data=file_bytes,
                mime_type=mime_type
            )
        )

    try:

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents
        )

        answer = response.text or ""

        if not answer.strip():
            raise RuntimeError(
                "Gemini returned an empty response."
            )

        return answer.strip(), GEMINI_MODEL

    except Exception as error:

        message = str(error)

        if (
            "429" in message
            or "RESOURCE_EXHAUSTED" in message
            or "quota" in message.lower()
        ):

            st.session_state.gemini_quota_blocked = True

        raise RuntimeError(
            "Gemini: " + message
        )


# ================================================================
# FILE TEXT EXTRACTION
# ================================================================

def extract_text_from_files(uploaded_files):

    extracted = []

    for uploaded in uploaded_files or []:

        name = uploaded.name.lower()

        mime_type = uploaded.type or ""

        try:

            if (
                mime_type.startswith("text/")
                or name.endswith(".txt")
                or name.endswith(".md")
                or name.endswith(".csv")
                or name.endswith(".json")
                or name.endswith(".py")
            ):

                text = uploaded.getvalue().decode(
                    "utf-8",
                    errors="replace"
                )

                extracted.append(
                    "\n\nFILE: "
                    + uploaded.name
                    + "\n"
                    + text[:25000]
                )

            elif name.endswith(".pdf") and PDF_AVAILABLE:

                reader = PdfReader(
                    BytesIO(uploaded.getvalue())
                )

                pages = []

                for page in reader.pages[:30]:

                    pages.append(
                        page.extract_text() or ""
                    )

                extracted.append(
                    "\n\nPDF: "
                    + uploaded.name
                    + "\n"
                    + "\n".join(pages)[:30000]
                )

        except Exception as error:

            extracted.append(
                "\nCould not extract "
                + uploaded.name
                + ": "
                + str(error)
            )

    return "\n".join(extracted)


# ================================================================
# WEB SEARCH
# ================================================================

def search_news_rss(query):
    """Fetch real-time news from public RSS feeds without an API key."""
    from urllib.parse import quote_plus
    import xml.etree.ElementTree as ET

    feeds = [
        "https://news.google.com/rss/search?q=" + quote_plus(query) + "&hl=en-US&gl=US&ceid=US:en",
        "https://www.bing.com/news/search?q=" + quote_plus(query) + "&format=rss"
    ]

    for feed_url in feeds:
        try:
            response = requests.get(
                feed_url,
                headers={"User-Agent": "Mozilla/5.0 FAHIM-AI/1.0"},
                timeout=4
            )
            response.raise_for_status()
            root = ET.fromstring(response.content)
            items = []
            for item in root.findall(".//item")[:5]:
                title = item.findtext("title") or ""
                link = item.findtext("link") or ""
                description = item.findtext("description") or ""
                published = item.findtext("pubDate") or ""
                if title and link:
                    items.append({
                        "title": title,
                        "url": link,
                        "body": description,
                        "published": published
                    })
            if items:
                return items
        except Exception:
            continue
    return []


@st.cache_data(ttl=300, show_spinner=False)
def search_web(query):

    if not DDGS_AVAILABLE:
        raise RuntimeError("The ddgs package is unavailable in this deployment.")

    # For news/current-events requests, use live RSS feeds first. This
    # avoids DuckDuckGo's intermittent empty-result response and needs
    # no paid API key.
    q = query.lower()
    news_intent = any(term in q for term in (
        "news", "latest", "today", "breaking", "this week",
        "recent updates", "current events"
    ))
    if news_intent:
        rss_results = search_news_rss(query)
        if rss_results:
            return rss_results

    backend_errors = []
    for backend in ("auto", "bing", "brave"):
        try:
            with DDGS(timeout=3) as ddgs:
                results = list(ddgs.text(query, max_results=5, backend=backend))

            cleaned = []
            for item in results:
                if not isinstance(item, dict):
                    continue
                href = item.get("href") or item.get("url") or ""
                title = item.get("title") or ""
                body = item.get("body") or item.get("snippet") or ""
                if title or href or body:
                    cleaned.append({"title": title, "url": href, "body": body})
            if cleaned:
                return cleaned
        except Exception as error:
            message = str(error).lower()
            if "no results found" in message or "no results" == message.strip():
                continue
            backend_errors.append(f"{backend}: {error}")

    if news_intent:
        # RSS sources were also checked; do not misrepresent an empty
        # result set as a general inability to browse.
        return []

    if backend_errors:
        raise RuntimeError("All live-search providers failed: " + " | ".join(backend_errors))
    return []


def format_web_results(results):

    if not results:
        return "No web search results were returned."

    output = []

    for index, item in enumerate(results, 1):

        output.append(
            f"{index}. {item['title']}\n"
            f"URL: {item['url']}\n"
            f"Summary: {item['body']}"
        )

    return "\n\n".join(output)


# ================================================================
# BUSINESS PROSPECT SEARCH
# ================================================================

def search_business_prospects(country, city, business_type):
    """Return candidates only after fetching a public page and matching its category."""
    if not DDGS_AVAILABLE:
        raise RuntimeError("The ddgs package is unavailable in this deployment.")

    place = ", ".join(part for part in (city.strip(), country.strip()) if part)
    queries = [
        f"independent {business_type} {place} small business",
        f"{business_type} {place} menu website social media",
        f"local {business_type} {place} contact"
    ]
    skipped_domains = {
        "facebook.com", "instagram.com", "linkedin.com", "tripadvisor.com",
        "yelp.com", "thefork.com", "ubereats.com", "deliveroo.com",
        "just-eat.co.uk", "google.com", "bing.com", "wikipedia.org"
    }
    category_terms = (
        "restaurant", "cafe", "café", "coffee", "bakery", "salon",
        "gym", "fitness", "boutique", "bistro", "menu", "hair", "beauty"
    )
    collected = []
    seen = set()

    for query in queries:
        try:
            results = search_web(query)
        except Exception:
            continue

        for item in results:
            candidate_url = (item.get("url") or "").strip()
            if not candidate_url:
                continue

            try:
                from urllib.parse import urlparse
                host = (urlparse(candidate_url).hostname or "").lower().removeprefix("www.")
                if (
                    not host
                    or host in skipped_domains
                    or any(host.endswith("." + domain) for domain in skipped_domains)
                    or host in seen
                ):
                    continue
                response = safe_get(
                    candidate_url,
                    headers={"User-Agent": "Mozilla/5.0 FahimAIResearch/1.0"},
                    timeout=10,
                    max_redirects=5
                )
                if response.status_code >= 400:
                    continue
                if "text/html" not in response.headers.get("content-type", "").lower():
                    continue

                soup = BeautifulSoup(response.text[:1000000], "html.parser")
                for tag in soup(["script", "style", "noscript", "svg"]):
                    tag.decompose()
                page_title = soup.title.get_text(" ", strip=True)[:180] if soup.title else ""
                description_tag = soup.find("meta", attrs={"name": "description"})
                description = (
                    description_tag.get("content", "") if description_tag else ""
                )[:350]
                page_text = soup.get_text(" ", strip=True)[:5000]
                searchable = (page_title + " " + description + " " + page_text).lower()
                matches = sorted({term for term in category_terms if term in searchable})
                if not matches:
                    continue

                final_url = response.url
                final_host = (urlparse(final_url).hostname or "").lower().removeprefix("www.")
                if final_host in skipped_domains:
                    continue
                seen.add(final_host)
                evidence_parts = [
                    "Fetched website title: " + page_title if page_title else "",
                    "Fetched meta description: " + description if description else "",
                    "Fetched page text excerpt: " + page_text[:700] if page_text else "",
                    "Category terms found: " + ", ".join(matches)
                ]
                evidence = "\n".join(part for part in evidence_parts if part)
                collected.append({
                    "title": page_title or (item.get("title") or final_host),
                    "url": final_url,
                    "body": evidence,
                    "search_query": query,
                    "search_source_url": candidate_url,
                    "verification": "Public website fetched; category terms found in page content. Visual quality and buying intent are not verified."
                })
            except Exception:
                # A failed or unsafe URL is not promoted as a verified website lead.
                continue

            if len(collected) >= 12:
                return collected

    return collected


# ================================================================
# IMAGE SEARCH
# ================================================================

@st.cache_data(ttl=300, show_spinner=False)
def search_images(query):

    if not DDGS_AVAILABLE:
        return []

    try:

        with DDGS() as ddgs:

            results = list(
                ddgs.images(
                    query,
                    max_results=8
                )
            )

        cleaned = []

        for item in results:

            image_url = (
                item.get("image")
                or item.get("thumbnail")
                or item.get("url")
            )

            if image_url:

                cleaned.append({
                    "title": item.get("title", query),
                    "image": image_url,
                    "source": item.get("url", "")
                })

        return cleaned

    except Exception:
        return []


# ================================================================
# MESSAGE PREPARATION
# ================================================================

def prepare_messages(user_prompt, web_context=""):

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    previous = st.session_state.messages[-12:]

    for item in previous:

        if item["role"] in ("user", "assistant"):

            messages.append({
                "role": item["role"],
                "content": item["content"]
            })

    final_prompt = user_prompt

    if web_context:

        final_prompt += (
            "\n\nLIVE WEB SEARCH RESULTS:\n"
            + web_context
            + "\n\nUse these results as references. "
            "Do not invent additional sources."
        )

    messages.append({
        "role": "user",
        "content": final_prompt
    })

    return messages


# ================================================================
# PROVIDER ROUTING
# ================================================================

def call_provider_with_retries(provider_name, function, messages, max_attempts=2):
    """Retry transient provider/network failures with bounded backoff."""
    for attempt in range(1, max_attempts + 1):
        try:
            return function(messages)
        except Exception as error:
            message = str(error).lower()
            status_5xx = any(
                marker in message
                for marker in ("http 500", "http 502", "http 503", "http 504")
            )
            retryable = (
                isinstance(error, requests.exceptions.RequestException)
                or status_5xx
                or any(
                    marker in message
                    for marker in (
                        "http 429", "rate limit", "too many requests",
                        "resource exhausted", "resource_exhausted", "timed out", "timeout",
                        "temporarily unavailable", "connection reset"
                    )
                )
            )
            if not retryable or attempt >= max_attempts:
                raise
            delay = min(2 ** (attempt - 1), 3)
            st.session_state.provider_errors.append(
                f"{provider_name}: transient failure; retrying in {delay}s "
                f"(attempt {attempt}/{max_attempts})."
            )
            time.sleep(delay)


def run_text_providers(messages):

    # Auto mode deliberately excludes providers that may incur charges.
    # Claude is available only when the user explicitly selects it.
    provider_order = [
        ("NaraRouter", generate_nara),
        ("Groq", generate_groq),
        ("OpenRouter", generate_openrouter)
    ]

    selected = st.session_state.get("provider", "Auto")

    if selected == "Gemini":

        if not GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is missing.")

        prompt = "\n\n".join(
            item.get("role", "user").upper()
            + ": "
            + str(item.get("content", ""))
            for item in messages
            if item.get("role") in ("system", "user", "assistant")
        )
        answer, model = call_provider_with_retries("Gemini", generate_gemini, prompt, max_attempts=2)
        st.session_state.last_provider = "Gemini"
        st.session_state.last_model = model
        return answer

    if selected == "Claude":
        answer, model = call_provider_with_retries(
            "Claude", generate_claude, messages, max_attempts=2
        )
        st.session_state.last_provider = "Claude"
        st.session_state.last_model = model
        return answer

    if selected != "Auto":
        provider_order = [
            item for item in provider_order
            if item[0] == selected
        ]

    errors = []

    for provider_name, function in provider_order:

        try:

            if provider_name == "Claude" and not CLAUDE_API_KEY:
                if selected == "Claude":
                    raise RuntimeError(
                        "ANTHROPIC_API_KEY is missing from Streamlit Secrets."
                    )
                continue

            if provider_name == "NaraRouter" and not NARA_API_KEY:
                if selected == "NaraRouter":
                    raise RuntimeError("NARA_API_KEY is missing.")
                continue

            if provider_name == "Groq" and not GROQ_API_KEY:
                if selected == "Groq":
                    raise RuntimeError("GROQ_API_KEY is missing.")
                continue

            if provider_name == "OpenRouter" and not OPENROUTER_API_KEY:
                if selected == "OpenRouter":
                    raise RuntimeError("OPENROUTER_API_KEY is missing.")
                continue

            answer, model = call_provider_with_retries(provider_name, function, messages, max_attempts=2)

            st.session_state.last_provider = provider_name
            st.session_state.last_model = model

            return answer

        except Exception as error:

            error_text = provider_name + ": " + str(error)
            errors.append(error_text)
            st.session_state.provider_errors.append(error_text)

            if selected != "Auto":
                break

    raise RuntimeError(
        "Selected provider failed or no configured text provider was available:\n\n"
        + ("\n\n".join(errors) if errors else "Add the provider API key in Streamlit Secrets.")
    )


# ================================================================
# MAIN AI REQUEST
# ================================================================

def process_ai_request(
    prompt,
    uploaded_files=None,
    use_web=False
):

    uploaded_files = uploaded_files or []

    # Handle simple greetings locally. Do not spend an external
    # model request, provider discovery, or network round-trip on "hi".
    if not uploaded_files:
        greeting = prompt.strip().lower().strip("!.,? ")
        greetings = {
            "hi", "hello", "hey", "hiya", "howdy",
            "good morning", "good afternoon", "good evening",
            "salam", "assalamu alaikum", "আসসালামু আলাইকুম",
            "হাই", "হ্যালো"
        }
        if greeting in greetings:
            st.session_state.last_provider = "FAHIM AI"
            st.session_state.last_model = "Instant local greeting"
            return "Hello! What would you like to work on?"

    web_context = ""

    # Explicit search requests trigger live search even when
    # the sidebar toggle is off. The toggle still forces search.
    search_terms = (
        "search", "look up", "find online", "on the web",
        "latest", "today", "current", "recent", "news",
        "price today", "compare prices", "near me"
    )
    auto_search = any(term in prompt.lower() for term in search_terms)
    should_search = use_web or auto_search

    # Retrieve evidence before asking the model to answer.
    if should_search:
        try:
            with st.spinner("Searching the web..."):
                results = search_web(prompt)
            web_context = format_web_results(results)
            if not results:
                st.warning("Web search returned no results. The answer below is not based on live search.")
        except Exception as error:
            st.warning("Live web search failed: " + str(error) + ". The answer below is not based on live search.")

    extracted_text = extract_text_from_files(
        uploaded_files
    )

    complete_prompt = prompt

    if extracted_text:

        complete_prompt += (
            "\n\nEXTRACTED FILE CONTENT:\n"
            + extracted_text
        )

    # If images or audio are uploaded, use Gemini's
    # multimodal endpoint. Nara Laguna text requests
    # must not receive unsupported image payloads.
    multimodal_files = []

    for uploaded in uploaded_files:

        mime_type = uploaded.type or ""

        if (
            mime_type.startswith("image/")
            or mime_type.startswith("audio/")
            or mime_type == "application/pdf"
        ):

            multimodal_files.append(uploaded)

    if multimodal_files:

        if not GEMINI_API_KEY:

            raise RuntimeError(
                "Image/audio/PDF understanding requires "
                "a configured multimodal provider. "
                "Nara Laguna is not used for this upload."
            )

        if web_context:

            complete_prompt += (
                "\n\nWEB SEARCH RESULTS:\n"
                + web_context
            )

        answer, model = generate_gemini(
            complete_prompt,
            multimodal_files
        )

        st.session_state.last_provider = "Gemini"
        st.session_state.last_model = model

        return answer

    messages = prepare_messages(
        complete_prompt,
        web_context
    )

    return run_text_providers(messages)


# ================================================================
# CONNECTION TESTS
# ================================================================

def test_nara_connection():

    if not NARA_API_KEY:
        return False, "NARA_API_KEY is missing."

    try:

        answer, model = generate_nara([
            {
                "role": "user",
                "content": "Reply with exactly: NARA CONNECTION SUCCESSFUL"
            }
        ])

        return True, (
            "NARA CONNECTION SUCCESSFUL\n"
            "Model: " + model + "\n"
            + answer
        )

    except Exception as error:

        return False, str(error)


def test_groq_connection():

    if not GROQ_API_KEY:
        return False, "GROQ_API_KEY is missing."

    try:

        answer, model = generate_groq([
            {
                "role": "user",
                "content": "Reply with exactly: GROQ CONNECTION SUCCESSFUL"
            }
        ])

        return True, (
            "GROQ CONNECTION SUCCESSFUL\n"
            "Model: " + model + "\n"
            + answer
        )

    except Exception as error:

        return False, str(error)


def test_claude_connection():

    if not CLAUDE_API_KEY:
        return False, (
            "ANTHROPIC_API_KEY is missing from Streamlit Secrets."
        )

    try:

        answer, model = generate_claude([
            {
                "role": "user",
                "content": "Reply with exactly: CLAUDE CONNECTION SUCCESSFUL"
            }
        ])

        return True, (
            "CLAUDE CONNECTION SUCCESSFUL\n"
            "Model: " + model + "\n"
            + answer
        )

    except Exception as error:

        return False, str(error)


def test_gemini_connection():

    if not GEMINI_API_KEY:
        return False, "GEMINI_API_KEY is missing."

    if st.session_state.gemini_quota_blocked:
        return False, "Gemini quota was previously exhausted."

    try:

        answer, model = generate_gemini(
            "Reply with exactly: GEMINI CONNECTION SUCCESSFUL"
        )

        return True, (
            "GEMINI CONNECTION SUCCESSFUL\n"
            "Model: " + model + "\n"
            + answer
        )

    except Exception as error:

        return False, str(error)


# ================================================================
# PREMIUM INTERFACE STYLING
# ================================================================

st.markdown(
    """
    <style>
    :root {
        --fahim-accent: #a78bfa;
        --fahim-accent-2: #60a5fa;
        --fahim-surface: rgba(255,255,255,0.045);
        --fahim-border: rgba(148,163,184,0.18);
    }
    .stApp {
        background:
            radial-gradient(ellipse at 12% 0%, rgba(99,102,241,.13), transparent 34%),
            radial-gradient(ellipse at 88% 8%, rgba(14,165,233,.09), transparent 30%);
    }
    [data-testid="stHeader"] {
        background: rgba(8, 12, 25, .72);
        backdrop-filter: blur(14px);
    }
    [data-testid="stSidebar"] {
        border-right: 1px solid var(--fahim-border);
        background: rgba(9, 14, 29, .92);
    }
    [data-testid="stSidebar"] > div:first-child {
        padding-top: 1.25rem;
    }
    .block-container {
        max-width: 1120px;
        padding-top: 2.1rem;
        padding-bottom: 3rem;
    }
    .fahim-brand {
        display:flex; align-items:center; gap:12px;
        padding: 12px 4px 18px;
    }
    .fahim-brand-icon {
        width:44px; height:44px; border-radius:15px;
        display:grid; place-items:center; font-size:23px;
        color:white;
        background:linear-gradient(135deg,#7c3aed,#2563eb);
        box-shadow:0 8px 28px rgba(99,102,241,.28);
    }
    .fahim-brand-name {font-size:20px;font-weight:800;letter-spacing:.4px;}
    .fahim-brand-sub {font-size:11px;opacity:.62;margin-top:2px;}
    .fahim-hero {
        position:relative; overflow:hidden;
        padding:25px 28px; border-radius:22px;
        border:1px solid rgba(167,139,250,.25);
        background:linear-gradient(115deg,rgba(91,33,182,.24),rgba(30,64,175,.16) 55%,rgba(14,165,233,.10));
        box-shadow:0 16px 50px rgba(0,0,0,.12);
        margin-bottom:18px;
    }
    .fahim-hero:after {
        content:""; position:absolute; width:230px;height:230px;
        right:-85px;top:-135px;border-radius:50%;
        background:rgba(129,140,248,.16);filter:blur(8px);
    }
    .fahim-kicker {
        font-size:11px;letter-spacing:2px;text-transform:uppercase;
        color:#c4b5fd;font-weight:800;margin-bottom:8px;
    }
    .fahim-hero h1 {font-size:clamp(28px,4vw,40px);line-height:1.1;margin:0 0 9px;font-weight:850;}
    .fahim-hero p {font-size:14px;opacity:.76;margin:0;max-width:650px;}
    div[data-testid="stChatMessage"] {
        border:1px solid var(--fahim-border);
        border-radius:18px; padding:14px 16px;
        background:var(--fahim-surface); margin-bottom:12px;
    }
    [data-testid="stChatInput"] {
        border:1px solid rgba(167,139,250,.38);
        border-radius:18px;
        box-shadow:0 8px 28px rgba(0,0,0,.10);
    }
    [data-testid="stFileUploader"] section {
        border:1px dashed rgba(167,139,250,.4);
        border-radius:16px; background:rgba(139,92,246,.045);
    }
    .stButton > button {
        border-radius:12px; font-weight:650;
        transition:all .18s ease;
    }
    .stButton > button:hover {
        border-color:#a78bfa; transform:translateY(-1px);
        box-shadow:0 5px 18px rgba(124,58,237,.14);
    }
    [data-testid="stMetric"] {
        border:1px solid var(--fahim-border);
        padding:12px 14px; border-radius:14px;
        background:var(--fahim-surface);
    }
    @media (max-width: 700px) {
        .block-container {padding:1rem .8rem 2rem;}
        .fahim-hero {padding:20px 18px;border-radius:17px;}
        div[data-testid="stChatMessage"] {padding:11px;border-radius:15px;}
    }
    </style>
    """,
    unsafe_allow_html=True
)


# ================================================================
# SIDEBAR
# ================================================================

with st.sidebar:

    st.markdown(
        """
        <div class="fahim-brand">
          <div class="fahim-brand-icon">✦</div>
          <div>
            <div class="fahim-brand-name">FAHIM AI</div>
            <div class="fahim-brand-sub">PERSONAL BUSINESS WORKSPACE · v6.3</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.caption("Your personal business growth assistant")

    st.divider()

    st.subheader("⚙️ Provider Settings")

    provider_choice = st.selectbox(
        "AI provider",
        [
            "Auto",
            "NaraRouter",
            "Groq",
            "OpenRouter",
            "Gemini",
            "Claude"
        ],
        index=0
    )

    st.session_state.provider = provider_choice
    if provider_choice == "Claude":
        st.warning("Claude API usage may incur charges. Auto mode will not select Claude.")

    st.divider()

    st.subheader("🔌 Provider Status")

    st.write(
        "Claude:",
        "Key configured" if CLAUDE_API_KEY else "Not configured"
    )

    st.write(
        "NaraRouter:",
        "Connected key" if NARA_API_KEY else "Not configured"
    )

    st.write(
        "Gemini:",
        "Quota exhausted"
        if st.session_state.gemini_quota_blocked
        else (
            "Connected key"
            if GEMINI_API_KEY
            else "Not configured"
        )
    )

    st.write(
        "Groq:",
        "Connected key" if GROQ_API_KEY else "Not configured"
    )

    st.write(
        "OpenRouter:",
        "Connected key"
        if OPENROUTER_API_KEY
        else "Not configured"
    )

    st.divider()

    st.subheader("🔎 Search Settings")

    web_enabled = st.checkbox(
        "Enable web search",
        value=st.session_state.web_search_enabled
    )

    st.session_state.web_search_enabled = web_enabled

    image_enabled = st.checkbox(
        "Enable image search",
        value=st.session_state.image_search_enabled
    )

    st.session_state.image_search_enabled = image_enabled

    st.divider()

    st.subheader("🧪 Connection Tests")

    if st.button(
        "Test Claude",
        use_container_width=True
    ):

        with st.spinner("Testing Claude API..."):

            ok, message = test_claude_connection()

        if ok:
            st.success(message)
        else:
            st.error(message)

    if st.button(
        "Test NaraRouter",
        use_container_width=True
    ):

        with st.spinner("Testing NaraRouter..."):

            ok, message = test_nara_connection()

        if ok:
            st.success(message)
        else:
            st.error(message)

    if st.button(
        "Test Groq",
        use_container_width=True
    ):

        with st.spinner("Testing Groq..."):

            ok, message = test_groq_connection()

        if ok:
            st.success(message)
        else:
            st.error(message)

    if st.button(
        "Test Gemini",
        use_container_width=True
    ):

        with st.spinner("Testing Gemini..."):

            ok, message = test_gemini_connection()

        if ok:
            st.success(message)
        else:
            st.error(message)

    if st.button(
        "Refresh provider models",
        use_container_width=True
    ):

        with st.spinner("Checking available models..."):

            claude = discover_claude_models()
            nara = discover_nara_models(force=True)
            groq = discover_groq_models()
            openrouter = discover_openrouter_models()

        st.success("Model discovery completed.")

        st.write("Claude:", claude)
        st.write("NaraRouter:", nara)
        st.write("Groq:", groq)
        st.write("OpenRouter free:", openrouter)

    if st.session_state.gemini_quota_blocked:

        st.warning(
            "Gemini free quota was exhausted. "
            "The app will not repeatedly retry it."
        )

        if st.button(
            "Allow Gemini retry",
            use_container_width=True
        ):

            st.session_state.gemini_quota_blocked = False

            st.rerun()

    st.divider()

    st.subheader("💾 Chat History")

    st.caption(
        "Supabase: "
        + (
            "Connected"
            if supabase
            else "Not configured"
        )
    )

    if st.button(
        "Start New Chat",
        use_container_width=True
    ):

        st.session_state.session_id = str(uuid.uuid4())
        st.query_params["chat"] = st.session_state.session_id
        st.session_state.session_id_from_url = True
        st.session_state.messages = []
        st.session_state.history_loaded = True

        st.rerun()

    st.caption(
        "Starting a new chat does not delete previous "
        "Supabase records."
    )

    if st.button(
        "Clear current screen",
        use_container_width=True
    ):

        st.session_state.messages = []
        st.rerun()


# ================================================================
# MAIN HEADER
# ================================================================

st.markdown(
    """
    <section class="fahim-hero">
      <div class="fahim-kicker">Your personal business growth workspace</div>
      <h1>Find clients. Win work. Create better designs.</h1>
      <p>Discover potential clients, prepare tailored offers and build professional creative work for Fahim Graphic Design.</p>
    </section>
    """,
    unsafe_allow_html=True
)

status_cols = st.columns(4)
status_items = [
    ("AI providers", "Multi-model"),
    ("Capabilities", "Text + files"),
    ("Research", "Web search"),
    ("Workspace", "Chat session")
]
for column, item in zip(status_cols, status_items):
    with column:
        st.metric(item[0], item[1])

if st.session_state.last_provider:

    st.caption(
        "Last successful provider: "
        + str(st.session_state.last_provider)
        + " | Model: "
        + str(st.session_state.last_model)
    )

st.divider()

# ================================================================
# CLIENT FINDER — REVENUE-FIRST WORKFLOW
# ================================================================

with st.expander("🎯 Client Finder — find potential design clients", expanded=True):
    st.caption(
        "Search public web results for small businesses that may need better "
        "menus, promotional graphics or social media design. Search results "
        "are leads to verify, not confirmed buying intent."
    )
    finder_col1, finder_col2 = st.columns(2)
    with finder_col1:
        finder_country = st.selectbox(
            "Market",
            ["Portugal", "United Kingdom"],
            key="finder_country"
        )
        finder_city = st.text_input(
            "City / area (optional)",
            placeholder="e.g. Vila Nova de Milfontes or Sheffield",
            key="finder_city"
        )
    with finder_col2:
        finder_type = st.selectbox(
            "Business type",
            [
                "cafes and independent restaurants",
                "hair salons and barbers",
                "gyms and fitness studios",
                "clothing boutiques",
                "small local businesses"
            ],
            key="finder_type"
        )
        st.caption("Prioritise independent businesses, not established chains.")

    if st.button("Find potential clients", type="primary", use_container_width=True):
        with st.spinner("Searching public business results..."):
            try:
                st.session_state["fahim_prospect_results"] = search_business_prospects(
                    finder_country, finder_city, finder_type
                )
                st.session_state["fahim_prospect_search_label"] = (
                    finder_type + " · " + finder_country
                    + ((" · " + finder_city) if finder_city.strip() else "")
                )
            except Exception as error:
                st.session_state["fahim_prospect_results"] = []
                st.error("Prospect search failed: " + str(error))

    prospects = st.session_state.get("fahim_prospect_results", [])
    if prospects:
        st.success(
            f"Found {len(prospects)} public search results for "
            + st.session_state.get("fahim_prospect_search_label", "your search")
        )
        for index, prospect in enumerate(prospects, 1):
            st.markdown(f"**{index}. [{prospect['title']}]({prospect['url']})**")
            if prospect["body"]:
                st.write(prospect["body"])
            st.caption(
                prospect.get("verification")
                or "Website and business category require manual verification. Buying intent is not established."
            )
            with st.expander("Prepare a tailored pitch"):
                st.write(
                    "Use this public business page as the source. Identify one "
                    "specific, visible design improvement before proposing a service. "
                    "Do not assume they need a redesign or invent contact details."
                )
                st.code(
                    "Review this prospect and prepare a concise, personalised "
                    "outreach message for Fahim Graphic Design.\n\n"
                    f"Business: {prospect['title']}\n"
                    f"Public source: {prospect['url']}\n"
                    f"Search evidence: {prospect['body']}\n\n"
                    "Identify a specific design opportunity only if supported "
                    "by the source. Offer one relevant service. Do not invent "
                    "their email, phone number, problems, prices or facts."
                )
    else:
        st.info("Run a search to see public business leads here. No prospect list is generated until you search.")


# ================================================================
# FAHIM AI AGENT TEAM — APPROVAL-FIRST BUSINESS WORKFLOW
# ================================================================

def _load_selected_agent_prospect():
    options = st.session_state.get("fahim_prospect_results", [])
    selected = st.session_state.get("agent_team_selected_prospect", "Manual entry")
    labels = [
        f"{i + 1}. {item.get('title', 'Business')} — {item.get('url', '')}"
        for i, item in enumerate(options)
    ]
    if selected in labels:
        item = options[labels.index(selected)]
        st.session_state["agent_team_business_name"] = item.get("title", "")
        st.session_state["agent_team_website"] = item.get("url", "")
        st.session_state["agent_team_evidence"] = item.get("body", "")


with st.expander("🤖 FAHIM AI Agent Team — business growth workspace", expanded=False):
    st.caption(
        "Seven specialist agents research supplied evidence, assess service fit, qualify the lead, "
        "draft outreach and follow-up, and analyse performance. Nothing is sent."
    )

    saved_prospects = st.session_state.get("fahim_prospect_results", [])
    prospect_labels = ["Manual entry"]
    for i, item in enumerate(saved_prospects):
        prospect_labels.append(
            f"{i + 1}. {item.get('title', 'Business')} — {item.get('url', '')}"
        )

    selected_label = st.selectbox(
        "Start with a Client Finder result or enter a business manually",
        prospect_labels,
        key="agent_team_selected_prospect",
        on_change=_load_selected_agent_prospect
    )
    selected_index = prospect_labels.index(selected_label)
    selected_prospect = (
        saved_prospects[selected_index - 1] if selected_index > 0 else {}
    )

    default_name = selected_prospect.get("title", "")
    default_website = selected_prospect.get("url", "")
    default_evidence = selected_prospect.get("body", "")

    agent_col1, agent_col2 = st.columns(2)
    with agent_col1:
        agent_business_name = st.text_input(
            "Business name", value=default_name, key="agent_team_business_name"
        )
        agent_website = st.text_input(
            "Website / public source URL",
            value=default_website,
            key="agent_team_website"
        )
        agent_location = st.text_input(
            "Country / city", placeholder="Portugal · Vila Nova de Milfontes",
            key="agent_team_location"
        )
    with agent_col2:
        agent_business_type = st.text_input(
            "Business type", placeholder="Independent café / restaurant",
            key="agent_team_business_type"
        )
        agent_goal = st.text_input(
            "Business goal", value="Find a relevant design opportunity and prepare a first-contact pitch",
            key="agent_team_goal"
        )

    agent_evidence = st.text_area(
        "Public evidence / notes (paste what you can verify)",
        value=default_evidence,
        height=120,
        key="agent_team_evidence"
    )
    agent_services = st.text_input(
        "Services to offer",
        value="Restaurant menu design, social media graphics, posters, photo editing, branding, logos and short-form video editing",
        key="agent_team_services"
    )

    st.warning(
        "A run makes seven separate AI model requests. Provider pricing and limits depend "
        "on the model and API account configured in Streamlit Secrets. Check your provider "
        "balance/pricing first. This workflow does not send messages or publish designs."
    )
    agent_cost_ack = st.checkbox(
        "I understand this run makes seven model requests and may use paid API credits.",
        key="agent_team_cost_ack"
    )

    if st.button(
        "Run the 7-Agent Team",
        type="primary",
        use_container_width=True,
        disabled=not agent_cost_ack
    ):
        if not agent_business_name.strip() or not agent_website.strip() or not agent_evidence.strip():
            st.error("Enter a business name, a source URL, and evidence before running the team.")
        else:
            prospect_payload = {
                "business_name": agent_business_name.strip(),
                "website": agent_website.strip(),
                "location": agent_location.strip() or "Not supplied",
                "business_type": agent_business_type.strip() or "Not verified",
                "evidence": agent_evidence.strip(),
                "services": agent_services.strip(),
                "goal": agent_goal.strip(),
            }
            st.session_state["fahim_agent_team_results"] = []
            st.session_state["fahim_agent_team_prospect"] = prospect_payload
            st.session_state["fahim_agent_team_status"] = {
                "state": "running", "completed": 0, "total": len(AGENT_STAGES),
                "failed_agent": None, "error": None
            }

            def save_completed_agent_step(step):
                current = st.session_state.get("fahim_agent_team_results", [])
                current.append(step)
                st.session_state["fahim_agent_team_results"] = current
                st.session_state["fahim_agent_team_status"] = {
                    "state": "running", "completed": len(current),
                    "total": len(AGENT_STAGES),
                    "failed_agent": None, "error": None
                }

            try:
                with st.spinner("Agents are working in sequence. Completed steps are retained as they finish..."):
                    run_agent_team(
                        prospect_payload,
                        run_text_providers,
                        on_step=save_completed_agent_step
                    )
                st.session_state["fahim_agent_team_status"] = {
                    "state": "completed", "completed": len(AGENT_STAGES),
                    "total": len(AGENT_STAGES),
                    "failed_agent": None, "error": None
                }
                st.success("Agent Team completed. Review the final quality audit before taking action.")
            except AgentTeamError as error:
                st.session_state["fahim_agent_team_status"] = {
                    "state": "failed",
                    "completed": len(error.completed),
                    "total": len(AGENT_STAGES),
                    "failed_agent": error.failed_agent,
                    "error": str(error)
                }
                st.error(
                    f"Agent Team stopped at {error.failed_agent}. "
                    f"{len(error.completed)} completed step(s) are retained below."
                )
            except Exception as error:
                st.session_state["fahim_agent_team_status"] = {
                    "state": "failed",
                    "completed": len(st.session_state.get("fahim_agent_team_results", [])),
                    "total": len(AGENT_STAGES),
                    "failed_agent": "Input / orchestration",
                    "error": str(error)
                }
                st.error("Agent Team could not complete: " + str(error))

    team_results = st.session_state.get("fahim_agent_team_results", [])
    team_status = st.session_state.get("fahim_agent_team_status", {})
    if team_status:
        completed = team_status.get("completed", 0)
        total = team_status.get("total", len(AGENT_STAGES))
        state = team_status.get("state", "unknown")
        st.caption(
            f"Agent progress: {completed}/{total} completed · Status: {state}"
            + (
                f" · Failed at: {team_status.get('failed_agent')}"
                if team_status.get("failed_agent") else ""
            )
        )

    if team_results:
        st.divider()
        st.markdown("### Agent activity report")
        for stage in team_results:
            with st.expander(
                f"{stage['step']}. {stage['agent']} — {stage['purpose']}",
                expanded=(stage["agent"] == "Chief Agent")
            ):
                st.markdown(stage["output"])

        report_payload = {
            "business": st.session_state.get("fahim_agent_team_prospect", {}),
            "agents": team_results,
            "run_status": team_status,
            "notice": "Draft analysis only. Verify facts and manually approve any outreach. No message was sent."
        }
        st.download_button(
            "Download Agent Team report (JSON)",
            data=json.dumps(report_payload, ensure_ascii=False, indent=2),
            file_name="fahim-agent-team-report.json",
            mime="application/json",
            use_container_width=True
        )
        st.caption(
            "Completed outputs remain available in this Streamlit session, even if a later agent fails. "
            "Download the JSON report to keep a copy beyond this session. Nothing is sent."
        )


render_pipeline(supabase=supabase)


# ================================================================
# IMAGE SEARCH INTERFACE
# ================================================================

if st.session_state.image_search_enabled:

    with st.expander(
        "🖼️ Image Search",
        expanded=False
    ):

        image_query = st.text_input(
            "Search for images",
            key="image_search_query"
        )

        if st.button("Search Images"):

            if image_query.strip():

                with st.spinner("Finding images..."):

                    image_results = search_images(
                        image_query
                    )

                if image_results:

                    columns = st.columns(2)

                    for index, item in enumerate(image_results):

                        with columns[index % 2]:

                            try:

                                st.image(
                                    item["image"],
                                    caption=item["title"],
                                    use_container_width=True
                                )

                                if item["source"]:
                                    st.markdown(
                                        "[Open source]("
                                        + item["source"]
                                        + ")"
                                    )

                            except Exception:
                                st.caption(
                                    "Image could not be displayed."
                                )

                else:

                    st.info(
                        "No image results found. "
                        "The image search provider may be rate-limited."
                    )


# ================================================================
# DISPLAY CHAT HISTORY
# ================================================================

for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])


# ================================================================
# FILE UPLOADS
# ================================================================

uploaded_files = st.file_uploader(
    "📎 Attach images, audio, PDFs or text files",
    type=[
        "png",
        "jpg",
        "jpeg",
        "webp",
        "gif",
        "mp3",
        "wav",
        "m4a",
        "ogg",
        "pdf",
        "txt",
        "md",
        "csv",
        "json",
        "py"
    ],
    accept_multiple_files=True,
    key="fahim_file_uploader"
)

if uploaded_files:

    st.caption(
        str(len(uploaded_files))
        + " file(s) attached"
    )

    for uploaded in uploaded_files:

        st.write(
            "📄 "
            + uploaded.name
            + " — "
            + str(round(uploaded.size / 1024, 1))
            + " KB"
        )


# ================================================================
# CHAT INPUT
# ================================================================

user_prompt = st.chat_input(
    "Message FAHIM AI..."
)


# ================================================================
# CHAT PROCESSING
# ================================================================

if user_prompt:

    prompt = user_prompt.strip()

    if prompt:

        user_display = prompt

        if uploaded_files:

            user_display += (
                "\n\nAttached files: "
                + ", ".join(
                    item.name for item in uploaded_files
                )
            )

        # Save user message to session and database.
        user_message = {
            "role": "user",
            "content": user_display
        }

        st.session_state.messages.append(
            user_message
        )

        save_message(
            "user",
            user_display
        )

        with st.chat_message("user"):

            st.markdown(user_display)

        with st.chat_message("assistant"):

            answer_placeholder = st.empty()

            status_placeholder = st.empty()

            try:

                with st.spinner("FAHIM AI is thinking..."):
                    request_started = time.perf_counter()
                    answer = process_ai_request(
                        prompt,
                        uploaded_files,
                        use_web=(
                            st.session_state.web_search_enabled
                        )
                    )
                    st.session_state.last_latency = round(
                        time.perf_counter() - request_started, 2
                    )

                answer_placeholder.markdown(answer)

                status_placeholder.caption(
                    "⚡ Provider: "
                    + str(st.session_state.last_provider)
                    + " | Model: "
                    + str(st.session_state.last_model)
                    + " | "
                    + str(st.session_state.last_latency)
                    + "s"
                )

                assistant_message = {
                    "role": "assistant",
                    "content": answer
                }

                st.session_state.messages.append(
                    assistant_message
                )

                save_message(
                    "assistant",
                    answer
                )

            except Exception as error:

                error_message = str(error)

                answer_placeholder.error(
                    "AI request failed.\n\n"
                    + error_message
                )

                status_placeholder.caption(
                    "Check provider status in Settings."
                )

        # Reset uploader only after processing.
        st.rerun()


# ================================================================
# FOOTER
# ================================================================

st.divider()

footer_left, footer_right = st.columns(2)

with footer_left:

    st.caption(
        "FAHIM AI v"
        + APP_VERSION
        + " | Powered by Fahim"
    )

with footer_right:

    st.caption(
        "Hybrid AI • Free-model-first routing"
    )


# ================================================================
# END OF FAHIM AI v6.0
# ================================================================
