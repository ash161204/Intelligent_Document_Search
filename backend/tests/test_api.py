DOC = {"name": "Test Guide", "category": "Engineering", "description": "A test document.", "content": "Testing kittens."}


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_create_read_update_delete(client):
    r = client.post("/documents", json=DOC)
    assert r.status_code == 201
    doc = r.json()
    assert doc["created_at"] == doc["updated_at"]

    assert client.get(f"/documents/{doc['id']}").json()["name"] == "Test Guide"

    r = client.patch(f"/documents/{doc['id']}", json={"description": "Changed."})
    assert r.status_code == 200 and r.json()["description"] == "Changed." and r.json()["name"] == "Test Guide"

    assert client.delete(f"/documents/{doc['id']}").status_code == 204
    assert client.get(f"/documents/{doc['id']}").status_code == 404


def test_duplicate_name_is_409_case_insensitive(client):
    client.post("/documents", json=DOC)
    r = client.post("/documents", json={**DOC, "name": "TEST GUIDE"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_document"


def test_validation_errors(client):
    assert client.post("/documents", json={k: v for k, v in DOC.items() if k != "content"}).status_code == 422
    assert client.post("/documents", json={**DOC, "name": "   "}).status_code == 422
    assert client.post("/documents", json={**DOC, "extra": 1}).status_code == 422
    assert client.patch("/documents/1", json={"name": None}).status_code == 422


def test_unknown_and_invalid_ids(client):
    r = client.get("/documents/999")
    assert r.status_code == 404 and r.json()["error"]["code"] == "document_not_found"
    assert client.get("/documents/abc").status_code == 422
    assert client.delete("/documents/999").status_code == 404


def test_search_query_validation(client):
    for q in ["", "   ", "a"]:
        assert client.get("/documents/search", params={"q": q}).status_code == 400
    assert client.get("/documents/search").status_code == 400
    assert client.get("/documents/search", params={"q": "leave", "mode": "nope"}).status_code == 422
    assert client.post("/query", json={"query": " "}).status_code == 400


def test_search_ranks_and_explains(seeded):
    r = seeded.get("/documents/search", params={"q": "vacation leave"})
    assert r.status_code == 200
    body = r.json()
    assert body["results"][0]["name"] == "Employee Leave Policy"
    scores = [x["score"] for x in body["results"]]
    assert scores == sorted(scores, reverse=True)
    assert body["results"][0]["matched_terms"] == ["vacation", "leave"]


def test_no_meaningful_result(seeded):
    for q in ["quantum physics", "football world cup schedule"]:
        body = seeded.get("/documents/search", params={"q": q}).json()
        assert body["total"] == 0 and body["message"]


def test_stopword_only_query(seeded):
    body = seeded.get("/documents/search", params={"q": "how is the"}).json()
    assert body["results"] == [] and "common words" in body["message"]


def test_natural_language_query(seeded):
    r = seeded.post("/query", json={"query": "Where can I find information about database design?"})
    body = r.json()
    assert body["interpreted_query"]["keywords"] == ["database", "design"]
    top = body["results"][0]
    assert top["name"] == "Database Design Guidelines" and top["match_quality"] == "strong" and top["reason"]


def test_index_refreshes_after_writes(seeded):
    doc = seeded.post("/documents", json={**DOC, "content": "zebracorn handbook"}).json()
    assert seeded.get("/documents/search", params={"q": "zebracorn"}).json()["results"][0]["id"] == doc["id"]
    seeded.delete(f"/documents/{doc['id']}")
    assert seeded.get("/documents/search", params={"q": "zebracorn"}).json()["total"] == 0
