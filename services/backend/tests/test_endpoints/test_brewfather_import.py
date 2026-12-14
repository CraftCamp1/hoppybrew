import io
import json

import Database.Models as models


def _sample_export():
    return {
        "_type": "Brewfather_Export_User_1",
        "data": {
            "inventory": {
                "fermentables": [
                    {
                        "_id": "ferm-1",
                        "name": "Pale Malt",
                        "type": "Grain",
                        "supplier": "Viking Malt",
                        "inventory": 5,
                        "costPerAmount": 2.5,
                        "unit": "kg",
                        "color": 6,
                    }
                ],
                "hops": [
                    {
                        "_id": "hop-1",
                        "name": "Citra",
                        "type": "Pellet",
                        "usage": "Aroma",
                        "alpha": 12,
                        "inventory": 100,
                        "costPerAmount": 0.08,
                        "unit": "g",
                    }
                ],
                "yeasts": [
                    {
                        "_id": "yeast-1",
                        "name": "US-05",
                        "type": "Ale",
                        "form": "Dry",
                        "laboratory": "Fermentis",
                        "attenuation": 78,
                        "inventory": 2,
                        "costPerAmount": 4.5,
                        "unit": "pkg",
                    }
                ],
                "miscs": [],
            },
            "profiles": {},
            "recipes": [
                {
                    "_id": "recipe-1",
                    "name": "Test IPA",
                    "_versionNumber": 1,
                    "type": "All Grain",
                    "author": "Tester",
                    "batchSize": 20,
                    "boilSize": 25,
                    "boilTime": 60,
                    "efficiency": 75,
                    "og": 1.06,
                    "fg": 1.012,
                    "color": 12,
                    "ibu": 45,
                    "abv": 6.3,
                    "equipment": {
                        "name": "Shared Rig",
                        "batchSize": 20,
                        "boilSize": 25,
                        "boilTime": 60,
                        "brewhouseEfficiency": 75,
                        "mashEfficiency": 78,
                    },
                    "mash": {
                        "name": "Single Infusion",
                        "steps": [
                            {
                                "name": "Saccharification",
                                "type": "Infusion",
                                "stepTime": 60,
                                "stepTemp": 66,
                            }
                        ],
                    },
                    "fermentation": {
                        "name": "Ale Schedule",
                        "steps": [
                            {
                                "type": "Primary",
                                "stepTemp": 20,
                                "stepTime": 7,
                            }
                        ],
                    },
                    "water": {
                        "source": {"name": "RO Water", "calcium": 5},
                        "target": {
                            "name": "IPA Target",
                            "calcium": 120,
                            "sulfate": 180,
                        },
                    },
                    "style": {
                        "name": "American IPA",
                        "category": "IPA",
                        "styleGuide": "BJCP",
                    },
                    "fermentables": [
                        {
                            "_parent": "ferm-1",
                            "name": "Pale Malt",
                            "amount": 5,
                            "color": 6,
                        }
                    ],
                    "hops": [
                        {
                            "_parent": "hop-1",
                            "name": "Citra",
                            "alpha": 12,
                            "amount": 50,
                            "use": "Boil",
                            "time": 10,
                        }
                    ],
                    "yeasts": [
                        {
                            "_parent": "yeast-1",
                            "name": "US-05",
                            "amount": 1,
                            "form": "Dry",
                            "type": "Ale",
                        }
                    ],
                    "miscs": [],
                },
                {
                    "_id": "recipe-2",
                    "name": "Test Pale Ale",
                    "_versionNumber": 1,
                    "type": "All Grain",
                    "author": "Tester",
                    "batchSize": 20,
                    "boilSize": 25,
                    "boilTime": 60,
                    "equipment": {
                        "name": "Shared Rig",
                        "batchSize": 20,
                        "boilSize": 25,
                        "boilTime": 60,
                        "brewhouseEfficiency": 75,
                        "mashEfficiency": 78,
                    },
                    "mash": {
                        "name": "Single Infusion",
                        "steps": [
                            {
                                "name": "Saccharification",
                                "type": "Infusion",
                                "stepTime": 60,
                                "stepTemp": 66,
                            }
                        ],
                    },
                    "fermentation": {
                        "name": "Ale Schedule",
                        "steps": [
                            {
                                "type": "Primary",
                                "stepTemp": 20,
                                "stepTime": 7,
                            }
                        ],
                    },
                    "fermentables": [],
                    "hops": [],
                    "yeasts": [],
                    "miscs": [],
                },
            ],
            "batches": [
                {
                    "_id": "batch-1",
                    "name": "IPA Batch 1",
                    "batchNo": 1,
                    "status": "completed",
                    "brewDate": 1713571200000,
                    "measuredBatchSize": 19.5,
                    "recipe": {
                        "_id": "recipe-1",
                        "name": "Test IPA",
                        "author": "Tester",
                        "batchSize": 20,
                        "boilSize": 25,
                        "boilTime": 60,
                        "equipment": {
                            "name": "Shared Rig",
                            "batchSize": 20,
                            "boilSize": 25,
                            "boilTime": 60,
                            "brewhouseEfficiency": 75,
                            "mashEfficiency": 78,
                        },
                        "mash": {
                            "name": "Single Infusion",
                            "steps": [
                                {
                                    "name": "Saccharification",
                                    "type": "Infusion",
                                    "stepTime": 60,
                                    "stepTemp": 66,
                                }
                            ],
                        },
                        "fermentation": {
                            "name": "Ale Schedule",
                            "steps": [
                                {
                                    "type": "Primary",
                                    "stepTemp": 20,
                                    "stepTime": 7,
                                }
                            ],
                        },
                        "water": {
                            "source": {"name": "RO Water", "calcium": 5},
                            "target": {
                                "name": "IPA Target",
                                "calcium": 120,
                                "sulfate": 180,
                            },
                        },
                        "style": {
                            "name": "American IPA",
                            "category": "IPA",
                            "styleGuide": "BJCP",
                        },
                        "fermentables": [],
                        "hops": [],
                        "yeasts": [],
                        "miscs": [],
                    },
                    "batchFermentables": [
                        {
                            "_parent": "ferm-1",
                            "name": "Pale Malt",
                            "amount": 5,
                            "unit": "kg",
                            "removedFromInventory": True,
                        }
                    ],
                    "batchHops": [
                        {
                            "_parent": "hop-1",
                            "name": "Citra",
                            "amount": 50,
                            "unit": "g",
                            "removedFromInventory": True,
                        }
                    ],
                    "batchYeasts": [
                        {
                            "_parent": "yeast-1",
                            "name": "US-05",
                            "amount": 1,
                            "unit": "pkg",
                            "removedFromInventory": True,
                        }
                    ],
                    "batchMiscs": [],
                }
            ],
        },
    }


