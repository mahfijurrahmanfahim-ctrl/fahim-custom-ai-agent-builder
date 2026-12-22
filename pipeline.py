"""Lead pipeline with optional Supabase persistence and JSON backup.

The rule-based website audit is a heuristic, not proof of commercial intent.
"""
import json
import re
from datetime import date, timedelta

import requests
import streamlit as st

from safe_web import safe_get

STATUSES = [
    "Unverified", "New", "Verified", "Drafted", "Contacted (by me)",
    "Replied", "Won", "Lost"
]


def check_html(html):
    """Return a heuristic HTML-signal score, findings, and transparent components."""
    h = html.lower()
    checks = [
        ("mobile_viewport_missing", 'name="viewport"' not in h, 30, "No mobile viewport tag found"),
        ("menu_services_text_missing", not re.search(r"menu|ementa|card[aá]pio|services|serviços", h), 20, "No menu/services wording found"),
        ("social_link_missing", not re.search(r"instagram\.com|facebook\.com", h), 20, "No social media link found"),
        ("meta_description_missing", 'name="description"' not in h, 15, "No page description found"),
        ("contact_route_missing", not re.search(r"mailto:|tel:|contact|contacto", h), 15, "No contact route found"),
    ]
    components = {
        key: {"gap_detected": bool(missing), "points": points if missing else 0, "observation": label}
        for key, missing, points, label in checks
    }
    score = sum(item["points"] for item in components.values())
    findings = [item["observation"] for item in components.values() if item["gap_detected"]]
    return score, findings, components


def audit(url):
    response = safe_get(
        url, timeout=12,
        headers={"User-Agent": "Mozilla/5.0 FahimResearch"},
        max_redirects=5
    )
    response.raise_for_status()
    return check_html(response.text[:1500000])


def follow_up(name):
    return (
        f"Hi {name} team, just following up on my earlier message. "
        "I'd be happy to show one small design idea, with no obligation. Fahim"
    )


def _from_db(row):
    details = row.get("details") or {}
    return {
        "id": row.get("id"),
        "name": row.get("business_name") or "Unnamed business",
        "url": row.get("website") or row.get("source_url") or "",
        "score": row.get("score"),
        "findings": details.get("findings", []),
        "score_components": details.get("score_components", {}),
        "status": row.get("status") or "New",
        "follow_up": details.get("follow_up", ""),
        "location": row.get("location") or "",
        "business_type": row.get("business_type") or "",
        "evidence": row.get("evidence") or "",
    }


def _to_db(lead):
    return {
        "business_name": lead.get("name") or "Unnamed business",
        "website": lead.get("url") or None,
        "source_url": lead.get("url") or None,
        "location": lead.get("location") or None,
        "business_type": lead.get("business_type") or None,
        "evidence": lead.get("evidence") or None,
        "status": lead.get("status") or "New",
        "score": lead.get("score"),
        "details": {
            "findings": lead.get("findings", []),
            "score_components": lead.get("score_components", {}),
            "follow_up": lead.get("follow_up", ""),
        },
    }


def _load_persisted_leads(supabase):
    response = (
        supabase.table("fahim_leads")
        .select(
            "id,business_name,website,location,business_type,"
            "source_url,evidence,status,score,details"
        )
        .order("updated_at", desc=True)
        .limit(500)
        .execute()
    )
    return [_from_db(row) for row in (response.data or [])]


def _save_lead(supabase, lead, upsert=False):
    payload = _to_db(lead)
    if lead.get("id"):
        payload["id"] = lead["id"]

    if upsert:
        response = (
            supabase.table("fahim_leads")
            .upsert(payload, on_conflict="id")
            .select("id")
            .execute()
        )
    elif lead.get("id"):
        response = (
            supabase.table("fahim_leads")
            .update(payload)
            .eq("id", lead["id"])
            .select("id")
            .execute()
        )
    else:
        response = (
            supabase.table("fahim_leads")
            .insert(payload)
            .select("id")
            .execute()
        )

    saved = response.data or []
    if saved and saved[0].get("id"):
        lead["id"] = saved[0]["id"]


