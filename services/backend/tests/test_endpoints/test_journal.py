"""The Tasting Journal (``0106``): ``/journal``.

- an entry needs a photo, a name or a comment, and nothing else;
- **private**: another account, an admin included, finds nothing;
- **it may arrive twice, or half**, and is still stored once and whole;
- nothing of a photo is kept but its pixels.
"""

import csv
import io
import json
import os
import time
import uuid
import zipfile

import pytest
from PIL import Image, ImageCms
from PIL.PngImagePlugin import PngInfo
from sqlalchemy import text

import Database.Models as models
from auth import create_access_token, get_password_hash
from config import settings
from modules import journal_photos, journal_service
from seeds import demo


@pytest.fixture(autouse=True)
def uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(journal_photos, "_swept_at", time.monotonic())
    return tmp_path


def new_id() -> str:
    return str(uuid.uuid4())


def picture(size=(60, 40), fmt="JPEG", colour="red", **save) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format=fmt, **save)
    return out.getvalue()


class Journal:
    def __init__(self, client, headers=None):
        self.client, self.headers = client, headers or {}

    def call(self, method, path, status, **kwargs):
        response = self.client.request(
            method, f"/journal{path}", headers=self.headers, **kwargs
        )
        assert response.status_code == status, response.text
        return response

    def save(self, status=200, id=None, **fields):
        return self.call("PUT", f"/entries/{id or new_id()}", status, json=fields).json()

    def change(self, entry, status=200, **fields):
        return self.call("PATCH", f"/entries/{entry['client_id']}", status, json=fields).json()

    def photo(self, entry_id, data=None, status=200, id=None, kind=None, entry=None, name="p.jpg"):
        form = {} if kind is None else {"kind": kind}
        if entry is not None:
            form["entry"] = entry if isinstance(entry, str) else json.dumps(entry)
        return self.call(
            "PUT", f"/entries/{entry_id}/photos/{id or new_id()}", status,
            files={"file": (name, picture() if data is None else data, "image/jpeg")}, data=form,
        ).json()

    def list(self, **params):
        return self.call("GET", "/entries", 200, params=params).json()

    def names(self, **params):
        return [entry["drink_name"] for entry in self.list(**params)]


@pytest.fixture
def journal(client):
    return Journal(client)


