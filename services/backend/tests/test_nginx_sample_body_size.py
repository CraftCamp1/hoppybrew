"""The sample nginx config lets through every request the app accepts (#554).

``nginx-hoppybrew.conf`` had ``client_max_body_size 21M``: enough for a 20 MB
multipart attachment, but not for a recipe write carrying a 20 MB photo as a
``data:`` URL (~27.7 MB), which nginx then refused with its own bare 413
before the backend saw it. The sample must be at least the largest cap the
backend has at its default settings.
"""

import re
from pathlib import Path

import config
from utils import upload_limits

NGINX_SAMPLE = Path(__file__).resolve().parent.parent / "nginx-hoppybrew.conf"

_UNITS = {"": 1, "k": 1024, "m": 1024 * 1024, "g": 1024 * 1024 * 1024}

_MAX_VARS = (
    "MAX_UPLOAD_SIZE",
    "MAX_XML_UPLOAD_SIZE",
    "MAX_BREWFATHER_UPLOAD_SIZE",
    "MAX_SUPPLIER_IMPORT_SIZE",
    "MAX_JSON_BODY_SIZE",
    "MAX_BULK_IMPORT_JSON_SIZE",
)


def _nginx_bytes(value: str) -> int:
    """An nginx size (``28M``, ``512k``, ``1048576``) in bytes."""
    match = re.fullmatch(r"(\d+)([kKmMgG]?)", value)
    assert match, f"not an nginx size: {value!r}"
    return int(match.group(1)) * _UNITS[match.group(2).lower()]


def _client_max_body_size() -> int:
    sizes = re.findall(
        r"^\s*client_max_body_size\s+(\S+?);", NGINX_SAMPLE.read_text(), re.M
    )
    assert len(sizes) == 1, sizes
    return _nginx_bytes(sizes[0])


def _app_largest_body(monkeypatch) -> int:
    """The largest request body the backend takes at its default settings."""
    for name in _MAX_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(upload_limits, "settings", config.Settings())
    multipart = upload_limits._largest_file_limit() + upload_limits.FORM_OVERHEAD
    return max(
        multipart,
        upload_limits.json_default_limit(),
        upload_limits.bulk_import_json_limit(),
        upload_limits.recipe_write_json_limit(),
    )


def test_nginx_sizes_parse():
    assert _nginx_bytes("21M") == 21 * 1024 * 1024
    assert _nginx_bytes("128k") == 128 * 1024
    assert _nginx_bytes("1048576") == 1048576


def test_sample_allows_the_largest_request_the_app_takes(monkeypatch):
    largest = _app_largest_body(monkeypatch)
    # The recipe write with a full-size photo is the largest; ~27.7 MB.
    assert largest == upload_limits.recipe_write_json_limit()
    assert 27 * 1024 * 1024 < largest < 28 * 1024 * 1024
    assert _client_max_body_size() >= largest


def test_sample_is_not_far_above_it(monkeypatch):
    """Not a blanket "0" or "1G": nginx is still a first line against floods."""
    assert _client_max_body_size() <= _app_largest_body(monkeypatch) + 1024 * 1024