def render(supabase=None):
    if "pipeline" not in st.session_state:
        st.session_state["pipeline"] = []
    leads = st.session_state["pipeline"]

    if supabase and not st.session_state.get("pipeline_loaded", False):
        try:
            st.session_state["pipeline"] = _load_persisted_leads(supabase)
            leads = st.session_state["pipeline"]
            st.session_state["pipeline_loaded"] = True
        except Exception as error:
            st.warning(
                "Persistent lead storage is not ready. Apply "
                "supabase/migrations/20261222_create_fahim_leads.sql "
                "and confirm the server-side Supabase key. "
                f"Details: {type(error).__name__}"
            )
            st.session_state["pipeline_loaded"] = True

    with st.expander("📋 Lead Pipeline"):
        if supabase:
            st.caption("Leads are loaded from Supabase when the table is configured. JSON backup remains available.")
        else:
            st.caption("Supabase is not configured; leads are stored only in this session. Download a backup.")
        up = st.file_uploader("Restore backup", type="json", key="pl_up")
        if up and st.button("Load backup"):
            try:
                data = json.load(up)
                assert isinstance(data, list)
                assert all(
                    isinstance(x, dict)
                    and x.get("status") in STATUSES
                    and x.get("name")
                    and "url" in x
                    for x in data
                )
                st.session_state["pipeline"] = data
                leads = st.session_state["pipeline"]
                if supabase:
                    for lead in leads:
                        _save_lead(supabase, lead, upsert=True)
                    st.success("Backup imported into the persistent lead table.")
            except Exception:
                st.error("That is not a valid pipeline backup or the database write failed.")

        name = st.text_input("Business name", key="pl_name")
        url = st.text_input("Website URL", key="pl_url")
        if st.button("Check website and add") and name and url:
            if any(x["url"] == url for x in leads):
                st.warning("Already in pipeline.")
            else:
                try:
                    score, found, components = audit(url)
                except Exception as error:
                    score, found, components = None, [
                        f"Check failed: {type(error).__name__}"
                    ], {}
                lead = {
                    "name": name,
                    "url": url,
                    "score": score,
                    "findings": found,
                    "score_components": components,
                    "status": "New",
                    "follow_up": "",
                }
                if supabase:
                    try:
                        _save_lead(supabase, lead)
                    except Exception as error:
                        st.error(
                            "Lead could not be saved to Supabase. "
                            "It remains in this session. "
                            f"Reason: {type(error).__name__}"
                        )
                leads.append(lead)

        for index, lead in enumerate(leads):
            st.markdown(
                f"**{lead['name']}** · HTML signal score (not purchase intent): "
                f"{lead.get('score', '?')}/100\n{lead['url']}"
            )
            st.caption(
                "; ".join(lead.get("findings", []))
                or "No basic HTML gaps detected"
            )
            st.caption(
                "Score is a rule-based indicator from fetched HTML only. "
                "It does not measure visual design quality, buying intent, or likelihood to purchase."
            )
            score_components = lead.get("score_components", {})
            if score_components:
                with st.expander("View score breakdown"):
                    for component in score_components.values():
                        st.write(
                            f"{component.get('observation', 'HTML check')}: "
                            f"{component.get('points', 0)} points"
                        )
            new_status = st.selectbox(
                "Status", STATUSES,
                STATUSES.index(lead["status"]),
                key=f"pl_s{index}_{lead['url']}"
            )
            if new_status != lead["status"]:
                lead["status"] = new_status
                if new_status == "Contacted (by me)":
                    lead["follow_up"] = str(date.today() + timedelta(days=4))
                if supabase:
                    try:
                        _save_lead(supabase, lead)
                    except Exception as error:
                        st.error(
                            "Status changed in this session but could not "
                            f"be saved: {type(error).__name__}"
                        )
            if lead["status"] == "Contacted (by me)":
                st.caption(f"Follow up on {lead['follow_up']}. Draft only:")
                st.code(follow_up(lead["name"]), language=None)

        if leads:
            count = lambda *statuses: sum(
                lead["status"] in statuses for lead in leads
            )
            st.write(
                f"Leads {len(leads)} · Replied {count('Replied', 'Won')} "
                f"· Won {count('Won')}"
            )
            st.download_button(
                "Download backup",
                json.dumps(leads, ensure_ascii=False, indent=2),
                "fahim-pipeline.json",
                mime="application/json"
            )
