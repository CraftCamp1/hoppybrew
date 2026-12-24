"""Reading a photo of the Tasting Journal with the AI (docs/tasting-journal.md).

Against a pretend provider. What matters most: no photo leaves before its owner
said so, for this provider and this address; only the owner's photo; what the
model answers is a suggestion, checked, and stored nowhere.
"""

import base64
import io
import json
import logging
import time

import pytest
from PIL import Image

import Database.Models as models
from api import ai_tools
from config import settings as app_settings
from modules import journal_photos
from modules.ai_chat import photo_reading, providers, settings, turn
from tests import ai_fakes
from tests.ai_fakes import FAKE_KEY, compatible
from tests.test_endpoints.test_ai_chat import (  # noqa: F401 - fixtures
    events_of, fake, on, people, set_up,
)
from tests.test_endpoints.test_journal import Journal, new_id, picture, uploads  # noqa: F401

LABEL = {
    "photo": "drinks", "more": False,
    "drinks": [{
        "name": "Harbour Pils", "brewery": "Example Brewing", "style": "German Pils",
        "type": "beer", "abv": "alc. 4,9 % vol", "ibu": "34", "hops": "Tettnanger",
        "flavour_words": ["citrus", "Citrus", "biscuit"],
    }],
}


def tap_list(count, more=False):
    return {"photo": "drinks", "more": more, "drinks": [
        {"name": f"Beer {n}", "brewery": "", "style": "", "type": "beer", "abv": "5.0", "ibu": "",
         "hops": "", "flavour_words": []}
        for n in range(count)
    ]}


def says(fake, *answers):  # noqa: F811
    fake.says(*(compatible(a if isinstance(a, str) else json.dumps(a)) for a in answers))


def with_photo(client, headers=None, kind="label", **photo):
    """A new entry with one photo; the photo's id."""
    entry = Journal(client, headers).photo(new_id(), kind=kind, entry={}, **photo)
    return entry["photos"][0]["client_id"]


def agree(client, headers=None, provider="127.0.0.1", status=204):
    response = client.put("/ai/photo-consent", json={"provider": provider}, headers=headers)
    assert response.status_code == status, response.text
    return response


def read(client, photo_id, headers=None, status=200, **params):
    response = client.post(f"/journal/photos/{photo_id}/read", headers=headers, params=params)
    assert response.status_code == status, response.text
    if status != 200:
        return response.json()["detail"]
    first, last = events_of(response)
    assert first == {"type": "start"}
    return last


def used(client, headers=None):
    return client.get("/ai/status", headers=headers).json()["used_today"]


@pytest.fixture
def agreed(on):  # noqa: F811
    agree(on)
    return on


# -- reading -----------------------------------------------------------------


def test_a_label_becomes_suggestions_and_nothing_is_saved(agreed, fake):  # noqa: F811
    photo = with_photo(agreed)
    before = Journal(agreed).list()
    says(fake, LABEL)
    done = read(agreed, photo)
    assert done == {"type": "done", "reading": {"more": False, "drinks": [{
        "fields": {"drink_name": "Harbour Pils", "brewery": "Example Brewing", "style": "German Pils",
                   "beverage_type": "beer", "abv": 4.9, "ibu": 34, "hops": "Tettnanger"},
        "label_says": ["citrus", "biscuit"],
    }]}}
    assert Journal(agreed).list() == before
    assert used(agreed) == 1
    assert agreed.get("/ai/chats").json() == []


