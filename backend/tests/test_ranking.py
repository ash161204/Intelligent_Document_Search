from app.search.hybrid import rrf_fuse
from app.search.keyword import KeywordHit, KeywordIndex
from app.search.semantic import SemanticHit, chunk_sentences
from app.search.tokenizer import tokenize


def doc(i, name, content, description="d", category="c"):
    return {"id": i, "name": name, "category": category, "description": description, "content": content}


def test_tokenizer_normalises_and_stems():
    assert tokenize("The Running bears!") == ["run", "bear"]


def test_rare_term_outweighs_common_term():
    idx = KeywordIndex()
    idx.build([doc(1, "a", "common rare"), doc(2, "b", "common"), doc(3, "c", "common")])
    assert idx.idf("rare") > idx.idf("common")
    assert idx.search(tokenize("common rare"))[0].doc_id == 1


def test_title_match_beats_content_match():
    idx = KeywordIndex()
    idx.build([doc(1, "Other", "backup guide"), doc(2, "Backup", "a guide to things")])
    assert idx.search(tokenize("backup"))[0].doc_id == 2


def test_no_match_returns_nothing():
    idx = KeywordIndex()
    idx.build([doc(1, "a", "alpha")])
    assert idx.search(tokenize("omega")) == []


def test_chunking_with_overlap_and_edge_cases():
    assert chunk_sentences("A. B. C. D. E.", 2, 1) == ["A. B.", "B. C.", "C. D.", "D. E."]
    assert chunk_sentences("   ") == []
    assert chunk_sentences("no punctuation") == ["no punctuation"]


def test_rrf_rewards_agreement():
    fused = rrf_fuse([KeywordHit(1, 9.0, ["x"]), KeywordHit(2, 5.0, ["x"])],
                     [SemanticHit(2, 0.9, ""), SemanticHit(3, 0.8, "")], k=60)
    assert [f.doc_id for f in fused][0] == 2
    assert abs(fused[0].score - (1 / 62 + 1 / 61)) < 1e-12
