"""A made-up plugin that cannot be imported."""

import hb_module_that_does_not_exist  # noqa: F401


def register(registry):  # pragma: no cover - never reached
    pass