def test_import_brewfather_creates_entities_and_reuses_profiles(client, db_session):
    payload = json.dumps(_sample_export()).encode("utf-8")
    files = {"file": ("brewfather.json", io.BytesIO(payload), "application/json")}

    response = client.post("/imports/brewfather", files=files)
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["message"] == "Brewfather export imported successfully"
    assert body["stats"]["recipes"] == 2
    assert body["stats"]["batches"] == 1
    assert body["stats"]["stock_items"] == 3

    assert db_session.query(models.Recipes).count() == 3
    assert db_session.query(models.Batches).count() == 1
    assert db_session.query(models.EquipmentProfiles).count() == 1
    assert db_session.query(models.MashProfiles).count() == 1
    assert db_session.query(models.FermentationProfiles).count() == 1

    batch = db_session.query(models.Batches).one()
    assert batch.status == "complete"
    assert batch.equipment_id is not None
    assert batch.mash_profile_id is not None
    assert batch.fermentation_profile_id is not None
    assert batch.source_water_profile_id is not None
    assert batch.target_water_profile_id is not None


def test_import_brewfather_rejects_non_json(client):
    files = {"file": ("brewfather.txt", io.BytesIO(b"not-json"), "text/plain")}
    response = client.post("/imports/brewfather", files=files)
    assert response.status_code == 400
    assert response.json()["detail"] == "Provided file is not valid JSON"


def test_import_brewfather_rejects_non_export_json(client):
    files = {
        "file": (
            "brewfather.json",
            io.BytesIO(json.dumps({"hello": "world"}).encode("utf-8")),
            "application/json",
        )
    }
    response = client.post("/imports/brewfather", files=files)
    assert response.status_code == 400
    assert response.json()["detail"] == "Provided file is not a Brewfather export"


def _import(client, export):
    payload = json.dumps(export).encode("utf-8")
    files = {"file": ("brewfather.json", io.BytesIO(payload), "application/json")}
    response = client.post("/imports/brewfather", files=files)
    assert response.status_code == 200, response.text
    return response.json()


def test_import_reuses_a_mash_profile_when_only_the_step_labels_differ(
    client, db_session
):
    """Same schedule, different step label, one mash profile (#389).

    The mash signature used to include the step name, so "Saccharification"
    and "Mash In" at 66 C for 60 minutes became two profiles.
    """
    export = _sample_export()
    export["data"]["batches"] = []
    second = export["data"]["recipes"][1]
    second["mash"]["name"] = "My other mash"
    second["mash"]["steps"][0]["name"] = "Mash In"

    _import(client, export)

    assert db_session.query(models.MashProfiles).count() == 1
    # The surviving profile keeps the labels it was first imported with.
    assert [s.name for s in db_session.query(models.MashStep).all()] == [
        "Saccharification"
    ]


def test_import_keeps_mash_profiles_apart_when_the_schedule_differs(
    client, db_session
):
    """The other side of #389: a different temperature is a different profile."""
    export = _sample_export()
    export["data"]["batches"] = []
    export["data"]["recipes"][1]["mash"]["steps"][0]["stepTemp"] = 68

    _import(client, export)

    assert db_session.query(models.MashProfiles).count() == 2


def test_import_does_not_copy_brewfather_inventory_onto_recipe_ingredients(
    client, db_session
):
    """Brewfather's per-ingredient ``inventory`` is not a stock level (#393).

    It was copied verbatim onto recipe ingredient rows, which is where the
    negative "on hand" numbers on live came from. Stock lives in the ledger
    (``stock_items`` / ``stock_transactions``); the recipe rows stay empty.
    """
    export = _sample_export()
    export["data"]["batches"] = []
    recipe = export["data"]["recipes"][0]
    recipe["fermentables"][0]["inventory"] = -0.72
    recipe["hops"][0]["inventory"] = -168.6
    recipe["yeasts"][0]["inventory"] = 3
    recipe["miscs"] = [
        {"name": "Irish Moss", "type": "Fining", "amount": 5, "inventory": -33.548}
    ]

    _import(client, export)

    for model in (
        models.RecipeFermentable,
        models.RecipeHop,
        models.RecipeYeast,
        models.RecipeMisc,
    ):
        rows = db_session.query(model).all()
        assert rows, model.__name__
        assert [row.inventory for row in rows] == [None] * len(rows), model.__name__

    # The ledger is untouched by this: library stock still arrives as before.
    assert db_session.query(models.StockItem).count() == 3