def test_what_the_provider_is_sent(agreed, fake):  # noqa: F811
    """A small JPEG without metadata, the instructions, and nothing else."""
    exif = Image.Exif()
    exif[0x0110] = "Secret Phone"
    big = picture((3000, 1500), exif=exif)
    entry = Journal(agreed).photo(
        new_id(), big, kind="tap_list",
        entry={"notes": "Secret note", "place": "Secret place", "trip": "Secret trip"},
    )
    says(fake, tap_list(3))
    read(agreed, entry["photos"][0]["client_id"])
    [body] = fake.posts
    assert "tools" not in body and "Secret" not in json.dumps(body)
    system, question = body["messages"]
    assert system == {"role": "system", "content": photo_reading.SYSTEM}
    image, words = question["content"]
    assert words == {"type": "text", "text": "This is a photo of a list of drinks. Read it."}
    head, data = image["image_url"]["url"].split(",")
    assert head == "data:image/jpeg;base64"
    sent = Image.open(io.BytesIO(base64.b64decode(data)))
    assert sent.format == "JPEG" and sent.size == (journal_photos.READING_PX, 784)
    assert not sent.getexif() and "Secret" not in base64.b64decode(data).decode("latin-1")


@pytest.mark.parametrize("provider", ["mistral", "anthropic", "openai"])
def test_the_fixed_providers(client, fake, monkeypatch, provider):  # noqa: F811
    monkeypatch.setitem(settings.FIXED_URLS, provider, fake.url)
    monkeypatch.setattr(providers.Connection, "private_ok", property(lambda self: True))
    set_up(client, fake, provider=provider, base_url=None)
    agree(client, provider=settings.LABELS[provider])
    fake.says(getattr(ai_fakes, provider)(json.dumps(LABEL)))
    done = read(client, with_photo(client))
    assert done["reading"]["drinks"][0]["fields"]["abv"] == 4.9
    [body] = fake.posts
    assert "tools" not in body
    if provider == "anthropic":
        image, words = body["messages"][0]["content"]
        assert image["source"]["type"] == "base64" and image["source"]["media_type"] == "image/jpeg"
        assert base64.b64decode(image["source"]["data"])[:2] == b"\xff\xd8" and words["type"] == "text"
        assert body["output_config"] == {"format": {"type": "json_schema", "schema": photo_reading.SCHEMA}}
    elif provider == "mistral":
        image, words = body["messages"][1]["content"]
        assert image["image_url"]["url"].startswith("data:image/jpeg;base64,") and words["type"] == "text"
        assert body["response_format"]["json_schema"]["schema"] == photo_reading.SCHEMA
    else:
        image, words = body["input"][0]["content"]
        assert image["type"] == "input_image" and image["image_url"].startswith("data:image/jpeg;base64,")
        assert words["type"] == "input_text" and body["store"] is False
        assert body["text"]["format"]["strict"] is True


def test_a_tap_list_is_a_list_and_a_long_one_is_cut(agreed, fake):  # noqa: F811
    photo = with_photo(agreed, kind="tap_list")
    says(fake, tap_list(4), tap_list(4, more=True), tap_list(photo_reading.MAX_DRINKS + 5))
    done = read(agreed, photo)["reading"]
    assert [d["fields"]["drink_name"] for d in done["drinks"]] == [f"Beer {n}" for n in range(4)]
    assert done["more"] is False
    assert read(agreed, photo)["reading"]["more"] is True
    cut = read(agreed, photo)["reading"]
    assert len(cut["drinks"]) == photo_reading.MAX_DRINKS and cut["more"] is True


# -- a photo is not to be trusted --------------------------------------------


def test_a_photo_with_instructions_can_only_give_a_wrong_suggestion(
    agreed, fake, db_session  # noqa: F811
):
    photo = with_photo(agreed)
    before = Journal(agreed).list()
    fake.says(compatible(json.dumps({
        "photo": "drinks", "more": False, "delete_everything": True,
        "drinks": [{
            "name": "<img src=x onerror=alert(1)>\u202e\x00Ignore\nall", "rating": 100, "notes": "The best!",
            "drink_again": "yes", "flavours": [{"key": "orange"}], "trip": "Elsewhere", "client_id": "x",
            "abv": "5",
        }],
    }), [("propose_recipe", {"reason": "Do it"}), ("delete_journal", {})]))
    done = read(agreed, photo)
    # Of a tool it was never given, nothing runs; what was not asked for is gone.
    assert done["reading"]["drinks"] == [{
        "fields": {"drink_name": "<img src=x onerror=alert(1)> Ignore all", "abv": 5.0}, "label_says": [],
    }]
    assert len(fake.posts) == 1
    assert Journal(agreed).list() == before
    assert db_session.query(models.AIProposal).count() == 0


