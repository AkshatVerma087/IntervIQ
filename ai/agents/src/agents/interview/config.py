"""Interview settings (D85) and areas (D83), read from ai/agents/interview.yaml."""

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

INTERVIEW_FILE_ENV = "AGENTS_INTERVIEW_FILE"
_DEFAULT_FILE = Path(__file__).resolve().parents[3] / "interview.yaml"


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Cap(_Config):
    default: int = Field(ge=0)
    max: int = Field(ge=0)

    @model_validator(mode="after")
    def _default_within_max(self) -> "Cap":
        if self.default > self.max:
            raise ValueError("default must not exceed max")
        return self


class Caps(_Config):
    topics: Cap
    follow_ups: Cap  # per topic (D75)


class PlannerSettings(_Config):
    snippets_per_area: int = Field(gt=0)
    hits_per_query: int = Field(gt=0)
    max_snippet_chars: int = Field(gt=0)
    chat_timeout_s: float = Field(gt=0)


class Area(_Config):
    description: str
    queries: tuple[str, ...] = Field(min_length=1)


class InterviewConfig(_Config):
    caps: Caps
    planner: PlannerSettings
    areas: dict[str, Area] = Field(min_length=1)

    def topic_count(self, max_questions: int | None = None) -> int:
        """The caller's max_questions, or the default; within 1..max (D85)."""
        n = self.caps.topics.default if max_questions is None else max_questions
        if not 1 <= n <= self.caps.topics.max:
            raise ValueError(f"max_questions must be 1..{self.caps.topics.max}")
        return n

    def check_areas(self, areas: list[str]) -> list[str]:
        """The chosen areas in order, without repeats; unknown names are refused."""
        if unknown := sorted(set(areas) - self.areas.keys()):
            raise ValueError(f"unknown areas {unknown}")
        if not areas:
            raise ValueError("choose at least one area")
        return list(dict.fromkeys(areas))


def load_interview_config(path: Path | None = None) -> InterviewConfig:
    path = path or Path(os.environ.get(INTERVIEW_FILE_ENV, _DEFAULT_FILE))
    return InterviewConfig.model_validate(
        yaml.safe_load(path.read_text(encoding="utf-8"))
    )
