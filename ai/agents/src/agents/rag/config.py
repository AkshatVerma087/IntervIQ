import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ConfigDict


RAG_FILE_ENV = "AGENTS_RAG_FILE"
_DEFAULT_RAG_FILE = Path(__file__).resolve.parents[3] / "rag.yaml"



class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

class FileLimits(_Config):
    max_file_bytes: int = Field(gt=0)
    max_files: int = Field(gt=0)
    skip_dirs: frozenset[str]

class RagConfig(_Config):
    files: FileLimits


def load_rag_config(path: Path | None = None) -> RagConfig:
    path = path or Path(os.environ.get(RAG_FILE_ENV, _DEFAULT_RAG_FILE))
    return RagConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))