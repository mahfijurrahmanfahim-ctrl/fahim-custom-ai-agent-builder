#!/usr/bin/env python3
"""Daily public-web prospect discovery for Fahim Graphic Design.

Search results are candidates. A lead is retained only after a public website
fetch and business-category match; text-only checks do not prove design defects
or purchase intent.
"""
import csv
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import requests
from bs4 import BeautifulSoup
from ddgs import DDGS

from safe_web import safe_get

MAX_LEADS = int(os.getenv("MAX_LEADS", "8"))
OUT = Path("out")
OUT.mkdir(exist_ok=True)
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; FahimClientResearch/1.0)"}
EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+351|00351|\+44|0044)?[\s().-]*(?:\d[\s().-]*){8,13}\d")
SKIP = {
    "facebook.com", "linkedin.com", "tripadvisor.com", "yelp.com",
    "thefork.com", "ubereats.com", "just-eat.co.uk", "deliveroo.com",
    "wikipedia.org", "yellowpages.com", "google.com", "bing.com",
}
SEARCHES = [
    ("Portugal", "Porto", "independent cafe restaurant official website menu Porto Portugal"),
    ("Portugal", "Lisbon", "independent cafe restaurant official website menu Lisbon Portugal"),
    ("Portugal", "Beja / Alentejo", "restaurant cafe bakery official website Alentejo Portugal"),
    ("Portugal", "Faro / Algarve", "independent restaurant cafe official website Algarve Portugal"),
    ("Portugal", "Setúbal / Évora", "restaurant cafe bakery official website Setubal Evora Portugal"),
    ("Portugal", "Portugal", "independent salon gym boutique official website Portugal"),
    ("UK", "Sheffield", "independent cafe restaurant official website menu Sheffield UK"),
    ("UK", "London", "independent cafe restaurant official website menu London UK"),
    ("UK", "Manchester", "independent cafe restaurant official website menu Manchester UK"),
    ("UK", "UK", "independent salon gym boutique official website UK"),
]


def canonical(url):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return urlunparse((
        parsed.scheme,
        parsed.netloc.lower().removeprefix("www."),
        parsed.path.rstrip("/"), "", "", ""
    ))


def domain_of(url):
    return urlparse(url).hostname.lower().removeprefix("www.") if urlparse(url).hostname else ""


def fetch_page(url):
    try:
        response = safe_get(url, headers=HEADERS, timeout=12, max_redirects=5)
        if response.status_code >= 400 or "text/html" not in response.headers.get("content-type", ""):
            return None

        html = response.text[:1500000]
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()

        title = soup.title.get_text(" ", strip=True)[:180] if soup.title else ""
        meta = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
        description = (meta.get("content", "") if meta else "")[:400]
        text = soup.get_text(" ", strip=True)[:12000]
        emails = sorted(set(EMAIL_RE.findall(html)))[:3]
        phones = sorted(set(PHONE_RE.findall(text)))[:2]

        socials = []
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"].strip()
            if "instagram.com/" in href or "facebook.com/" in href:
                socials.append(href)

        lowered = (title + " " + description + " " + text[:5000]).lower()
        has_viewport = bool(soup.find("meta", attrs={"name": re.compile("^viewport$", re.I)}))
        has_menu_services = bool(re.search(
            r"menu|ementa|card[aá]pio|services|serviços|servicos",
            lowered
        ))
        has_contact_route = bool(
            re.search(r"mailto:|tel:|contact|contacto|contato", html.lower())
            or emails or phones
        )
        flags = {
            "mobile_viewport_present": has_viewport,
            "menu_or_services_text_present": has_menu_services,
            "social_link_present": bool(socials),
            "meta_description_present": bool(description),
            "contact_route_or_public_contact_present": has_contact_route,
        }
        observations = []
        if not has_viewport:
            observations.append("No mobile viewport meta tag was found in the fetched HTML.")
        if not has_menu_services:
            observations.append("No menu/services wording was found in the fetched homepage text.")
        if not socials:
            observations.append("No Instagram/Facebook link was found in the fetched page.")
        if not description:
            observations.append("No meta description was found in the fetched page.")
        if not has_contact_route:
            observations.append("No contact route or public email/phone was found in the fetched page.")

        category_terms = (
            "restaurant", "cafe", "café", "coffee", "bakery", "salon",
            "gym", "fitness", "boutique", "bistro", "menu", "hair", "beauty"
        )
        category_matches = sorted({term for term in category_terms if term in lowered})
        score_components = {
            "public_website_fetched": 25,
            "page_title_present": 10 if title else 0,
            "business_category_terms_found": 20 if category_matches else 0,
            "contact_route_or_public_contact_found": 15 if has_contact_route else 0,
            "menu_or_services_context_found": 15 if has_menu_services else 0,
            "social_profile_link_found": 10 if socials else 0,
            "meta_description_found": 5 if description else 0,
        }
        evidence_score = sum(score_components.values())

        return {
            "url": response.url,
            "title": title,
            "description": description,
            "text": text,
            "emails": emails,
            "phones": phones,
            "socials": sorted(set(socials))[:3],
            "flags": flags,
            "observations": observations,
            "category_matches": category_matches,
            "score_components": score_components,
            "evidence_score": evidence_score,
        }
    except (requests.RequestException, ValueError, OSError):
        return None


