"""Errors raised by the RAG module (D61). Messages never contain repo content."""


class RagError(Exception):
    """Base class: catch this to handle any RAG failure."""


class RepoTooLargeError(RagError):
    """The repo has more files to index than max_files."""


class EmbedError(RagError):
    """The gateway's /embed call failed or returned the wrong number of vectors."""
