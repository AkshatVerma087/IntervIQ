"""Interview plan shapes: what the Planner asks for, and what it keeps."""

from pydantic import BaseModel

from ..platform.prompts import Difficulty


class TopicDraft(BaseModel):
    """One topic as the model returns it; checked before it is kept."""

    area: str
    title: str
    target_files: list[str]
    snippet_ids: list[str]
    expected_points: list[str]
    question: str


class PlanDraft(BaseModel):
    topics: list[TopicDraft]


class Snippet(BaseModel):
    path: str
    start_line: int
    end_line: int
    text: str


class Topic(BaseModel):
    id: int
    area: str
    title: str
    target_files: list[str]
    expected_points: list[str]
    question: str  # the opening question (D88)
    snippets: list[Snippet]  # 1-2, reused by the Interviewer every turn


class Plan(BaseModel):
    difficulty: Difficulty
    areas: list[str]
    topics: list[Topic]
