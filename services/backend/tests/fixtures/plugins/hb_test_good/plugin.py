"""A made-up plugin that registers one of everything."""

from fastapi import APIRouter

from Services.Scrapers.catalogue_base import CatalogueScraper

router = APIRouter()

STARTED = []
STOPPED = []


@router.get("/ping")
def ping():
    return {"pong": True}


class FakeShopScraper(CatalogueScraper):
    scraper_type = "fake_shop"
    display_name = "Fake Shop"
    default_base_url = "https://shop.example.com"
    default_delay_seconds = 5

    def iter_products(self):
        self.complete = True
        yield {"name": "Fake Malt", "url": f"{self.base_url}/fake-malt"}


def seed_fake(session):
    return {"seeded": 1}


def start_task():
    STARTED.append(True)
    return "handle"


def stop_task(handle):
    STOPPED.append(handle)


def register(registry):
    registry.add_scraper(FakeShopScraper, hosts=["shop.example.com"])
    registry.add_seed("fake_seed", seed_fake, description="One fake row")
    registry.add_router(router, prefix="/fake", access="read")
    registry.add_background_task(start_task, stop_task, name="fake-task")
