"""Lead pipeline: rule-based website checks and tracking. No AI calls, sends nothing."""
import json, re
from datetime import date, timedelta
import requests
import streamlit as st

STATUSES = ["New", "Verified", "Drafted", "Contacted (by me)", "Replied", "Won", "Lost"]

def check_html(html):
    """Return (score, findings). Each finding is a hint to verify by eye."""
    h = html.lower()
    checks = [
        ('name="viewport"' not in h, 30, "No mobile viewport tag found"),
        (not re.search(r"menu|ementa|card[aá]pio|services|serviços", h), 20, "No menu/services wording found"),
        (not re.search(r"instagram\.com|facebook\.com", h), 20, "No social media link found"),
        ('name="description"' not in h, 15, "No page description found"),
        (not re.search(r"mailto:|tel:|contact|contacto", h), 15, "No contact route found"),
    ]
    return sum(p for bad, p, _ in checks if bad), [t for bad, _, t in checks if bad]

def audit(url):
    if not url.startswith(("http://", "https://")):
        raise ValueError("Enter a full http(s) URL")
    r = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0 FahimResearch"})
    r.raise_for_status()
    return check_html(r.text[:1500000])

def follow_up(name):
    return (f"Hi {name} team, just following up on my earlier message. "
            "I'd be happy to show one small design idea, with no obligation. Fahim")

def render():
    leads = st.session_state.setdefault("pipeline", [])
    with st.expander("📋 Lead Pipeline"):
        st.caption("Stored for this session only. Download a backup before closing.")
        up = st.file_uploader("Restore backup", type="json", key="pl_up")
        if up and st.button("Load backup"):
            try:
                data = json.load(up)
                assert all(x["status"] in STATUSES and x["name"] and "url" in x for x in data)
                leads[:] = data
            except Exception:
                st.error("That is not a valid pipeline backup.")
        name = st.text_input("Business name", key="pl_name")
        url = st.text_input("Website URL", key="pl_url")
        if st.button("Check website and add") and name and url:
            if any(x["url"] == url for x in leads):
                st.warning("Already in pipeline.")
            else:
                try:
                    score, found = audit(url)
                except Exception as e:
                    score, found = None, [f"Check failed: {type(e).__name__}"]
                leads.append({"name": name, "url": url, "score": score, "findings": found,
                              "status": "New", "follow_up": ""})
        for i, x in enumerate(leads):
            st.markdown(f"**{x['name']}** · opportunity score: {x.get('score', '?')}/100  \n{x['url']}")
            st.caption("; ".join(x.get("findings", [])) or "No basic gaps detected")
            new = st.selectbox("Status", STATUSES, STATUSES.index(x["status"]), key=f"pl_s{i}_{x['url']}")
            if new != x["status"]:
                x["status"] = new
                if new == "Contacted (by me)":
                    x["follow_up"] = str(date.today() + timedelta(days=4))
            if x["status"] == "Contacted (by me)":
                st.caption(f"Follow up on {x['follow_up']}. Draft only:")
                st.code(follow_up(x["name"]), language=None)
        if leads:
            count = lambda *s: sum(x["status"] in s for x in leads)
            st.write(f"Leads {len(leads)} · Replied {count('Replied','Won')} · Won {count('Won')}")
            st.download_button("Download backup", json.dumps(leads, ensure_ascii=False), "fahim-pipeline.json")
