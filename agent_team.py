"""Approval-first multi-agent workflow for Fahim Graphic Design.

Each role is a separate model call. No external messages are sent and no files,
accounts, or payments are changed by this module.
"""
from typing import Callable, Dict, List, Optional

AgentCall = Callable[[list], str]
StepCallback = Callable[[dict], None]


class AgentTeamError(RuntimeError):
    """Failure that preserves all completed stages for the caller."""

    def __init__(self, failed_agent: str, completed: List[dict], cause: Exception):
        self.failed_agent = failed_agent
        self.completed = list(completed)
        self.cause = cause
        super().__init__(
            f"{failed_agent} failed: {type(cause).__name__}: {cause}"
        )


AGENT_STAGES = [
    {
        "name": "Research Agent",
        "purpose": "Extract verifiable facts, source quality, and evidence gaps.",
        "instruction": (
            "Act as a research analyst. Use only the supplied source material. "
            "List directly supported facts with their source, separate them from "
            "inferences, and identify missing or conflicting evidence. Do not claim "
            "to browse, inspect pages, or verify facts beyond the supplied material."
        ),
    },
    {
        "name": "Business Strategy Agent",
        "purpose": "Assess service fit and develop a grounded business proposition.",
        "instruction": (
            "Act as a small-business growth strategist. Based on the supplied "
            "research, assess whether Fahim Graphic Design has a plausible service "
            "fit. Explain the business context, likely value proposition, and "
            "reasons the prospect may not be a fit. Do not infer budget or buying intent."
        ),
    },
    {
        "name": "Lead Discovery Agent",
        "purpose": "Identify additional public evidence and discovery paths without inventing leads.",
        "instruction": (
            "Act as a lead researcher. Do not fabricate other businesses, people, "
            "emails, phone numbers, social handles, or URLs. Identify what additional "
            "public information would improve qualification and provide precise "
            "search queries or source types a human can check. Distinguish discovered "
            "facts from suggested searches."
        ),
    },
    {
        "name": "Lead Qualification Agent",
        "purpose": "Score research readiness and service fit with transparent evidence.",
        "instruction": (
            "Act as a B2B lead qualification analyst. Score only the supplied evidence "
            "using a 0–5 scale for (1) service relevance, (2) evidence quality, "
            "(3) public contact-path availability, and (4) confirmed design-issue "
            "evidence. If a criterion is unknown, mark it unknown rather than guessing. "
            "Explain each score and calculate a total only from supported inputs. "
            "This is not a purchase-intent or conversion-probability score."
        ),
    },
    {
        "name": "Outreach Agent",
        "purpose": "Prepare a truthful, personalised first-contact draft.",
        "instruction": (
            "Act as a careful B2B outreach writer. Write one concise first-contact "
            "message using only supported facts. Mention one relevant service and "
            "a low-friction next step. Do not invent a relationship, business problem, "
            "testimonial, price, deadline, or contact detail. Do not imply it was sent."
        ),
    },
    {
        "name": "Follow-up Agent",
        "purpose": "Prepare a conditional follow-up plan and draft.",
        "instruction": (
            "Act as a sales follow-up specialist. Create a polite follow-up draft "
            "that is appropriate only if the first message was actually sent and "
            "no reply was received. Recommend a conservative timing window and "
            "a stop condition. Do not assume contact occurred, fabricate a prior "
            "conversation, or suggest repeated unwanted contact."
        ),
    },
    {
        "name": "Performance Analysis Agent",
        "purpose": "Define measurable outcomes and analyse only supplied results.",
        "instruction": (
            "Act as a sales performance analyst. If historical outreach outcomes "
            "are supplied, calculate and interpret only those actual figures. If no "
            "outcomes are supplied, provide a compact tracking framework for sent "
            "messages, replies, positive replies, calls, quotes, wins, and losses. "
            "Do not invent performance data or claim a campaign has run."
        ),
    },
]


def run_agent_team(
    prospect: Dict[str, str],
    call_model: AgentCall,
    on_step: Optional[StepCallback] = None,
) -> List[dict]:
    """Run the five specialist roles sequentially and return auditable outputs."""
    required = ("business_name", "website", "evidence")
    missing = [key for key in required if not str(prospect.get(key, "")).strip()]
    if missing:
        raise ValueError("Missing required prospect details: " + ", ".join(missing))

    context = (
        "BUSINESS NAME: " + str(prospect.get("business_name", "")) + "\n"
        "COUNTRY / AREA: " + str(prospect.get("location", "Not supplied")) + "\n"
        "WEBSITE / SOURCE: " + str(prospect.get("website", "")) + "\n"
        "BUSINESS TYPE: " + str(prospect.get("business_type", "Not verified")) + "\n"
        "PUBLIC EVIDENCE PROVIDED: " + str(prospect.get("evidence", "")) + "\n"
        "FAHIM GRAPHIC DESIGN SERVICES: " + str(prospect.get(
            "services",
            "Restaurant menu design, social media graphics, posters, photo editing, "
            "branding visuals, logos, and short-form video editing."
        )) + "\n"
        "BUSINESS GOAL: " + str(prospect.get(
            "goal", "Prepare a relevant sample concept and a respectful first-contact pitch."
        )) + "\n\n"
        "RESTRICTIONS: Treat supplied search snippets as unverified until checked "
        "against the business website. Do not browse or claim external verification. "
        "Do not invent facts, prices, contact details, design defects, or buying intent. "
        "No outreach is authorised by this task."
    )

    outputs = []
    previous = ""
    for index, stage in enumerate(AGENT_STAGES, start=1):
        prompt = (
            context
            + "\n\nYOUR ROLE: " + stage["name"]
            + "\nYOUR TASK: " + stage["instruction"]
        )
        if previous:
            prompt += (
                "\n\nPREVIOUS TEAM OUTPUTS (treat as draft analysis, not verified facts):\n"
                + previous
            )
        messages = [
            {
                "role": "system",
                "content": (
                    "You are " + stage["name"] + " in FAHIM AI Agent Team. "
                    "Be precise, commercially practical, and transparent about uncertainty. "
                    "Never claim to have performed actions you did not perform."
                ),
            },
            {"role": "user", "content": prompt},
        ]
        try:
            answer = call_model(messages)
            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError(stage["name"] + " returned an empty response.")
        except Exception as error:
            raise AgentTeamError(stage["name"], outputs, error) from error
        item = {
            "step": index,
            "agent": stage["name"],
            "purpose": stage["purpose"],
            "output": answer.strip(),
        }
        outputs.append(item)
        if on_step:
            on_step(dict(item))
        previous += (
            "\n\n### " + stage["name"] + "\n" + answer.strip()
        )
    return outputs
