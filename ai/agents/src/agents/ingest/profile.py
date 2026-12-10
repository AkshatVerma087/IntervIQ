"""Repo profile shapes. RepoProfile matches the repo_profiles columns (project.md)."""

from pydantic import BaseModel


class KeyFile(BaseModel):
    path: str
    why: str


class ModuleNotes(BaseModel):
    """What the map step returns for one module."""

    purpose: str
    patterns: list[str]
    risks: list[str]
    key_files: list[KeyFile]


class Component(BaseModel):
    name: str
    responsibility: str


class Architecture(BaseModel):
    style: str
    components: list[Component]
    data_flow: str


class Risk(BaseModel):
    title: str
    detail: str
    files: list[str]


class ProfileDraft(BaseModel):
    """What the reduce step returns; the rest of the profile is counted, not asked."""

    summary: str
    architecture: Architecture
    patterns: list[str]
    risks: list[Risk]
    key_files: list[KeyFile]


class Module(BaseModel):
    name: str
    file_count: int
    purpose: str


class RepoProfile(BaseModel):
    summary: str
    languages: dict[str, int]  # files per language
    architecture: Architecture
    modules: list[Module]
    patterns: list[str]
    risks: list[Risk]
    key_files: list[KeyFile]
    file_count: int
    chunk_count: int