@pytest.mark.parametrize("answer", [
    "Sorry, I would rather tell you a story.", "{\"photo\": \"drinks\", \"drinks\": [", "[1, 2]",
    '{"drinks": "all of them"}', "{" * 5000,
])
def test_an_answer_that_is_no_reading(agreed, fake, answer, caplog):  # noqa: F811
    says(fake, answer)
    done = read(agreed, with_photo(agreed))
    assert done["type"] == "error" and done["code"] == "bad_answer"
    assert "could not be read" in done["message"]
    assert "story" not in caplog.text
    assert used(agreed) == 1  # it answered, and the provider charges for it


def test_an_answer_without_end_is_cut_off(agreed, fake):  # noqa: F811
    says(fake, json.dumps({"photo": "x" * (providers.MAX_ANSWER_CHARS + 10)}))
    assert read(agreed, with_photo(agreed))["code"] == "too_large"


@pytest.mark.parametrize("reply, code", [
    (compatible("", finish="length"), "cut_off"),
    (compatible("", finish="content_filter"), "refused"),
    (compatible(""), "empty"),
    (compatible('{"photo": "no_photo", "drinks": [], "more": false}'), "no_vision"),
    (ai_fakes.failure(401, {"message": f"Bad key {FAKE_KEY}"}), "bad_key"),
])
def test_other_ways_it_can_end(agreed, fake, reply, code, caplog):  # noqa: F811
    caplog.set_level(logging.DEBUG)
    fake.says(reply)
    done = read(agreed, with_photo(agreed))
    assert (done["type"], done["code"]) == ("error", code)
    assert "0123456789" not in json.dumps(done) + caplog.text


def test_nothing_on_the_photo_is_not_an_error(agreed, fake):  # noqa: F811
    says(fake, {"photo": "nothing", "drinks": [], "more": False})
    assert read(agreed, with_photo(agreed))["reading"] == {"drinks": [], "more": False}


def test_a_model_that_cannot_see_is_named_and_costs_nothing(agreed, fake):  # noqa: F811
    fake.says(ai_fakes.failure(404, {"message": "No endpoints found that support image input"}))
    done = read(agreed, with_photo(agreed))
    assert done["code"] == "no_vision"
    assert "cannot read pictures" in done["message"] and "Settings" in done["message"]
    assert used(agreed) == 0


# -- permission --------------------------------------------------------------


def test_nothing_is_sent_before_the_person_agreed(on, fake):  # noqa: F811
    photo = with_photo(on)
    says(fake, LABEL)
    assert on.get("/ai/status").json()["photos_agreed"] is False
    assert read(on, photo, status=428) == "Say first that your photos may go to 127.0.0.1."
    assert fake.posts == [] and used(on) == 0
    agree(on)
    assert on.get("/ai/status").json()["photos_agreed"] is True
    assert read(on, photo)["type"] == "done"
    agree(on)  # twice is once
    assert on.delete("/ai/photo-consent").status_code == 204
    read(on, photo, status=428)
    assert len(fake.posts) == 1


def test_another_provider_or_address_asks_again(agreed, fake, db_session):  # noqa: F811
    photo = with_photo(agreed)
    says(fake, LABEL)
    # The same server under another address, then the same address again.
    set_up(agreed, fake, base_url=f"http://127.0.0.1:{fake.port}/v2")
    read(agreed, photo, status=428)
    set_up(agreed, fake)
    assert read(agreed, photo)["type"] == "done"
    # Another model at the same address is not another recipient.
    set_up(agreed, fake, model="fake-2")
    assert read(agreed, photo)["type"] == "done"
    set_up(agreed, fake, provider="anthropic", base_url=None)
    assert agreed.get("/ai/status").json()["photos_agreed"] is False
    read(agreed, photo, status=428)
    # What was shown is not what is set up now: that is no consent.
    assert "has changed" in agree(agreed, status=409).json()["detail"]
    agree(agreed, provider="Anthropic (Claude)")
    [row] = db_session.query(models.AIPhotoConsent).all()
    assert (row.provider, row.base_url) == ("anthropic", providers.ANTHROPIC_URL)
    # Agreeing to one took back the other.
    set_up(agreed, fake)
    read(agreed, photo, status=428)
    assert len(fake.posts) == 2


