
from pydantic import BaseModel, Field


class ImplementationPlan(BaseModel):
    ticket_summary: str = Field(
        description="A concise summary of the software ticket."
    )

    problem: str = Field(
        description="The problem that needs to be solved."
    )

    proposed_changes: list[str] = Field(
        description="Specific code changes required."
    )

    files_to_inspect: list[str] = Field(
        description="Files that should be inspected before implementation."
    )

    acceptance_criteria: list[str] = Field(
        description="Conditions that must be satisfied for the ticket to be complete."
    )

    testing_strategy: list[str] = Field(
        description="Tests required to verify the implementation."
    )

    risks: list[str] = Field(
        description="Potential risks or uncertainties."
    )
