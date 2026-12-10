"""RAG module, one subpackage per stage (D67).

loading → chunking → embedding → storage, run in order by ingestion;
retrieval searches what storage holds. config.py and errors.py are shared.
"""
