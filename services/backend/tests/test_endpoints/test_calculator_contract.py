"""The calculators the pages call, held to one file of answers (GitHub #428).

Every brewing formula used to exist twice -- once in Python behind an endpoint
nothing called, once in TypeScript behind the Tools tabs -- with no test tying
the two together. The browser copies are gone: the tabs ask these endpoints.

``tests/fixtures/calculator_contract.json`` is what now ties the two sides
together. Each case is a request exactly as a page builds it and the answer
the backend gives. This file replays every request against the real endpoint
and holds the answer to the recorded numbers. The frontend's tests serve the
same file to the real pages (``test/utils/calculatorContract.ts``) and refuse a
request that is not in it -- so a renamed field, a changed formula or a page
that starts sending something else fails on one side or the other.
"""

import json
import math
from pathlib import Path

import pytest
from fastapi.routing import APIRoute

from main import app

_BACKEND = Path(__file__).resolve().parents[2]
_FRONTEND = _BACKEND.parent / "nuxt3-shadcn"
CONTRACT = json.loads(
    (_BACKEND / "tests" / "fixtures" / "calculator_contract.json").read_text()
)
CASES = CONTRACT["cases"]


def _assert_same(actual, expected, where):
    """Recorded answers are rounded to six decimals; compare accordingly."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict), where
        assert set(actual) == set(expected), where
        for key in expected:
            _assert_same(actual[key], expected[key], f"{where}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), where
        for index, item in enumerate(expected):
            _assert_same(actual[index], item, f"{where}[{index}]")
    elif isinstance(expected, bool) or expected is None or isinstance(expected, str):
        assert actual == expected, where
    else:
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), where
        assert math.isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-6), (
            f"{where}: {actual} != {expected}"
        )


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_the_endpoint_gives_the_recorded_answer(client, case):
    response = client.post(case["path"], json=case["request"])
    assert response.status_code == 200, response.text
    _assert_same(response.json(), case["response"], case["name"])


def test_case_names_are_unique():
    names = [case["name"] for case in CASES]
    assert len(names) == len(set(names))


def _calculator_paths():
    """Every calculator route, without the ``/api`` mount."""
    return {
        route.path.removeprefix("/api")
        for route in app.routes
        if isinstance(route, APIRoute) and "/calculators/" in route.path
    }


#: Calculator endpoints that take their own request shape from a component
#: with its own tests, or have no page. Everything else must be in the file.
NOT_IN_THE_CONTRACT = {
    # components/tools/HopScheduleOptimizer.vue
    "/calculators/hop-schedule",
    "/calculators/hop-substitutions",
    # pages/tools.vue (Priming) and components/batch/BatchPackagingSheet.vue,
    # pinned by toolsPriming.spec.ts and the packaging sheet's own tests.
    "/calculators/priming-sugar",
    "/calculators/co2-volumes-from-priming",
    "/calculators/co2-volumes-from-pressure",
    # No page asks for a regulator setting yet; its inverse is the one above.
    "/calculators/carbonation",
}


def test_every_calculator_endpoint_is_in_the_contract_or_accounted_for():
    """A new calculator joins the contract file or this list, on purpose."""
    in_contract = {case["path"] for case in CASES}
    assert in_contract | NOT_IN_THE_CONTRACT == _calculator_paths()
    assert not in_contract & NOT_IN_THE_CONTRACT


# --------------------------------------------------------------------------- #
# The other half of "one implementation": the browser has none
# --------------------------------------------------------------------------- #

# What each formula looks like when somebody writes it inline. These are the
# constants of the formulas the endpoints own; none of them is a number a page
# needs for anything else.
_FORMULA_MARKERS = {
    "ABV": "131.25",
    "Tinseth (bigness factor)": "0.000125",
    "Tinseth (time factor)": "4.15",
    "Morey": "0.6859",
    "strike water": "0.41 /",
    "mash pH (the old water-only one)": "/ 50",
    "residual alkalinity": "/ 3.5",
    "hop decay": "182.5",
    # The recipe page's pitch dialog counted packs in cells (100e9, 200e9) and
    # grew its own "1 pack + starter" in a loop until the #542 follow-up; the
    # endpoint takes the pack size now (cells_per_package_billions).
    "yeast pack size counted in cells": "00e9",
    "starter growth loop": "growthFactor",
}

_SCAN_DIRS = ("pages", "components", "composables", "lib", "utils", "stores")


def _frontend_sources():
    for folder in _SCAN_DIRS:
        root = _FRONTEND / folder
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if path.suffix in (".vue", ".ts", ".js") and "node_modules" not in path.parts:
                yield path


def _code(text):
    """Drop comments, so a sentence about a formula is not taken for one."""
    lines = []
    in_block = False
    for line in text.splitlines():
        stripped = line.strip()
        if in_block:
            if "*/" in stripped or "-->" in stripped:
                in_block = False
            continue
        if stripped.startswith("/*") or stripped.startswith("<!--"):
            if "*/" not in stripped and "-->" not in stripped:
                in_block = True
            continue
        if stripped.startswith("//") or stripped.startswith("*"):
            continue
        lines.append(line.split(" // ", 1)[0])
    return "\n".join(lines)


def test_the_frontend_carries_no_copy_of_a_calculator_formula():
    """The Tools tabs ask the API; nothing in the browser recomputes it.

    Skipped where the frontend tree is not checked out beside the backend (the
    backend image, for one).
    """
    if not _FRONTEND.is_dir():
        pytest.skip("frontend sources are not available here")

    found = []
    for path in _frontend_sources():
        code = _code(path.read_text(encoding="utf-8"))
        for formula, marker in _FORMULA_MARKERS.items():
            if marker in code:
                found.append(f"{path.relative_to(_FRONTEND)}: {formula} ({marker})")
    assert found == []


# Lines of the pitch dialog's own starter maths, removed after #542. If they
# came back, the scan above must see them through its comment stripping.
_REMOVED_PITCH_DIALOG_MATHS = """
    case 'liquid_xl':
      return 200e9 // 200 billion
  const growthFactor = 1.5 // Conservative estimate
    currentCells = currentCells * (1 + growthFactor * starterL)
