"""The reference-links seed, which moved in from the old root ``seeds/`` tree (#229).

What makes a script fit for this directory is that it can be run twice and
deletes nothing, so that is what is asserted. (The supplier seed that moved in
with it named one install's own shops; it lives in that install's private plugin now.)
"""

from sqlalchemy.orm import Session

from Database.Models.references import References
from seeds.seed_references import SAMPLE_REFERENCES, seed_references


def test_seed_references_twice_does_not_duplicate(db_session: Session):
    assert seed_references(db_session) == len(SAMPLE_REFERENCES)
    assert seed_references(db_session) == len(SAMPLE_REFERENCES)

    assert db_session.query(References).count() == len(SAMPLE_REFERENCES)


def test_seed_references_keeps_a_users_own_reference(db_session: Session):
    db_session.add(References(name="My notes", url="https://notes.example/brewing"))
    db_session.commit()

    seed_references(db_session)

    urls = {r.url for r in db_session.query(References).all()}
    assert "https://notes.example/brewing" in urls
    assert len(urls) == len(SAMPLE_REFERENCES) + 1
