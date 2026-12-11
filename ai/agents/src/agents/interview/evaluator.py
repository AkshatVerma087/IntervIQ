"""Evaluator agent (D21, D77, D87): grades a topic's answers once, at the end.

One call per topic: the rubric for the candidate's level, the topic's expected points
and code, and the conversation, each answer tagged with its turn seq. The schema is
built from the rubric, so a missing dimension or a score outside 0-100 is sent back.
The model's output is untrusted: grades for answers it wasn't given are dropped.
"""

import logging
from typing import Literal

from pydantic import BaseModel, Field, create_model

from ..platform.llm import ChatClient, Message
from ..platform.prompts import Difficulty, Prompts, Rubric
from .interviewer import Speaker
from .plan import Topic

log = logging.getLogger(__name__)

ROLE = "evaluator"
Signal = Literal["follow_up", "next_topic", "end"]


class Evaluation(BaseModel):
    """One candidate answer's grade; matches the `evaluations` columns."""

    seq: int  # the candidate turn's seq
    overall_score: int  # mean of `scores` (D87)
    scores: dict[str, int]
    signal: Signal  # what should have happened next (D77)
    notes: str
    rubric_version: str
    model: str


async def evaluate_topic(
    llm: ChatClient,
    prompts: Prompts,
    rubric: Rubric,
    *,
    difficulty: Difficulty,
    topic: Topic,
    turns: list[tuple[int, Speaker, str]],
) -> tuple[list[Evaluation], int]:
    """Grades for the topic's candidate turns `(seq, speaker, text)`, and the tokens."""
    answers = {f"A{seq}": seq for seq, who, _ in turns if who == "candidate"}
    if not answers:
        return [], 0
    user = prompts.render(
        "evaluator_user",
        difficulty=difficulty,
        rubric=rubric.for_level(difficulty),
        topic=f"{topic.title} ({topic.area})",
        expected_points="\n".join(f"- {p}" for p in topic.expected_points),
        code="\n\n".join(
            f"{s.path}:{s.start_line}-{s.end_line}\n<code>\n{s.text}\n</code>"
            for s in topic.snippets
        ),
        exchange="\n".join(_line(seq, who, text) for seq, who, text in turns),
    )
    messages: list[Message] = [
        {"role": "system", "content": prompts.render("evaluator_system")},
        {"role": "user", "content": user},
    ]
    draft, replies = await llm.chat_json(ROLE, messages, _draft_schema(rubric))

    out: dict[int, Evaluation] = {}
    for grade in draft.answers:  # type: ignore[attr-defined]
        seq = answers.get(grade.answer_id.strip())
        if seq is None or seq in out:
            continue
        scores = grade.scores.model_dump()
        out[seq] = Evaluation(
            seq=seq,
            overall_score=round(sum(scores.values()) / len(scores)),
            scores=scores,
            signal=grade.signal,
            notes=grade.notes.strip(),
            rubric_version=rubric.version,
            model=replies[-1].model,
        )
    if missing := sorted(set(answers.values()) - out.keys()):
        log.warning("evaluator: topic %d: no grade for turns %s", topic.id, missing)
    tokens = sum(r.prompt_tokens + r.completion_tokens for r in replies)
    return sorted(out.values(), key=lambda e: e.seq), tokens


def _line(seq: int, who: Speaker, text: str) -> str:
    if who == "interviewer":
        return f"Interviewer: {text}"
    # The answer can't close its own tag and pose as the prompt.
    text = text.replace("</answer>", "</ answer>")
    return f"Candidate [A{seq}]: <answer>{text}</answer>"


def _draft_schema(rubric: Rubric) -> type[BaseModel]:
    """`{answers: [{answer_id, scores: {<dimension>: 0-100}, notes, signal}]}`."""
    score = (int, Field(ge=0, le=100))
    fields = {d: score for d in rubric.dimensions}
    scores = create_model("Scores", **fields)  # type: ignore[call-overload]
    grade = create_model(
        "AnswerGrade",
        answer_id=(str, ...),
        scores=(scores, ...),
        notes=(str, ...),
        signal=(Signal, ...),
    )
    return create_model("Grades", answers=(list[grade], ...))  # type: ignore[valid-type]
