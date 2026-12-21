# FAHIM AI Agent Team

An approval-first, sequential multi-agent workflow inside the existing Streamlit FAHIM AI app.

## Included agents

1. **Business Analyst** — separates supplied evidence, hypotheses, and unknowns; identifies one supportable service opportunity.
2. **Creative Director** — proposes a focused visual direction.
3. **Design Strategist** — turns the direction into an actionable design brief.
4. **Sales Manager** — drafts one truthful first-contact message.
5. **Chief Agent** — audits the preceding work and produces a final recommendation.

## How to use

1. Deploy or open the existing Streamlit app.
2. Run Client Finder, or select a previously found prospect in the Agent Team panel.
3. Check the business name, website/source URL, and evidence. You can also enter a prospect manually.
4. Confirm the selected AI provider and its pricing/credit balance.
5. Tick the cost acknowledgement and run the five-agent workflow.
6. Review every agent output, especially the Chief Agent audit.
7. Download the JSON report. Manually verify all facts and decide whether to use the outreach draft.

## Important limits

- Each run makes **five separate model requests**. Provider pricing, quotas, and availability depend on the selected model and configured API account. Free-first routing is not a guarantee of zero cost.
- The agents process only the information supplied in the app. They do not independently verify websites or prove that a business wants to buy.
- The workflow does not send emails, WhatsApp messages, social DMs, publish designs, create accounts, or spend money.
- The report is held in Streamlit session state and can be downloaded as JSON. This first version does not save Agent runs to a dedicated persistent database.
- The five roles are sequential model calls with separate instructions and shared task context; they are not independent background processes running continuously.

## Safety and quality rules

- Use public business information only.
- Keep source URLs and evidence with each prospect.
- Do not invent business problems, contact details, prices, client relationships, testimonials, or buying intent.
- Respect opt-outs and applicable privacy and electronic-marketing rules, including GDPR and Portuguese law.
- Require human review before any outreach or publication.

## Files

- `agent_team.py` — agent roles and orchestration.
- `app.py` — Streamlit interface and provider integration.
