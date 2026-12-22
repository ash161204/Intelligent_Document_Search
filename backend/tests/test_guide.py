"""Guided help with a scripted AI, so every path through the graph is tested without a key."""

import json

import pytest

from app import agent, config, llm
from app.agent import Plan, Reply, Verdict
from app.errors import AiBusy

OK = Verdict(supported=True, problem="", better_search="")
BAD = Verdict(supported=False, problem="Not in the passages.", better_search="drain filter")


def reply(message="Straighten the drain hose. Did that help?", kind="step", sources=(1,), quick=("That fixed it", "Still not working")):
    return Reply(kind=kind, message=message, sources=list(sources), quick_replies=list(quick))


class Script:
    """Gives the prepared answers in order and remembers what was asked."""

    blind = False

    def __init__(self, *answers):
        self.answers, self.asked, self.looked = list(answers), [], []

    def ask(self, model, system, user, shape):
        self.asked.append((shape, user))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        assert isinstance(answer, shape), f"expected {shape.__name__} next"
        return answer

    def look(self, images, prompt, wait=True):
        self.looked.append(images)
        if self.blind:
            raise AiBusy()
        return "Part 5 at the bottom right is the service flap."


@pytest.fixture
def script(monkeypatch):
    def install(*answers):
        s = Script(*answers)
        monkeypatch.setattr(config, "LLM_API_KEY", "test")
        monkeypatch.setattr(llm, "ask", s.ask)
        monkeypatch.setattr(llm, "look", s.look)
        return s

    return install


def send(client, path, text):
    response = client.post(path, json={"text": text})
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines()]


def test_full_conversation_is_checked_saved_and_continued(anna, ben, washer, script, query_db):
    s = script(Plan(searches=["water stays in the drum"], needs_picture=False), reply(), OK)
    events = send(anna, f"/manuals/{washer['id']}/chats", "it won't drain")
    assert [e["type"] for e in events[:-1]] == ["progress"] * 4
    first = events[-1]["message"]
    assert first["kind"] == "step" and first["sources"][0]["page"] == 7
    chat = f"/chats/{events[-1]['chat_id']}"

    s = script(Plan(searches=["clean the drain filter"], needs_picture=False), reply("Press Start."), OK)
    send(anna, f"{chat}/messages", "Still not working")
    assert "Helper: Straighten the drain hose" in s.asked[0][1]  # the planner sees what was tried
    assert [m["role"] for m in anna.get(chat).json()["messages"]] == ["user", "assistant"] * 2

    assert ben.get(chat).status_code == 404
    assert ben.post(f"{chat}/messages", json={"text": "hello"}).status_code == 404
    assert ben.post(f"/manuals/{washer['id']}/chats", json={"text": "hello"}).status_code == 404
    anna.delete(f"/manuals/{washer['id']}")
    assert query_db("SELECT count(*) FROM messages") == query_db("SELECT count(*) FROM chats") == [(0,)]


def test_unsupported_draft_is_researched_again_then_refused(anna, washer, script):
    s = script(Plan(searches=["pump"], needs_picture=False), reply("Replace the pump."), BAD, reply("Replace the pump again."), BAD, reply("Replace the pump."), BAD)
    final = send(anna, f"/manuals/{washer['id']}/chats", "it won't drain")[-1]["message"]
    assert final["kind"] == "not_covered" and final["sources"] == [] and "pump" not in final["text"]
    assert "Not in the passages." in s.asked[3][1]  # the writer was told why


def test_corrected_draft_is_accepted(anna, washer, script):
    script(Plan(searches=["pump"], needs_picture=False), reply("Replace the pump."), BAD, reply(), OK)
    assert send(anna, f"/manuals/{washer['id']}/chats", "it won't drain")[-1]["message"]["text"].startswith("Straighten the drain hose")


def test_cleaning_step_first_finds_its_instructions_and_warning(anna, washer, script):
    s = script(Plan(searches=["E20"], needs_picture=False), reply("Unplug it and clean the drain filter.", sources=(9,)), reply("Unplug the machine. Then clean the drain filter."), OK)
    final = send(anna, f"/manuals/{washer['id']}/chats", "E20 on the display")[-1]["message"]
    assert "Your last draft was rejected" in s.asked[2][1] and "let the water cool" in s.asked[2][1]  # the second draft gets page 6
    assert final["text"].startswith("Unplug")


