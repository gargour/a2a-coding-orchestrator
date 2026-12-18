from dataclasses import dataclass

SENSITIVE_KEYWORDS = (
    "delete",
    "drop",
    "remove file",
    "rm ",
    "reset",
    "migrate",
    "deploy",
    "push",
    "force",
)


@dataclass(frozen=True)
class HitlDecision:
    requires_approval: bool
    reason: str = ""
    prompt: str = ""


def evaluate_hitl_policy(instruction: str, require_all_writes: bool = False) -> HitlDecision:
    """Evaluate whether an instruction requires human-in-the-loop approval."""
    normalized = instruction.strip().lower()

    if require_all_writes:
        return HitlDecision(
            requires_approval=True,
            reason="require_all_writes_enabled",
            prompt=f"Approve execution of instruction: {instruction}",
        )

    for kw in SENSITIVE_KEYWORDS:
        if kw in normalized:
            return HitlDecision(
                requires_approval=True,
                reason=f"sensitive_keyword:{kw}",
                prompt=f"Sensitive action detected ('{kw}'). Approve running: {instruction}",
            )

    return HitlDecision(requires_approval=False)