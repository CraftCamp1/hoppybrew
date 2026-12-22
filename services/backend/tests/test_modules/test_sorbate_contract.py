"""One rule for what a sorbate is, held by the backend and the frontend.

``tests/fixtures/sorbate_contract.json`` holds the pattern and names that are
and are not a sorbate. ``modules/must.py`` is tested against it here and
``lib/finishing.ts`` in ``test/lib/sorbateContract.spec.ts``, so the
Stabilise card (which offers sorbate until the batch has it) and the
re-fermentation rule (which reads whether the batch has it) cannot drift
apart.
"""

import json
from pathlib import Path

import pytest

from modules import must

CONTRACT = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "sorbate_contract.json").read_text(
        encoding="utf-8"
    )
)


def test_the_pattern_is_the_contracts():
    assert must.SORBATE_PATTERN == CONTRACT["pattern"]


@pytest.mark.parametrize("name", CONTRACT["sorbate"])
def test_a_sorbate_is_recognised(name):
    assert must.is_sorbate(name) is True


@pytest.mark.parametrize("name", CONTRACT["not_sorbate"])
def test_what_is_not_a_sorbate_is_not(name):
    assert must.is_sorbate(name) is False


def test_no_name_is_not_a_sorbate():
    assert must.is_sorbate(None) is False


def test_the_contract_has_both_kinds():
    assert len(CONTRACT["sorbate"]) >= 5 and len(CONTRACT["not_sorbate"]) >= 5