def build_offer(page, is_food):
    observations = page["observations"]
    if not observations:
        return (
            "No clear HTML-level gap was detected. Do not claim a design problem; "
            "manually inspect the website and current visuals before proposing a service."
        )
    if is_food and not page["flags"]["menu_or_services_text_present"]:
        observation = "No menu/services wording was found in the fetched homepage text."
        return (
            observation + " AI suggestion: check whether the menu is available on another "
            "page or as a PDF before offering menu design."
        )
    if not page["flags"]["social_link_present"]:
        observation = "No Instagram/Facebook link was found in the fetched page."
        return (
            observation + " AI suggestion: inspect the business's active social profiles "
            "before proposing matching social graphics."
        )
    if not page["flags"]["mobile_viewport_present"]:
        observation = "No mobile viewport meta tag was found in the fetched HTML."
        return (
            observation + " AI suggestion: manually review mobile presentation before "
            "proposing a mobile-first visual refresh."
        )
    return (
        observations[0] + " AI suggestion: visually inspect the page and propose only a "
        "service that addresses a confirmed issue."
    )


def discover():
    leads = []
    seen = set()
    for country in ("Portugal", "UK"):
        if country == "UK" and len(leads) >= MAX_LEADS:
            break
        for search_country, area, phrase in SEARCHES:
            if search_country != country or len(leads) >= MAX_LEADS:
                continue
            try:
                results = DDGS().text(
                    f"{phrase} -directory -tripadvisor -booking",
                    max_results=10
                )
            except Exception as error:
                print(f"Search warning ({area}): {type(error).__name__}")
                continue

            for item in results or []:
                if len(leads) >= MAX_LEADS:
                    break
                candidate_url = canonical(item.get("href", ""))
                if not candidate_url:
                    continue
                domain = domain_of(candidate_url)
                if (
                    not domain or domain in SKIP
                    or any(domain.endswith("." + skipped) for skipped in SKIP)
                    or domain in seen
                ):
                    continue

                page = fetch_page(candidate_url)
                if not page:
                    continue
                if not page["category_matches"]:
                    continue

                seen.add(domain)
                name = (
                    page["title"] or item.get("title", "")
                ).split("|")[0].split("–")[0].split("-")[0].strip()[:100]
                lowered = (
                    page["title"] + " " + page["description"] + " " + page["text"][:2500]
                ).lower()
                is_food = any(
                    term in lowered
                    for term in ("restaurant", "cafe", "café", "coffee", "menu", "bistro")
                )
                evidence = " | ".join(
                    part for part in (
                        "Page title: " + page["title"] if page["title"] else "",
                        "Meta description: " + page["description"] if page["description"] else "",
                        "Page text excerpt: " + page["text"][:500]
                    ) if part
                )[:1200]

                leads.append({
                    "business_name": name or domain,
                    "country": country,
                    "area": area,
                    "website": page["url"],
                    "domain": domain,
                    "public_email": page["emails"][0] if page["emails"] else "",
                    "public_phone": page["phones"][0] if page["phones"] else "",
                    "social_profiles": page["socials"],
                    "evidence": evidence,
                    "evidence_type": "Fetched public website HTML",
                    "evidence_score": page["evidence_score"],
                    "score_components": page["score_components"],
                    "observed_website_signals": page["observations"],
                    "design_opportunity": build_offer(page, is_food),
                    "recommended_service": (
                        "AI suggestion: inspect menu accessibility and current menu visuals before offering menu design."
                        if is_food else
                        "AI suggestion: inspect current promotional/social visuals before offering a design service."
                    ),
                    "source_url": item.get("href", ""),
                    "verification": (
                        "Website fetched successfully; category terms found on the page. "
                        "Text-only checks do not verify visual design quality or buying intent."
                    ),
                })
                time.sleep(0.7)

        if country == "Portugal" and len(leads) < MAX_LEADS:
            print(
                f"Portugal yielded {len(leads)} website-verified candidates; "
                "checking UK for remaining places."
            )
    return leads[:MAX_LEADS]


