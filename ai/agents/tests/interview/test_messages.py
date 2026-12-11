import pytest
from pydantic import ValidationError

from agents.interview.config import Messages, load_interview_config

MESSAGES = load_interview_config().messages
OPENER = {"title": "Path checks", "question": "How are {reads} kept inside?"}


def first(texts):
    return texts[0]


def test_shipped_messages_fill_in_every_wording():
    for kind in ("greeting", "next_topic"):
        texts = getattr(MESSAGES, kind)
        assert len(texts) > 1  # D91
        for i in range(len(texts)):
            said = MESSAGES.say(kind, lambda t, i=i: t[i], **OPENER)
            assert said.endswith("\n\nHow are {reads} kept inside?")  # braces kept
            assert "{" not in said.removesuffix(OPENER["question"])
    for text in MESSAGES.closing:
        assert MESSAGES.say("closing", lambda t, text=text: text) == text


def test_say_picks_at_random_by_default():
    said = {MESSAGES.say("closing") for _ in range(200)}
    assert said == set(MESSAGES.closing)


def messages(**overrides):
    texts = {
        "greeting": ["{question}"],
        "next_topic": ["{question}"],
        "closing": ["Bye."],
    }
    return Messages.model_validate(texts | overrides)


@pytest.mark.parametrize(
    "overrides",
    [
        {"next_topic": ["Next: {title}."]},  # loses the question
        {"greeting": ["Hi {name}. {question}"]},  # unknown placeholder
        {"closing": ["Bye {title}."]},  # closing takes none
        {"greeting": ["{question.x}"]},
        {"closing": []},
    ],
)
def test_bad_messages_are_refused_at_load(overrides):
    with pytest.raises(ValidationError):
        messages(**overrides)


def test_say_uses_the_picked_wording():
    m = messages(next_topic=["A {question}", "B {title}: {question}"])
    assert m.say("next_topic", first, title="t", question="q") == "A q"