"""


def test_the_formula_markers_catch_the_old_pitch_dialog_maths():
    code = _code(_REMOVED_PITCH_DIALOG_MATHS)
    for formula in ("yeast pack size counted in cells", "starter growth loop"):
        assert _FORMULA_MARKERS[formula] in code, formula


_YEAST_CASES = [c for c in CASES if c["path"] == "/calculators/yeast-starter"]


@pytest.mark.parametrize(
    "case", _YEAST_CASES, ids=[case["name"] for case in _YEAST_CASES]
)
def test_the_package_size_defaults_to_the_old_100_billion(client, case):
    """cells_per_package_billions is optional, and leaving it out is 100.

    So the Tools tab, which never sends it, gets the answers it always did,
    and 100 sent explicitly (the recipe dialog's liquid pack) is the same.
    """
    request = dict(case["request"])
    size = request.pop("cells_per_package_billions", 100)
    without = client.post(case["path"], json=request)
    explicit = client.post(
        case["path"], json={**request, "cells_per_package_billions": 100}
    )
    assert without.status_code == explicit.status_code == 200
    assert without.json() == explicit.json()
    if size == 100:
        _assert_same(without.json(), case["response"], case["name"])


def test_the_pages_named_in_the_contract_call_those_endpoints():
    """Each case names the page that sends it; that page must really call it."""
    if not _FRONTEND.is_dir():
        pytest.skip("frontend sources are not available here")

    for case in CASES:
        page = _FRONTEND / case["page"]
        assert page.is_file(), case["page"]
        assert f"/api{case['path']}" in page.read_text(encoding="utf-8"), (
            f"{case['page']} does not call {case['path']}"
        )