def files(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


# -- entries -----------------------------------------------------------------


def test_what_is_saved_comes_back(journal):
    sent = {
        "tasted_at": "2026-12-12T19:30:00+01:00",
        "rating": 72,
        "notes": "Clean and dry.",
        "flavours": [{"key": "orange", "strength": 2}],
        "beverage_type": "beer",
        "drink_name": "  Harbour   Pils ",
        "brewery": "Example Brewing",
        "style": "German Pils",
        "abv": 4.9,
        "ibu": 34,
        "hops": "Tettnanger",
        "place": "Taproom",
        "trip": "Autumn trip",
        "drink_again": "yes",
    }
    entry_id = new_id()
    saved = journal.save(id=entry_id, **sent)
    assert saved["client_id"] == entry_id and saved["photos"] == []
    for key, value in {
        **sent, "tasted_at": "2026-12-12T18:30:00Z", "drink_name": "Harbour Pils"
    }.items():
        assert saved[key] == value, key
    assert journal.list() == [saved]


def test_only_a_name_a_comment_or_a_photo_is_needed(journal):
    assert journal.save(drink_name="Pils")["tasted_at"] is not None
    assert journal.save(notes="Nice")["drink_name"] is None
    assert len(journal.photo(new_id(), entry={})["photos"]) == 1
    for says_nothing in ({}, {"rating": 80}, {"brewery": "B", "notes": "  "}, {"drink_name": " "}):
        refused = journal.save(422, **says_nothing)
        assert refused["detail"] == "An entry needs a photo, a name or a comment."
    assert len(journal.list()) == 3


@pytest.mark.parametrize("bad", [
    {"beverage_type": "wine"}, {"drink_again": "perhaps"}, {"abv": 101}, {"abv": -1},
    {"ibu": -1}, {"rating": 0}, {"abv": True}, {"abv": "nan"}, {"colour": "gold"},
    {"drink_name": "x" * 201}, {"notes": "x" * 10_001},
    {"flavours": [{"key": "no-such-flavour"}]}, {"tasted_at": "2199-01-01"},
])
def test_what_cannot_be_right_is_refused(journal, bad):
    journal.save(422, **{"drink_name": "Pils", **bad})
    assert journal.list() == []


def test_pasted_text_with_a_nul_is_stored_without_it(journal):
    saved = journal.save(drink_name="Pi\x00ls", notes="a\x00b\nc")
    assert (saved["drink_name"], saved["notes"]) == ("Pils", "ab\nc")


def test_saving_twice_is_one_entry_and_unsent_keys_stay(journal):
    entry_id = new_id()
    journal.save(id=entry_id, drink_name="Pils", rating=60, place="Bar")
    again = journal.save(id=entry_id, drink_name="Pils", rating=65)
    assert (again["rating"], again["place"]) == (65, "Bar")
    assert journal.change(again, place=None)["place"] is None
    assert len(journal.list()) == 1
    assert journal.change(again, 422, drink_name=None)["detail"].startswith("An entry needs")


def test_a_change_to_a_deleted_entry_does_not_bring_it_back(journal):
    entry = journal.save(drink_name="Pils")
    for _ in range(2):
        journal.call("DELETE", f"/entries/{entry['client_id']}", 204)
    journal.change(entry, 404, rating=50)
    assert journal.list() == []


def test_the_latest_is_first_and_a_trip_can_be_asked_for(journal):
    journal.save(drink_name="old", tasted_at="2026-11-01", trip="A")
    journal.save(drink_name="no date", tasted_at=None, trip="A")
    journal.save(drink_name="new", tasted_at="2026-12-01", trip="B")
    assert journal.names() == ["new", "old", "no date"]
    assert journal.names(trip="A") == ["old", "no date"]
    page = journal.call("GET", "/entries?skip=1&limit=1", 200)
    assert page.headers["X-Total-Count"] == "3" and page.json()[0]["drink_name"] == "old"


def test_an_id_that_is_not_a_uuid_is_refused(journal):
    journal.call("PUT", "/entries/12", 422, json={"drink_name": "x"})
    journal.call("GET", "/photos/..%2F..%2Fetc/thumb", 404)
    journal.call("GET", "/photos/12/thumb", 422)


def test_one_unreadable_row_does_not_take_the_list_down(journal, db_session):
    entry = journal.save(drink_name="Pils")
    db_session.execute(text("UPDATE tastings SET flavours = :f"), {"f": '{"odd": [1]}'})
    db_session.commit()
    assert journal.list()[0]["client_id"] == entry["client_id"]


def test_a_batch_s_tastings_and_the_journal_do_not_meet(client, db_session, journal):
    from tests.test_endpoints.test_batch_taste import create_batch

    batch = create_batch(client, db_session, status="conditioning")
    client.post(f"/batches/{batch['id']}/tastings", json={"notes": "of the batch"})
    journal.save(notes="of the journal")
    assert [t["notes"] for t in client.get(f"/batches/{batch['id']}/tastings").json()] == ["of the batch"]
    assert [t["notes"] for t in journal.list()] == ["of the journal"]


def test_a_journal_has_a_limit(journal, monkeypatch):
    monkeypatch.setattr(journal_service, "MAX_ENTRIES", 1)
    entry = journal.save(drink_name="one")
    assert "at most 1 entries" in journal.save(409, drink_name="two")["detail"]
    journal.change(entry, rating=50)


# -- photos ------------------------------------------------------------------


def test_a_photo_makes_its_entry_in_one_step(journal, uploads):
    entry_id, photo_id = new_id(), new_id()
    saved = journal.photo(
        entry_id, picture((3000, 1500)), id=photo_id, kind="label",
        entry={"drink_name": "Pils", "trip": "T"},
    )
    assert (saved["drink_name"], saved["trip"]) == ("Pils", "T")
    [photo] = saved["photos"]
    assert (photo["client_id"], photo["kind"]) == (photo_id, "label")
    assert (photo["width"], photo["height"]) == (2000, 1000)
    assert "file" not in photo
    names = files(uploads)
    assert len(names) == 2 and all(n.startswith("journal/none/") for n in names)
    assert photo["size_bytes"] == sum((uploads / n).stat().st_size for n in names)

    for size, edge in (("picture", 2000), ("thumb", 400)):
        shown = journal.call("GET", f"/photos/{photo_id}/{size}", 200)
        assert shown.headers["content-type"] == "image/jpeg"
        assert shown.headers["x-content-type-options"] == "nosniff"
        assert shown.headers["cache-control"] == "private, no-cache"
        assert max(Image.open(io.BytesIO(shown.content)).size) == edge
        journal.headers = {"If-None-Match": shown.headers["etag"]}
        assert journal.call("GET", f"/photos/{photo_id}/{size}", 304).content == b""
        journal.headers = {}


def test_the_same_photo_twice_is_stored_once(journal, uploads):
    entry_id, photo_id = new_id(), new_id()
    journal.photo(entry_id, id=photo_id, entry={"drink_name": "Pils"})
    again = journal.photo(entry_id, id=photo_id, entry={"drink_name": "Pils", "rating": 70})
    assert len(again["photos"]) == 1 and again["rating"] == 70
    assert len(files(uploads)) == 2


def test_the_same_photo_twice_at_the_same_moment(journal, uploads, db_session, monkeypatch):
    """The second passes the check before the first has saved: the database
    refuses it, its files go, and it answers what the first stored."""
    entry_id, photo_id = new_id(), new_id()
    find, calls = journal_service._find_photo, []

    def late(db, user_id, wanted):
        calls.append(wanted)
        return None if len(calls) <= 2 else find(db, user_id, wanted)

    monkeypatch.setattr(journal_service, "_find_photo", late)
    journal.photo(entry_id, id=photo_id, entry={"drink_name": "Pils"})
    saved = journal.photo(entry_id, id=photo_id, entry={"drink_name": "Pils"})
    assert len(saved["photos"]) == 1 and len(files(uploads)) == 2


def test_an_entry_id_of_somebody_else_is_refused_after_a_second_look(journal, db_session, uploads):
    taken = new_id()
    db_session.add(models.Tasting(client_id=taken, batch_id=None, user_id=99, notes="x"))
    db_session.commit()
    assert "already used" in journal.save(409, id=taken, drink_name="Pils")["detail"]
    assert "already used" in journal.photo(taken, status=409, entry={})["detail"]
    assert files(uploads) == []


def test_a_photo_for_an_entry_that_is_gone_is_refused(journal, uploads):
    journal.photo(new_id(), status=404)
    assert files(uploads) == []


def test_a_photo_says_what_it_shows(journal):
    entry = journal.photo(new_id(), entry={})
    photo_id = entry["photos"][0]["client_id"]
    assert entry["photos"][0]["kind"] == "other"
    changed = journal.call("PATCH", f"/photos/{photo_id}", 200, json={"kind": "tap_list"}).json()
    assert changed["photos"][0]["kind"] == "tap_list"
    journal.call("PATCH", f"/photos/{photo_id}", 422, json={"kind": "selfie"})
    journal.call("PATCH", f"/photos/{new_id()}", 404, json={"kind": "label"})
    journal.photo(new_id(), status=422, kind="selfie", entry={})


def test_deleting_a_photo_or_its_entry_deletes_the_files(journal, uploads):
    entry = journal.photo(new_id(), entry={"drink_name": "Pils"})
    entry = journal.photo(entry["client_id"])
    first, second = (photo["client_id"] for photo in entry["photos"])
    for _ in range(2):
        journal.call("DELETE", f"/photos/{first}", 204)
    assert len(files(uploads)) == 2
    journal.call("GET", f"/photos/{first}/thumb", 404)
    journal.change(entry, drink_name=None)
    refused = journal.call("DELETE", f"/photos/{second}", 422).json()
    assert refused["detail"].startswith("An entry needs")
    journal.call("DELETE", f"/entries/{entry['client_id']}", 204)
    assert files(uploads) == []


def test_a_photo_whose_file_is_gone_is_a_404_and_the_list_still_works(journal, uploads):
    entry = journal.photo(new_id(), entry={})
    for name in files(uploads):
        (uploads / name).unlink()
    journal.call("GET", f"/photos/{entry['photos'][0]['client_id']}/picture", 404)
    assert len(journal.list()) == 1


def test_limits_per_photo_entry_and_person(journal, monkeypatch, uploads):
    entry = journal.photo(new_id(), entry={})
    monkeypatch.setattr(journal_service, "MAX_PHOTOS_PER_ENTRY", 1)
    assert "at most 1 photos" in journal.photo(entry["client_id"], status=409)["detail"]
    monkeypatch.setattr(settings, "MAX_JOURNAL_STORAGE_PER_USER", 10)
    assert "GB they may" in journal.photo(new_id(), status=409, entry={})["detail"]
    monkeypatch.setattr(journal_photos, "MAX_PHOTO_BYTES", 100)
    assert "too large" in journal.photo(new_id(), status=413, entry={})["detail"]
    assert len(files(uploads)) == 2


def test_the_entry_s_fields_are_checked_with_the_photo(journal, uploads):
    bad = journal.photo(new_id(), status=422, entry={"drink_name": "Pils", "abv": 200})
    assert bad["detail"][0]["loc"] == ["body", "entry", "abv"]
    journal.photo(new_id(), status=422, entry="{not json")
    journal.photo(new_id(), status=422, entry={"flavours": [{"key": "no-such"}]})
    assert files(uploads) == [] and journal.list() == []


# -- what is inside a photo ---------------------------------------------------


def _with_everything(orientation=1, size=(60, 40)) -> bytes:
    """A JPEG as a phone makes it: GPS, time, model, XMP, a comment, a profile."""
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x0110] = "SECRET-MODEL"
    exif.get_ifd(0x8769)[0x9003] = "2026:12:12 18:30:00"
    exif.get_ifd(0x8825).update({1: "N", 2: (62.0, 0.0, 41.0), 3: "W", 4: (6.0, 46.0, 0.0)})
    return picture(
        size, exif=exif, comment=b"SECRET-COMMENT",
        xmp=b"<x:xmpmeta xmlns:x='adobe:ns:meta/'>SECRET-XMP</x:xmpmeta>",
        icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes(),
    )


