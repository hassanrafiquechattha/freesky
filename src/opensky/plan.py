"""Dry-run plans: what FreeSky would do, without doing it."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from opensky.safety import redact, redact_value


@dataclass(frozen=True)
class PlanStep:
    index: int
    tool: str
    description: str
    arguments: dict = field(default_factory=dict)
    needs_review: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DryRunPlan:
    task: str
    steps: list[PlanStep] = field(default_factory=list)
    answer: str = ""

    def add(self, tool: str, description: str, arguments: dict, needs_review: bool = False) -> PlanStep:
        step = PlanStep(
            index=len(self.steps) + 1,
            tool=tool,
            description=redact(description),
            arguments=redact_value(arguments),
            needs_review=bool(needs_review),
        )
        self.steps.append(step)
        return step

    def to_dict(self) -> dict:
        return {
            "task": redact(self.task),
            "dry_run": True,
            "steps": [step.to_dict() for step in self.steps],
            "answer": redact(self.answer),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"

    def numbered(self) -> str:
        if not self.steps:
            return "Dry-run plan: no actions were planned."
        lines = ["Dry-run plan (nothing was executed):"]
        for step in self.steps:
            review = " [review required]" if step.needs_review else ""
            lines.append(f"  {step.index}. {step.description}{review}")
        return "\n".join(lines)

    def to_markdown(self) -> str:
        lines = ["# FreeSky dry-run plan", "", f"**Task:** {redact(self.task)}", ""]
        if self.steps:
            lines.append("## Planned actions")
            lines.append("")
            for step in self.steps:
                review = " _(review required)_" if step.needs_review else ""
                lines.append(f"{step.index}. `{step.tool}` — {step.description}{review}")
                if step.arguments:
                    lines.append(f"   - Arguments: `{json.dumps(step.arguments, ensure_ascii=False)}`")
        else:
            lines.append("No actions were planned.")
        if self.answer:
            lines.extend(["", "## Model answer", "", redact(self.answer)])
        lines.extend(["", "_Dry run: no mouse, keyboard, app or overlay action was taken._", ""])
        return "\n".join(lines)


def render_plan(plan: DryRunPlan, fmt: str) -> str:
    if fmt == "json":
        return plan.to_json()
    if fmt == "markdown":
        return plan.to_markdown()
    if fmt == "text":
        parts = []
        if plan.answer:
            parts.append(redact(plan.answer))
        parts.append(plan.numbered())
        return "\n".join(parts) + "\n"
    raise ValueError(f"unknown plan format {fmt!r}")
