from app import pdf
from app.search.chunking import Chunk, Line, build_chunks
from app.search.keyword import KeywordIndex
from app.search.pipeline import candidates, fuse, rank_pages
from app.search.tokenizer import tokenize
from evals.metrics import bootstrap_gain, summary
from tests.conftest import SAMPLE


def lines(*items):
    return [Line(text, size) for text, size in items]


BODY = ("The pump removes water from the drum after every wash", 10)


def test_passages_remember_their_heading_even_across_pages():
    chunks = build_chunks([(1, lines(BODY, ("Draining", 14), BODY)), (2, lines(BODY, ("Spinning", 14), BODY))])
    assert [(c.page, c.heading) for c in chunks] == [(1, ""), (1, "Draining"), (2, "Draining"), (2, "Spinning")]


def test_long_sections_overlap_and_lose_no_words():
    words = [f"word{i}" for i in range(100)]
    chunks = build_chunks([(1, lines((" ".join(words), 10)))], max_words=40, overlap_words=10)
    assert [len(c.text.split()) for c in chunks] == [40, 40, 40]
    assert chunks[0].text.split()[-10:] == chunks[1].text.split()[:10]
    assert set(" ".join(c.text for c in chunks).split()) == set(words)


def test_page_with_only_a_heading_can_still_be_found():
    chunks = build_chunks([(1, lines(BODY)), (2, lines(("Warranty", 20)))])
    assert chunks[-1] == Chunk(2, "", "Warranty")


def test_page_numbers_and_drawing_labels_are_not_passages():
    drawing = lines(("7", 9), ("Front view", 14), ("1", 9), ("2", 9), ("8", 9))
    assert build_chunks([(1, lines(BODY, ("Smells", 14), BODY)), (2, lines(("7", 9)))])[-1].page == 1
    assert build_chunks([(1, lines(BODY)), (2, drawing)])[1:] == [Chunk(2, "", "Front view")]


def test_contractions_stay_whole():
    assert "t" not in tokenize("it won't drain, the door doesn\u2019t open")
    assert tokenize("won't") == tokenize("won\u2019t")


def test_empty_manual_has_no_passages():
    assert build_chunks([(1, []), (2, [])]) == []


def test_keyword_ranking():
    index = KeywordIndex(["clean the drain filter", "the drum turns", "filter filter coffee machine drain drain hose"])
    assert index.search(tokenize("drain hose"), 5)[0] == 2
    assert index.search(tokenize("unrelated"), 5) == []
    assert KeywordIndex([]).search(["x"], 5) == []


def test_fusion_rewards_agreement():
    assert fuse([[1, 2, 3], [2, 4, 1]], [1.0, 1.0])[0] in (1, 2)
    assert fuse([[1, 2], [2, 3]], [1.0, 1.0])[0] == 2
    assert fuse([[], []], [1.0, 1.0]) == []


def test_each_page_appears_once_with_its_best_passage():
    chunks = [Chunk(1, "", "a"), Chunk(1, "", "b"), Chunk(2, "", "c")]
    order = candidates("b", KeywordIndex([c.text for c in chunks]), [0, 1, 2])
    hits = rank_pages("b", chunks, order, lambda q, texts: [{"a": 0.0, "b": 5.0, "c": 1.0}[t] for t in texts], 5)
    assert [(h.page, h.position) for h in hits] == [(1, 1), (2, 2)]
    assert (hits[0].match, hits[1].match) == ("strong", "possible")
    assert rank_pages("b", chunks, order, lambda q, texts: [-9.0] * len(texts), 5)[0].match == "weak"


def test_pdf_reading_keeps_lines_and_heading_sizes():
    pages = pdf.read_pages(SAMPLE)
    assert [n for n, _ in pages] == list(range(1, 9))
    page7 = {line.text: line.size for line in pages[6][1]}
    assert page7["Troubleshooting"] > page7["Water stays in the drum"] > page7["If water is still in the drum, the pump may be faulty. Call a technician."]
    headings = {c.heading for c in build_chunks(pages)}
    # A page title directly above a section title is kept with it, because it adds context.
    assert {"Installation Remove the transport bolts", "The door does not open", "Reset after an error"} <= headings


def test_text_cleaning_removes_what_postgres_rejects():
    assert pdf.clean("a\x00b\ud800 \u00e9\n c") == "a b \u00e9 c"


def test_metrics():
    ranks = {"m_1": 1, "m_2": 4, "m_3": None, "m_4": 8}
    assert summary(ranks) == {"recall@1": 0.25, "recall@3": 0.25, "recall@5": 0.5, "mrr@10": 0.3438}
    gain, low, high = bootstrap_gain({"a_1": None, "b_1": 1}, {"a_1": 1, "b_1": 1}, rounds=200)
    assert gain == 0.5 and low <= gain <= high