def _png_with_text() -> bytes:
    info = PngInfo()
    info.add_text("Comment", "SECRET-PNG")
    return picture(fmt="PNG", pnginfo=info)


@pytest.mark.parametrize("data", [
    _with_everything(), _png_with_text(),
    picture(fmt="WEBP", exif=Image.open(io.BytesIO(_with_everything())).getexif()),
], ids=["jpeg", "png", "webp"])
def test_nothing_of_the_upload_is_kept_but_its_pixels(journal, uploads, data):
    if data[:2] == b"\xff\xd8":
        assert Image.open(io.BytesIO(data)).getexif().get_ifd(0x8825)  # the test photo has GPS
    journal.photo(new_id(), data, entry={})
    names = files(uploads)
    assert len(names) == 2
    for name in names:
        stored = (uploads / name).read_bytes()
        assert b"SECRET" not in stored and b"Exif" not in stored and b"http" not in stored
        image = Image.open(io.BytesIO(stored))
        assert image.format == "JPEG" and not dict(image.getexif())
        assert set(image.info) <= {"jfif", "jfif_version", "jfif_unit", "jfif_density"}


@pytest.mark.parametrize("orientation, red_corner", [
    (1, (5, 5)), (3, (115, 75)), (6, (75, 5)), (8, (5, 115)),
])
def test_a_sideways_photo_is_turned_the_right_way_up(journal, uploads, orientation, red_corner):
    image = Image.new("RGB", (120, 80), "blue")
    image.paste("red", (0, 0, 20, 20))
    exif = Image.Exif()
    exif[0x0112] = orientation
    out = io.BytesIO()
    image.save(out, format="JPEG", exif=exif, quality=95)
    [photo] = journal.photo(new_id(), out.getvalue(), entry={})["photos"]
    turned = orientation in (6, 8)
    assert (photo["width"], photo["height"]) == ((80, 120) if turned else (120, 80))
    stored = Image.open(uploads / next(n for n in files(uploads) if "thumb" not in n))
    red, _, blue = stored.getpixel(red_corner)
    assert red > 200 and blue < 60