def main():
    leads = discover()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    payload = {"generated_at": stamp, "count": len(leads), "leads": leads}
    (OUT / "prospects.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    fields = [
        "business_name", "country", "area", "website", "public_email",
        "public_phone", "social_profiles", "evidence", "evidence_type",
        "evidence_score", "score_components", "observed_website_signals",
        "design_opportunity", "recommended_service", "source_url", "verification"
    ]
    with (OUT / "prospects.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for lead in leads:
            row = {key: lead.get(key, "") for key in fields}
            row["social_profiles"] = "; ".join(lead["social_profiles"])
            row["score_components"] = json.dumps(lead["score_components"], ensure_ascii=False)
            row["observed_website_signals"] = "; ".join(lead["observed_website_signals"])
            writer.writerow(row)

    lines = [
        "# Fahim Graphic Design — Daily Client Discovery", "",
        f"Generated: {stamp}",
        f"Website-verified candidates: **{len(leads)}** (target: {MAX_LEADS})", "",
        "Research only. The evidence score measures research completeness, not purchase intent. "
        "Text-only HTML checks cannot establish visual quality. Verify manually before contacting.", ""
    ]
    for index, lead in enumerate(leads, 1):
        lines += [
            f"## {index}. {lead['business_name']}",
            f"- **Location searched:** {lead['area']}, {lead['country']}",
            f"- **Website:** {lead['website']}",
            f"- **Public email:** {lead['public_email'] or 'Not found on checked page'}",
            f"- **Public phone:** {lead['public_phone'] or 'Not found on checked page'}",
            f"- **Social profiles:** {', '.join(lead['social_profiles']) if lead['social_profiles'] else 'Not found on checked page'}",
            f"- **Evidence score:** {lead['evidence_score']}/100 (research completeness only)",
            f"- **Evidence:** {lead['evidence'] or 'No useful page text found'}",
            f"- **Observed signals:** {'; '.join(lead['observed_website_signals']) or 'No HTML-level gaps detected'}",
            f"- **Potential offer (AI suggestion):** {lead['design_opportunity']}",
            f"- **Source:** {lead['website']}",
            f"- **Search result source:** {lead['source_url']}",
            f"- **Verification limitation:** {lead['verification']}", ""
        ]
    if not leads:
        lines += [
            "No candidates passed website and category checks. This may reflect search "
            "rate limits or restrictive URL validation, not absence of suitable businesses."
        ]
    lines += [
        "", "Portfolio: https://mahfijurrahmanfahim-ctrl.github.io/fahim-graphic-design-portfolio/"
    ]
    (OUT / "prospects.md").write_text("\n".join(lines), encoding="utf-8")
    print(
        f"Completed: {len(leads)} website-verified candidates. "
        "Reports: out/prospects.md, out/prospects.csv, out/prospects.json"
    )


if __name__ == "__main__":
    main()
