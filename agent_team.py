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
        "name": "Business Analyst",
        "purpose": "Assess the prospect and separate verified evidence from unknowns.",
        "instruction": (
            "Analyse the supplied business information for Fahim Graphic Design. "
            "Identify only opportunities supported by the supplied evidence. "
            "Separate facts, reasonable hypotheses, and unknowns. Never claim the "
            "business needs a redesign unless the evidence demonstrates it. "
            "Recommend one relevant service and explain why."
        ),
    },
    {
        "name": "Creative Director",
        "purpose": "Define a commercially relevant creative direction.",
        "instruction": (
            "Act as the Creative Director. Based only on the business analysis, "
            "propose one focused visual direction for a sample or pitch. Specify "
            "audience, visual hierarchy, style, colour direction, and the business "
            "goal. Keep the idea realistic for a small-business client."
        ),
    },
    {
        "name": "Design Strategist",
        "purpose": "Turn the direction into an actionable design brief.",
        "instruction": (
            "Act as a senior design strategist. Convert the analysis and creative "
            "direction into a practical design brief for Fahim Graphic Design. "
            "Specify deliverable, dimensions/platform where relevant, required "
            "assets, layout, typography approach, quality checks, and what must "
            "not be invented. Do not claim a finished design has been created."
        ),
    },
    {
        "name": "Sales Manager",
        "purpose": "Prepare a truthful, personalised outreach draft.",
        "instruction": (
            "Act as a careful B2B sales manager. Write one concise, personalised "
            "first-contact message for the business using only supported facts. "
            "Offer one relevant service and a low-friction next step. Do not invent "
            "a relationship, business problem, testimonial, price, deadline, or "
            "contact detail. Do not imply the message was sent."
        ),
    },
    {
        "name": "Chief Agent",
        "purpose": "Review the team output and recommend the next human-approved action.",
        "instruction": (
            "Act as the Chief Agent and quality reviewer. Audit the preceding "
            "outputs for unsupported claims, contradictions, vague design advice, "
            "and sales risks. Return: (1) final opportunity assessment, (2) best "
            "service offer, (3) approved design brief, (4) revised outreach draft, "
            "(5) evidence gaps to verify, and (6) one recommended next action. "
            "Mark any uncertainty clearly. Nothing has been sent or published."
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
