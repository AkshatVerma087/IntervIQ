from agents.rag.retrieval.retriever import fuse


def test_fuse_rewards_ids_found_by_both_searches():
    fused = fuse([[1, 2, 3], [3, 4]], k=60)
    assert [id_ for id_, _ in fused] == [3, 1, 2, 4]
