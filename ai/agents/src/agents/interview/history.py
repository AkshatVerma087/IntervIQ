"""Interview history (D88, D89): this topic word for word, earlier ones summarised.

When the interview moves on, the `summarizer` role folds the finished topic into the
running summary. This runs while the candidate reads the next opener (D82), so a
failed call doesn't stop the interview: the old summary is kept with the topic's title.
"""

import logging

import httpx

from ..platform.llm import ChatClient, LLMError, Message
from ..platform.prompts import Prompts
from .interviewer import Speaker
from .plan import Topic

log = logging.getLogger(__name__)

ROLE = "summarizer"
Turns = list[tuple[int, Speaker, str]]  # (seq, speaker, text), as in the turns table


def conversation(turns: Turns, *, ids: bool = False) -> str:
    """A topic's turns for a prompt; each answer tagged `[A<seq>]` when `ids` is set."""
    lines = []
    for seq, who, text in turns:
        if who == "interviewer":
            lines.append(f"Interviewer: {text}")
            continue
        # The answer can't close its own tag and pose as the prompt.
        text = text.replace("</answer>", "</ answer>")
        tag = f" [A{seq}]" if ids else ""
        lines.append(f"Candidate{tag}: <answer>{text}</answer>")
    return "\n".join(lines)


async def fold_topic(
    llm: ChatClient, prompts: Prompts, *, summary: str, topic: Topic, turns: Turns
) -> tuple[str, int]:
    """The summary with the finished topic folded in, and the tokens it took."""
    title = f"{topic.title} ({topic.area})"
    messages: list[Message] = [
        {"role": "system", "content": prompts.render("summarizer_system")},
        {
            "role": "user",
            "content": prompts.render(
                "summarizer_user",
                summary=summary or "(none)",
                topic=title,
                exchange=conversation(turns),
            ),
        },
    ]
    tokens = 0
    try:
        reply = await llm.chat(ROLE, messages)
        tokens = reply.prompt_tokens + reply.completion_tokens
        if text := reply.text.strip():
            return text, tokens
        log.warning("summarizer: empty summary for topic %d", topic.id)
    except (httpx.HTTPError, LLMError) as e:
        log.warning("summarizer: topic %d not summarised: %s", topic.id, e)
    return "\n".join(filter(None, [summary, f"Also covered: {title}."])), tokens