def test_easy_question_uses_one_ai_call(anna, washer, script):
    s = script(reply("Hold Temp and Spin together for three seconds.", "answer", quick=()))
    final = send(anna, f"/manuals/{washer['id']}/chats", "how do temp spin child lock keys work")[-1]["message"]
    assert final["kind"] == "answer" and len(s.asked) == 1


def test_doubtful_easy_answer_takes_the_full_path(anna, washer, script):
    s = script(reply("Hold it for 45 seconds.", "answer"), Plan(searches=["child lock"], needs_picture=False), reply(), OK)
    send(anna, f"/manuals/{washer['id']}/chats", "how do temp spin child lock keys work")
    assert [shape for shape, _ in s.asked] == [Reply, Plan, Reply, Verdict]


def test_picture_questions_look_at_the_page(anna, washer, script):
    s = script(Plan(searches=["parts and controls service flap"], needs_picture=True), reply("It is at the bottom right.", "answer"), OK)
    final = send(anna, f"/manuals/{washer['id']}/chats", "where is the service flap?")[-1]["message"]
    assert s.looked and s.looked[0][0].startswith(b"\xff\xd8")  # a JPEG
    assert final["sources"][0]["heading"] == agent.PICTURE


def test_pictures_are_skipped_when_not_needed_or_busy(anna, washer, script):
    path = f"/manuals/{washer['id']}/chats"
    s = script(Plan(searches=["water stays in the drum"], needs_picture=True), reply(), OK)
    send(anna, path, "it won't drain")
    assert not s.looked  # the planner asked, but nothing in the question is about something visible
    s = script(Plan(searches=["service flap"], needs_picture=True), reply("It is at the bottom right.", "answer"), OK)
    s.blind = True
    assert send(anna, path, "where is the service flap?")[-1]["message"]["kind"] == "answer"


def test_how_to_is_an_answer_without_fix_buttons(anna, washer, script):
    script(reply("Hold Temp and Spin together for three seconds."))
    final = send(anna, f"/manuals/{washer['id']}/chats", "how do temp spin child lock keys work")[-1]["message"]
    assert final["kind"] == "answer" and final["quick_replies"] == []


@pytest.mark.parametrize(("message", "sources", "fine"), [
    ("Wait 2 minutes.", [1], True), ("Wait 20 minutes.", [1], False), ("Wait.", [], False), ("Wait.", [4], False),
])
def test_sources_and_numbers_are_checked_without_ai(message, sources, fine):
    passages = [{"page": 3, "heading": "", "text": "Wait 2 minutes, then open the door."}]
    assert (agent.problem_with(reply(message, sources=sources), passages) == "") is fine


@pytest.mark.parametrize(("message", "fine"), [
    ("Clean the drain filter as described in the manual.", False),
    ("Turn the filter anticlockwise and rinse it.", False),
    ("Unplug the machine, then turn the filter anticlockwise and rinse it.", True),
    ("Run the Drum clean programme.", True),
])
def test_steps_must_be_complete_and_safe(message, fine):
    passages = [{"page": 6, "heading": "Clean the filter", "text": "Switch the machine off and unplug it. Turn the filter anticlockwise."}]
    assert (agent.problem_with(reply(message), passages) == "") is fine


def test_ai_failure_saves_nothing(anna, washer, script, query_db):
    script(AiBusy())
    assert send(anna, f"/manuals/{washer['id']}/chats", "it won't drain")[-1]["type"] == "error"
    assert query_db("SELECT count(*) FROM chats") == [(0,)]


def test_daily_limit_and_no_key(anna, washer, script, monkeypatch):
    path = f"/manuals/{washer['id']}/chats"
    assert anna.post(path, json={"text": "it won't drain"}).status_code == 503  # no key
    assert anna.get("/health").json()["guided_help"] is False
    script(AiBusy(), AiBusy())
    monkeypatch.setattr(config, "AI_TURNS_PER_USER", 1)
    send(anna, path, "it won't drain")
    assert anna.post(path, json={"text": "it won't drain"}).status_code == 429


@pytest.mark.parametrize("out_of_quota", [1, 2])
def test_next_model_steps_in_when_one_is_out_of_quota(monkeypatch, out_of_quota):
    used = []

    def call(model, messages, **options):
        used.append(model)
        if len(used) <= out_of_quota:
            raise AiBusy()
        return '{"searches": ["x"], "needs_picture": false}'

    monkeypatch.setattr(llm, "_call", call)
    assert llm.ask(config.LLM_FAST_MODEL, "s", "u", Plan).searches == ["x"]
    assert used == [config.LLM_FAST_MODEL, config.LLM_MODEL, config.LLM_VISION_MODEL][: out_of_quota + 1]