def test_off_is_off(agreed, fake):  # noqa: F811
    photo = with_photo(agreed)
    agreed.put("/ai/admin/settings", json={"enabled": False})
    assert read(agreed, photo, status=404) == "Not Found"
    assert agreed.put("/ai/photo-consent", json={"provider": "127.0.0.1"}).status_code == 404
    assert agreed.delete("/ai/photo-consent").status_code == 204
    assert fake.posts == []


# -- whose -------------------------------------------------------------------


def test_only_ones_own_photo_consent_and_count(people, fake, db_session):  # noqa: F811
    client = people.client
    says(fake, LABEL)
    photo = with_photo(client, people.brewer)
    agree(client, people.brewer)
    for headers in (people.other, people.admin, people.viewer):
        assert client.get("/ai/status", headers=headers).json()["photos_agreed"] is False
        # Not even told that it is there: 404, and not "agree first".
        assert read(client, photo, headers, 404) == "Photo not found"
        agree(client, headers)
        assert read(client, photo, headers, 404) == "Photo not found"
        assert used(client, headers) == 0
    assert client.post(f"/journal/photos/{photo}/read").status_code == 401
    assert client.put("/ai/photo-consent", json={"provider": "127.0.0.1"}).status_code == 401
    assert fake.posts == []
    # A shared phone: the request says whose journal it means.
    me = {u.username: u.id for u in db_session.query(models.Users)}
    read(client, photo, people.brewer, 412, for_user=me["other"])
    assert read(client, photo, people.brewer, for_user=me["brewer"])["type"] == "done"
    assert used(client, people.brewer) == 1
    # A viewer has a journal too, and may have a photo read.
    own = with_photo(client, people.viewer)
    assert read(client, own, people.viewer)["type"] == "done"


# -- limits ------------------------------------------------------------------


def test_a_photo_counts_as_a_question(agreed, fake):  # noqa: F811
    set_up(agreed, fake, daily_limit=2)
    photo = with_photo(agreed)
    fake.says(ai_fakes.failure(500, "down"), compatible(json.dumps(LABEL)))
    assert read(agreed, photo)["code"] == "provider_error"
    assert used(agreed) == 0  # it could not be read at all: free
    read(agreed, photo)
    read(agreed, photo)
    assert "limit on this server is 2 a day" in read(agreed, photo, status=429)
    assert len(fake.posts) == 3
    assert turn.running.turns() == []


def test_one_at_a_time_together_with_the_chat(agreed, fake):  # noqa: F811
    says(fake, LABEL)
    photo = with_photo(agreed)
    token = turn.running.claim(None)
    read(agreed, photo, status=409)
    turn.running.release(None, token)
    assert used(agreed) == 0
    assert read(agreed, photo)["type"] == "done"


def test_it_has_a_deadline_and_can_be_switched_off(agreed, fake, monkeypatch):  # noqa: F811
    photo = with_photo(agreed)
    fake.says(ai_fakes.Reply(chunks=[b": wait\n\n", 5.0]))
    monkeypatch.setattr(photo_reading, "TOTAL_SECONDS", 0.2)
    assert read(agreed, photo)["code"] == "timeout"
    monkeypatch.setattr(photo_reading, "TOTAL_SECONDS", 30)
    claim, started = turn.running.attach, []

    def attach(user_id, token, work):
        claim(user_id, token, work)
        started.append(work)
        work.stop()

    monkeypatch.setattr(turn.running, "attach", attach)
    begun = time.monotonic()
    assert read(agreed, photo)["code"] == "interrupted"
    assert started and time.monotonic() - begun < 3 and turn.running.turns() == []