def test_a_transparent_picture_gets_a_white_background(journal, uploads):
    out = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(out, format="PNG")
    journal.photo(new_id(), out.getvalue(), entry={})
    assert Image.open(uploads / files(uploads)[0]).getpixel((5, 5)) == (255, 255, 255)


def test_a_twelve_megapixel_photo(journal):
    [photo] = journal.photo(new_id(), picture((4000, 3000)), entry={})["photos"]
    assert (photo["width"], photo["height"]) == (2000, 1500)


@pytest.mark.parametrize("data, says", [
    (b"%PDF-1.7 not a picture", "not a photo"),
    (b"", "not a photo"),
    (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "not a photo"),
    (picture(fmt="GIF"), "not a photo"),
    (b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00", "HEIC"),
    (picture((400, 400), quality=95)[:900], "damaged or incomplete"),
    (b"\xff\xd8\xff\xe0 only the start", "damaged or incomplete"),
])
def test_what_is_not_a_photo_is_refused_in_plain_words(journal, uploads, data, says):
    entry_id = new_id()
    assert says in journal.photo(entry_id, data, status=422, entry={"drink_name": "Pils"})["detail"]
    assert files(uploads) == [] and journal.list() == []


def test_a_picture_with_far_too_many_pixels_is_refused(journal, monkeypatch):
    monkeypatch.setattr(journal_photos, "MAX_PIXELS", 1000)
    assert "too large" in journal.photo(new_id(), status=422, entry={})["detail"]


def test_a_full_disk_leaves_no_half_a_photo(journal, uploads, monkeypatch):
    write, calls = journal_photos._write, []

    def full(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("No space left on device")
        write(path, data)

    monkeypatch.setattr(journal_photos, "_write", full)
    with pytest.raises(OSError):
        journal.photo(new_id(), entry={})
    assert files(uploads) == [] and journal.list() == []


def test_leftover_files_go_and_nothing_else_does(journal, uploads, db_session, monkeypatch):
    journal.photo(new_id(), entry={})
    kept = files(uploads)
    folder = uploads / "journal" / "7"
    folder.mkdir()
    old, new = folder / f"{'a' * 32}.jpg", folder / f"{'b' * 32}.jpg"
    half, other = folder / f"{'c' * 32}-thumb.jpg.tmp", folder / "notes.txt"
    outside = uploads / "outside.jpg"
    for path in (old, new, half, other, outside):
        path.write_bytes(b"x")
    link = folder / f"{'d' * 32}.jpg"
    link.symlink_to(outside)
    long_ago = time.time() - 3 * 86400
    for path in (old, half, other, *(uploads / name for name in kept)):
        os.utime(path, (long_ago, long_ago))

    monkeypatch.setattr(journal_photos, "_swept_at", None)
    journal.photo(new_id(), entry={})  # the first upload of the day cleans up
    left = files(uploads)
    assert set(kept) < set(left)
    assert not old.exists() and not half.exists()
    assert new.exists() and other.exists() and link.is_symlink() and outside.exists()

    old.write_bytes(b"x")
    os.utime(old, (long_ago, long_ago))
    journal.photo(new_id(), entry={})  # and not the second
    assert old.exists()


def test_a_failing_clean_up_does_not_fail_the_upload(journal, monkeypatch):
    monkeypatch.setattr(journal_photos, "_swept_at", None)
    monkeypatch.setattr(journal_photos, "remove_leftovers", lambda db: 1 / 0)
    journal.photo(new_id(), entry={})


@pytest.mark.parametrize("file", ["../outside.jpg", "/etc/passwd", "journal/../outside.jpg", "journal"])
def test_only_files_of_the_journal_are_found(uploads, file):
    (uploads / "outside.jpg").write_bytes(b"x")
    (uploads / "journal").mkdir()
    assert journal_photos.path_of(file) is None


# -- whose it is --------------------------------------------------------------


@pytest.fixture
def people(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    found = {}
    for name, role in (("ann", "viewer"), ("ben", "brewer"), ("ada", "admin")):
        user = models.Users(
            username=name, email=f"{name}@example.com",
            hashed_password=get_password_hash("pw12345678"), role=role, is_active=True,
        )
        db_session.add(user)
        db_session.commit()
        token = create_access_token({"sub": name})
        found[name] = Journal(client, {"Authorization": f"Bearer {token}"})
        found[name].id = user.id
    return found


@pytest.mark.parametrize("other", ["ben", "ada"])
def test_nobody_else_sees_or_touches_a_viewer_s_journal(people, other, uploads):
    ann, other = people["ann"], people[other]
    entry = ann.photo(new_id(), entry={"drink_name": "Private"})
    entry_id, photo_id = entry["client_id"], entry["photos"][0]["client_id"]
    assert files(uploads)[0].startswith(f"journal/{ann.id}/")

    assert other.list() == []
    other.change(entry, 404, rating=1)
    other.save(409, id=entry_id, drink_name="Mine now")
    other.photo(entry_id, status=404)
    other.photo(entry_id, status=409, entry={"drink_name": "Mine now"})
    other.photo(new_id(), id=photo_id, status=409, entry={"drink_name": "Mine now"})
    other.call("GET", f"/photos/{photo_id}/picture", 404)
    other.call("GET", f"/photos/{photo_id}/thumb", 404)
    other.call("PATCH", f"/photos/{photo_id}", 404, json={"kind": "label"})
    other.call("DELETE", f"/photos/{photo_id}", 204)
    other.call("DELETE", f"/entries/{entry_id}", 204)
    exported = zipfile.ZipFile(io.BytesIO(other.call("GET", "/export", 200).content))
    assert json.loads(exported.read("journal.json")) == []
    assert ann.list() == [entry]
    ann.call("GET", f"/photos/{photo_id}/picture", 200)


def test_signed_out_is_refused_everywhere(people, client):
    nobody = Journal(client)
    nobody.call("GET", "/entries", 401)
    nobody.save(401, drink_name="x")
    nobody.photo(new_id(), status=401, entry={})
    nobody.call("GET", f"/photos/{new_id()}/thumb", 401)
    nobody.call("GET", "/export", 401)


def test_a_queue_of_another_account_is_refused(people):
    ann, ben = people["ann"], people["ben"]
    path = f"/entries/{new_id()}?for_user={ann.id}"
    refused = ben.call("PUT", path, 412, json={"drink_name": "Ann's"}).json()
    assert refused["detail"] == "You are signed in as somebody else."
    ben.call("GET", f"/entries?for_user={ann.id}", 412)
    ann.call("PUT", path, 200, json={"drink_name": "Ann's"})
    assert ben.list() == [] and ann.names() == ["Ann's"]


def test_each_person_has_their_own_limit(people, monkeypatch):
    people["ann"].photo(new_id(), entry={})
    monkeypatch.setattr(settings, "MAX_JOURNAL_STORAGE_PER_USER", 10)
    people["ann"].photo(new_id(), status=409, entry={})
    people["ben"].photo(new_id(), entry={})


def test_entries_made_without_sign_in_are_seen_only_without_it(journal, people, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", False)
    journal.save(drink_name="No sign-in")
    # The app still knows an account and sends its id; there is nothing to compare.
    journal.call("GET", f"/entries?for_user={people['ann'].id}", 200)
    assert journal.names() == ["No sign-in"]
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    for person in people.values():
        assert person.list() == []


def test_deleting_an_account_deletes_its_journal(people, client, db_session, uploads):
    ann, ben, ada = people["ann"], people["ben"], people["ada"]
    ann.photo(new_id(), entry={"drink_name": "Ann's"})
    ben.photo(new_id(), entry={"drink_name": "Ben's"})
    assert client.delete(f"/users/{ann.id}", headers=ada.headers).status_code == 204
    assert ben.names() == ["Ben's"]
    assert all(name.startswith(f"journal/{ben.id}/") for name in files(uploads))
    assert db_session.query(models.Tasting).count() == 1
    assert db_session.query(models.TastingPhoto).count() == 1


def test_removing_the_demo_data_deletes_the_demo_accounts_journals(client, db_session, uploads, monkeypatch):
    demo.seed_demo(db_session)
    viewer = db_session.query(models.Users).filter_by(username="demo-viewer").one()
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    token = create_access_token({"sub": viewer.username})
    Journal(client, {"Authorization": f"Bearer {token}"}).photo(new_id(), entry={})
    assert len(files(uploads)) == 2
    demo.remove_demo(db_session)
    assert files(uploads) == [] and db_session.query(models.Tasting).count() == 0


# -- export -------------------------------------------------------------------


def test_the_export_has_the_entries_and_the_photos(journal, uploads):
    first = journal.photo(
        new_id(), kind="label",
        entry={"drink_name": "Kölsch / Nr. 1", "tasted_at": "2026-12-01", "trip": "A",
               "notes": "=1+1", "flavours": [{"key": "orange", "strength": 3}, {"key": "soapy"}]},
    )
    journal.save(drink_name="Other trip", tasted_at="2026-12-02", trip="B")
    response = journal.call("GET", "/export", 200)
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert archive.testzip() is None

    entries = json.loads(archive.read("journal.json"))
    assert [entry["drink_name"] for entry in entries] == ["Kölsch / Nr. 1", "Other trip"]
    assert entries[0]["notes"] == "=1+1"
    assert entries[0]["flavours"][0] == {"key": "orange", "strength": "strong"}
    [name] = entries[0]["photos"]
    assert name == "photos/2026-12-01-0001-kolsch-nr-1-1-label.jpg"
    stored = next(n for n in files(uploads) if "thumb" not in n)
    assert archive.read(name) == (uploads / stored).read_bytes()

    raw = archive.read("journal.csv").decode("utf-8")
    assert raw.startswith("\ufeff")
    rows = list(csv.DictReader(io.StringIO(raw[1:])))
    assert rows[0]["drink_name"] == "Kölsch / Nr. 1"
    assert rows[0]["notes"] == "'=1+1"  # not a formula
    assert rows[0]["flavours"] == "orange (strong); soapy"
    assert rows[1]["abv"] == ""

    one = zipfile.ZipFile(io.BytesIO(journal.call("GET", "/export?trip=B", 200).content))
    assert [e["drink_name"] for e in json.loads(one.read("journal.json"))] == ["Other trip"]
    assert len(one.namelist()) == 2
    assert first["trip"] == "A"


def test_the_export_leaves_out_a_photo_whose_file_is_gone(journal, uploads):
    journal.photo(new_id(), entry={"drink_name": "Pils"})
    for name in files(uploads):
        (uploads / name).unlink()
    archive = zipfile.ZipFile(io.BytesIO(journal.call("GET", "/export", 200).content))
    assert archive.namelist() == ["journal.csv", "journal.json"]


def test_an_empty_journal_can_be_exported(journal):
    archive = zipfile.ZipFile(io.BytesIO(journal.call("GET", "/export", 200).content))
    assert json.loads(archive.read("journal.json")) == []
