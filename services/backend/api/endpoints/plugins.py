"""What the plugins (modules/plugins.py) added, for the UI and the operator.

- ``GET /suppliers/scraper-types``: the scraper types this server can run,
  built-in and from plugins. The supplier page's "Scraper type" list is filled
  from it, so a plugin's scraper appears without rebuilding the frontend.
- ``GET /plugins``: which plugins loaded and which were skipped, and why.

Mounted before the suppliers router, whose ``/suppliers/{supplier_id}`` would
otherwise answer ``/suppliers/scraper-types`` with a 422. Writer-only, like
the suppliers router.
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from modules.plugins import get_registry

router = APIRouter()


class ScraperTypeOut(BaseModel):
    name: str
    label: str
    kind: str
    default_config: Dict[str, Any]
    hosts: List[str]
    source: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "example_shop",
                "label": "Example Homebrew Shop",
                "kind": "catalogue",
                "default_config": {"base_url": "https://shop.example.com", "rate_limit_seconds": 2},
                "hosts": ["shop.example.com"],
                "source": "built-in",
            }
        }
    )


class PluginOut(BaseModel):
    name: str
    origin: str
    error: Optional[str] = None


class PluginsOut(BaseModel):
    loaded: List[PluginOut]
    failed: List[PluginOut]


@router.get(
    "/suppliers/scraper-types",
    response_model=List[ScraperTypeOut],
    summary="The scraper types this server can run",
)
def list_scraper_types():
    return [
        ScraperTypeOut(
            name=t.name,
            label=t.label,
            kind=t.kind,
            default_config=dict(t.default_config),
            hosts=list(t.hosts),
            source=t.source,
        )
        for t in get_registry().scraper_types()
    ]


@router.get("/plugins", response_model=PluginsOut, summary="Loaded and skipped plugins")
def list_plugins():
    registry = get_registry()
    return PluginsOut(
        loaded=[PluginOut(name=p.name, origin=p.origin) for p in registry.loaded],
        failed=[PluginOut(name=p.name, origin=p.origin, error=p.error) for p in registry.failed],
    )