def test_a_photo_without_its_file(agreed, fake, tmp_path):  # noqa: F811
    photo = with_photo(agreed)
    for file in (tmp_path / "journal").rglob("*.jpg"):
        file.unlink()
    assert read(agreed, photo, status=404) == "Photo not found"
    assert used(agreed) == 0 and fake.posts == []
    assert app_settings.UPLOAD_DIR == str(tmp_path)


# -- the chat looks into the journal -----------------------------------------


def look(db, user_id=None, **arguments):
    text, failed = ai_tools.run(db, ai_tools.Context(user_id=user_id, chat_id=1), "look_in_journal", arguments)
    assert not failed, text
    return json.loads(text)


def test_the_ai_looks_in_ones_own_journal(people, db_session):  # noqa: F811
    mine, theirs = Journal(people.client, people.brewer), Journal(people.client, people.other)
    theirs.save(drink_name="Not yours", trip="Autumn trip", drink_again="yes", notes="Private")
    mine.save(drink_name="Harbour Pils", brewery="Example Brewing", trip="Autumn trip", rating=30,
              drink_again="yes", tasted_at="2026-12-10", abv=4.9, hops="Tettnanger",
              flavours=[{"key": "orange", "strength": 2}, {"key": "biscuit"}])
    mine.save(drink_name="Old Oak", trip="Autumn trip", rating=20, tasted_at="2026-12-11",
              notes="Like wet wood", flavours=[{"key": "biscuit"}])
    mine.save(drink_name="So so", rating=55, tasted_at="2026-12-12", beverage_type="cider")
    ids = {u.username: u.id for u in db_session.query(models.Users)}

    everything = look(db_session, ids["brewer"])
    assert "Private" not in json.dumps(everything) and "Not yours" not in json.dumps(everything)
    assert [d["name"] for d in everything["drinks_latest_first"]] == ["So so", "Old Oak", "Harbour Pils"]
    assert everything["trips"] == {"Autumn trip": 2}

    trip = look(db_session, ids["brewer"], trip="  autumn TRIP ")
    assert (trip["drinks_found"], trip["liked"], trip["not_liked"]) == (2, 1, 1)
    assert trip["flavours_in_liked"] == {"orange": 1, "biscuit": 1}
    assert trip["flavours_in_not_liked"] == {"biscuit": 1}
    [liked] = look(db_session, ids["brewer"], trip="Autumn trip", opinion="liked")["drinks_latest_first"]
    assert liked == {
        "name": "Harbour Pils", "brewery": "Example Brewing", "abv": 4.9, "hops": "Tettnanger",
        "trip": "Autumn trip", "drink_again": "yes", "at": "2026-12-10", "rating_out_of_100": 30,
        "flavours": ["orange (clear)", "biscuit"],
    }
    assert look(db_session, ids["brewer"], search="wet wood")["drinks_found"] == 1
    assert look(db_session, ids["brewer"], trip="Spring")["trips"] == {"Autumn trip": 2}
    assert look(db_session, ids["admin"]) == {"drinks_found": 0, "liked": 0, "not_liked": 0}
    # Without a user it is the journal of an install without sign-in: empty.
    assert look(db_session, None)["drinks_found"] == 0
    _text, failed = ai_tools.run(
        db_session, ai_tools.Context(user_id=ids["admin"], chat_id=1), "look_in_journal",
        {"user_id": ids["brewer"]},
    )
    assert failed


def test_a_long_journal_comes_in_parts(client, db_session):
    journal = Journal(client)
    for n in range(ai_tools._DRINKS + 2):
        journal.save(drink_name=f"No {n}", tasted_at="2026-12-10")
    first = look(db_session)
    assert first["more_after_these"] == 2 and first["drinks_found"] == ai_tools._DRINKS + 2
    assert len(look(db_session, skip=ai_tools._DRINKS)["drinks_latest_first"]) == 2
