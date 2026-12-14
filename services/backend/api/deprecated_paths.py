# api/deprecated_paths.py
"""Old URLs kept for one release after a resource is renamed (#233).

A browser still running the previous frontend bundle, or a script written
against the old name, keeps asking for the old URL until it is updated. So a
rename registers the old URL beside the new one, on the same router: the same
handler, the same router guard, the same answer. It also says
``Deprecation: true`` and logs one warning per call, so a caller still on it
shows up in the log, and it is left out of the OpenAPI document. Remove the
alias in the release after the one that renamed the resource.
"""

import logging

from fastapi import APIRouter, Depends, Request, Response
from fastapi.routing import APIRoute

logger = logging.getLogger(__name__)


def _say_deprecated(old: str, new: str):
    def dependency(request: Request, response: Response) -> None:
        # The full template, ``/api`` included, as the route was mounted.
        old_full = request.scope["route"].path
        prefix = old_full[: len(old_full) - len(old)]
        method = request.method
        logger.warning(
            "deprecated path %s %s called; use %s %s",
            method,
            old_full,
            method,
            prefix + new,
        )
        response.headers["Deprecation"] = "true"

    return dependency


def add_deprecated_aliases(router: APIRouter, old: str, new: str) -> None:
    """Answer every route of ``router`` under ``new`` at ``old`` too.

    ``old`` and ``new`` are path prefixes as the router declares them, such as
    ``/equipment`` and ``/equipment-profiles``. Call it after the last route of
    the router is declared.
    """
    for route in list(router.routes):
        if not isinstance(route, APIRoute):
            continue
        if route.path != new and not route.path.startswith(new + "/"):
            continue
        old_path = old + route.path[len(new):]
        new_path = route.path
        for method in sorted(route.methods):
            router.add_api_route(
                old_path,
                route.endpoint,
                methods=[method],
                response_model=route.response_model,
                status_code=route.status_code,
                response_class=route.response_class,
                response_model_exclude_unset=route.response_model_exclude_unset,
                response_model_exclude_none=route.response_model_exclude_none,
                dependencies=[
                    *route.dependencies,
                    Depends(_say_deprecated(old_path, new_path)),
                ],
                name=f"{route.name}_deprecated_path",
                include_in_schema=False,
                deprecated=True,
            )
