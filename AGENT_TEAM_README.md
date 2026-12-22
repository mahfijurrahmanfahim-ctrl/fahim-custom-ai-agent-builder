# FAHIM AI Agent Team

An approval-first, sequential multi-agent workflow inside the existing Streamlit FAHIM AI app.

## Included agents

1. **Research Agent** — extracts supplied facts, source quality and evidence gaps.
2. **Business Strategy Agent** — assesses service fit and develops a grounded proposition.
3. **Lead Discovery Agent** — identifies further public evidence to seek and suggests search paths; it does not invent leads.
4. **Lead Qualification Agent** — scores service fit and evidence readiness with unknowns kept explicit.
5. **Outreach Agent** — drafts a truthful first-contact message.
6. **Follow-up Agent** — prepares a conditional follow-up plan and draft, only if contact was actually made.
7. **Performance Analysis Agent** — analyses supplied outcomes or defines a tracking framework without inventing metrics.

## How to use

1. Deploy or open the existing Streamlit app.
2. Run Client Finder, or select a previously found prospect in the Agent Team panel.
3. Check the business name, website/source URL, and evidence. You can also enter a prospect manually.
4. Confirm the selected AI provider and its pricing/credit balance.
5. Tick the cost acknowledgement and run the seven-agent workflow. Transient provider failures receive one bounded retry; Auto mode then falls through the configured free-first provider list.
6. Review every agent output, especially the Chief Agent audit.
7. Download the JSON report. Manually verify all facts and decide whether to use the outreach draft.

## Important limits

- Each run makes **seven separate model requests**. Provider pricing, quotas, and availability depend on the selected model and configured API account. Free-first routing is not a guarantee of zero cost.
- The agents process only the information supplied in the app. The Research and Lead Discovery agents do not independently browse. They do not prove that a business wants to buy.
- The workflow does not send emails, WhatsApp messages, social DMs, publish designs, create accounts, or spend money.
- Each completed stage is committed to Streamlit session state immediately. If a later stage fails, completed outputs remain visible with the failed stage and completion count; download the partial JSON report to retain it beyond the session. Agent-run history is not yet stored in a dedicated persistent database.
- The seven roles are sequential model calls with separate instructions and shared task context; they are not independent background processes running continuously.

## Safety and quality rules

- Use public business information only.
- Keep source URLs and evidence with each prospect.
- Do not invent business problems, contact details, prices, client relationships, testimonials, or buying intent.
- Respect opt-outs and applicable privacy and electronic-marketing rules, including GDPR and Portuguese law.
- Require human review before any outreach or publication.

## Files

- `agent_team.py` — agent roles and orchestration.
- `app.py` — Streamlit interface and provider integration.
