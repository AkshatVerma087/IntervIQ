"""Prompt templates (D78) and the scoring rubric (D79), read from ai/agents/ (D80).

Templates are trusted files; the values put into them are not. str.format does not
re-read braces inside a value, so repo code and answers go in as plain text.
"""

import os
from pathlib import Path
from string import Formatter
from typing import Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

PROMPTS_DIR_ENV = "AGENTS_PROMPTS_DIR"
RUBRIC_FILE_ENV = "AGENTS_RUBRIC_FILE"
_AGENTS_DIR = Path(__file__).resolve().parents[3]

Difficulty = Literal["junior", "mid", "senior"]  # D74
LEVELS: tuple[str, ...] = get_args(Difficulty)


class Prompts:
    """Every `<name>.md` in the prompts folder, filled in with `render`."""

    def __init__(self, directory: Path | None = None) -> None:
        directory = directory or Path(
            os.environ.get(PROMPTS_DIR_ENV, _AGENTS_DIR / "prompts")
        )
        self._templates: dict[str, str] = {}
        self._fields: dict[str, set[str]] = {}
        for path in sorted(directory.glob("*.md")):
            text = path.read_text(encoding="utf-8").strip()
            fields = {f for _, f, _, _ in Formatter().parse(text) if f is not None}
            # Plain names only: no {a.b}, {a[0]} or positional {}.
            if bad := sorted(f for f in fields if not f.isidentifier()):
                raise ValueError(f"{path.name}: bad placeholders {bad}")
            self._templates[path.stem] = text
            self._fields[path.stem] = fields
        if not self._templates:
            raise ValueError(f"no prompt templates in {directory}")

    def fields(self, name: str) -> set[str]:
        return set(self._fields[name])

    def render(self, name: str, **values: object) -> str:
        if name not in self._templates:
            raise KeyError(f"unknown prompt {name!r}")
        expected = self._fields[name]
        if expected != values.keys():
            missing = sorted(expected - values.keys())
            extra = sorted(values.keys() - expected)
            raise KeyError(f"{name}: missing {missing}, unexpected {extra}")
        return self._templates[name].format(**values)


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Dimension(_Config):
    description: str
    levels: dict[Difficulty, str]

    @field_validator("levels")
    @classmethod
    def _every_level(cls, levels: dict[str, str]) -> dict[str, str]:
        if missing := [lv for lv in LEVELS if lv not in levels]:
            raise ValueError(f"missing levels {missing}")
        return levels


class Rubric(_Config):
    version: str
    dimensions: dict[str, Dimension]

    @field_validator("dimensions")
    @classmethod
    def _not_empty(cls, dims: dict[str, Dimension]) -> dict[str, Dimension]:
        if not dims:
            raise ValueError("the rubric needs at least one dimension")
        return dims

    def for_level(self, level: Difficulty) -> str:
        """The rubric text for one level, so the prompt carries only what it needs."""
        return "\n".join(
            f"- {name}: {d.description} Expected: {d.levels[level]}"
            for name, d in self.dimensions.items()
        )


def load_rubric(path: Path | None = None) -> Rubric:
    path = path or Path(
        os.environ.get(RUBRIC_FILE_ENV, _AGENTS_DIR / "rubrics" / "rubric.yaml")
    )
    return Rubric.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
