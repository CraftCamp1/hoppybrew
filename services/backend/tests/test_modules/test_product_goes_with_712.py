"""What goes with a product (#712).

The curated map between our subcategories (every link names a real one),
the size and system matching (a 1.5" ferrule wants a 1.5" clamp, a ball-lock
keg ball-lock disconnects), the ranking (bought together, fits, in stock,
same shop, cheaper), one of each kind with near-duplicates left out, and
the endpoint.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import Database.Models.Suppliers as models
from Database.Models.stock_ledger import WantedItem
from modules import product_goes_with as gw
from modules.product_goes_with_service import _name_key, bought_together, goes_with
from modules.product_taxonomy import SUBCATEGORY_PARENT
from modules.product_taxonomy_service import apply_taxonomy
from modules.supplier_product_service import ProductNotFound


def _supplier(db, name="Example Homebrew Shop"):
    supplier = models.ScrapingSupplier(name=name, website_url=f"https://{name}.example", country_code="SK")
    db.add(supplier)
    db.commit()
    return supplier


_n = [0]


def _product(db, supplier, name, path=None, category="equipment", price="10", in_stock=True, **fields):
    _n[0] += 1
    row = models.SupplierProduct(
        supplier_id=supplier.id, product_url=f"https://shop.example/{_n[0]}", name=name,
        category=category, price=Decimal(price), currency="EUR", in_stock=in_stock,
        product_data={"shop_category_path": path} if path else {}, **fields,
    )
    apply_taxonomy(row)
    db.add(row)
    db.commit()
    return row


# ----------------------------------------------------------------------
# The map
# ----------------------------------------------------------------------


def test_every_link_names_a_real_subcategory():
    for source, links in gw.COMPLEMENTS.items():
        assert source in SUBCATEGORY_PARENT
        for link in links:
            assert link.subcategory in SUBCATEGORY_PARENT
            assert link.reason and len(link.reason) <= 45


def test_the_owner_s_examples_are_in_the_map():
    kinds = {source: [link.subcategory for link in links] for source, links in gw.COMPLEMENTS.items()}
    assert kinds["kegs"][:5] == ["couplers", "co2-regulators", "gas-beer-lines", "seals", "keg-accessories"]
    assert "cleaners-sanitisers" in kinds["kegs"]
    assert {"fermenter-accessories", "gravity", "thermometers", "cleaners-sanitisers"} <= set(kinds["fermenters"])
    assert kinds["tri-clamp"] == ["tri-clamp", "seals", "valves"]
    assert kinds["hops"][0] == "yeast" and kinds["malts"][0] == "yeast"


@pytest.mark.parametrize("product, candidate, expected", [
    # Same size wanted, and given.
    ({"tc-1.5", "tri-clamp"}, {"tc-1.5", "tri-clamp", "stainless"}, ("tc-1.5", "tri-clamp")),
    # Another size: not offered.
    ({"tc-1.5"}, {"tc-2"}, None),
    # A product without a size takes any.
    ({"tri-clamp"}, {"tc-2", "tri-clamp"}, ("tri-clamp",)),
    # A candidate without a size is not offered for a sized product.
    ({"tc-1.5"}, set(), None),
])
def test_tri_clamp_parts_fit_by_size(product, candidate, expected):
    link = gw.COMPLEMENTS["tri-clamp"][0]
    assert gw.fit(link, frozenset(product), frozenset(candidate)) == expected


def test_a_ball_lock_keg_wants_ball_lock_couplers():
    link = gw.COMPLEMENTS["kegs"][0]
    assert gw.fit(link, frozenset({"ball-lock"}), frozenset({"ball-lock", "gas-side"})) == ("ball-lock",)
    assert gw.fit(link, frozenset({"ball-lock"}), frozenset({"pin-lock"})) is None
    # A Sankey (D) keg: a D coupler.
    assert gw.fit(link, frozenset({"keg-d"}), frozenset({"keg-d"})) == ("keg-d",)
    assert gw.fit(link, frozenset({"keg-d"}), frozenset({"keg-s"})) is None


def test_a_fermenter_s_parts_fit_its_family():
    link = gw.COMPLEMENTS["fermenters"][0]
    assert gw.fit(link, frozenset({"fermzilla"}), frozenset({"fermzilla"})) == ("fermzilla",)
    assert gw.fit(link, frozenset({"fermzilla"}), frozenset({"conicus"})) is None
    # A plain bucket takes any airlock.
    assert gw.fit(link, frozenset(), frozenset({"fermzilla"})) == ()


def test_the_reason_says_what_it_fits():
    link = gw.COMPLEMENTS["kegs"][0]
    assert gw.reason_line(link, ()) == "Taps the keg"
    assert gw.reason_line(link, ("ball-lock",)) == "Taps the keg · fits Ball lock"
    clamp = gw.COMPLEMENTS["tri-clamp"][0]
    assert gw.reason_line(clamp, ("tc-1.5", "tri-clamp")) == 'Clamp or ferrule of the same size · fits 1.5" tri-clamp'


def test_a_broad_kind_is_narrowed_by_words():
    hop_bag = gw.COMPLEMENTS["hops"][2]
    assert gw.words_ok(hop_bag, "Sáčok na chmelenie (hop sock)")
    assert not gw.words_ok(hop_bag, "Záslepka na priezor Brewster Beacon 40")
    regulator = gw.COMPLEMENTS["kegs"][1]
    assert gw.words_ok(regulator, "Redukčný ventil CO2 dvojitý")
    assert not gw.words_ok(regulator, "Bombička pre MiniKegy")


@pytest.mark.parametrize("name, subcategory, expected", [
    ("Narážač BALL LOCK plyn", "couplers", True),
    # A seal is not "a coupler", a gland fitting the shop lists under
    # couplers is not one either, and a cider yeast is not what hops want.
    ("Tesnenie pre narážač", "couplers", False),
    ("SPOJKA UCPÁVKA 12,7mm APL07", "couplers", False),
    ("Dried yeast Cider M02", "yeast", False),
    ("Unknown thing", "couplers", True),
])
def test_typical_ones_come_first(name, subcategory, expected):
    link = gw.Complement(subcategory, "x")
    assert gw.typical(link, name, subcategory) is expected


def test_a_seal_is_typical_where_seals_are_asked_for():
    assert gw.typical(gw.COMPLEMENTS["kegs"][3], "Tesnenie kyvety O krúžok", "seals")


def test_a_kind_outside_the_map_has_no_links():
    assert gw.complements_of(None) == ()
    assert gw.complements_of("other-misc") == ()


# ----------------------------------------------------------------------
# The service
# ----------------------------------------------------------------------


KEGS = "Kegging > Kegy"


def _keg_shop(db):
    shop = _supplier(db)
    other = _supplier(db, "Other Example Shop")
    keg = _product(db, shop, "Keg 19 l ball lock Cornelius", path=KEGS)
    return shop, other, keg


def test_a_keg_gets_one_of_each_kind(db_session):
    shop, other, keg = _keg_shop(db_session)
    ball = _product(db_session, shop, "Ball lock disconnect gas", price="7")
    _product(db_session, shop, "Ball lock disconnect liquid", price="8")
    pin = _product(db_session, shop, "Pin lock disconnect gas", price="5")
    reg = _product(db_session, shop, "CO2 regulator dual gauge", path="CO2 > Redukčné ventily", price="45")
    line = _product(db_session, shop, "EVABarrier beer line 4mm", price="3")
    san = _product(db_session, shop, "Chemipro OXI 1000G", path="Sanitácia", price="9")
    assert ball.taxonomy_subcategory == "couplers" and line.taxonomy_subcategory == "gas-beer-lines"

    picks = goes_with(db_session, keg.id)
    ids = [p.product.id for p in picks]
    # A coupler, a regulator, a line, then the sanitiser; no second coupler.
    assert ids == [ball.id, reg.id, line.id, san.id]
    assert pin.id not in ids  # pin lock does not fit a ball-lock keg
    assert picks[0].reason == "Taps the keg · fits Ball lock"
    assert picks[1].reason == "Sets the CO2 pressure"
    assert all(p.source == "map" for p in picks)


def test_a_seal_or_spare_comes_after_the_real_thing(db_session):
    shop, other, keg = _keg_shop(db_session)
    seal = _product(db_session, shop, "Tesnenie pre ball lock narážač", price="0.5")
    real = _product(db_session, shop, "Ball lock disconnect gas", price="7")
    seal.taxonomy_subcategory = "couplers"
    db_session.commit()
    ids = [p.product.id for p in goes_with(db_session, keg.id)]
    assert real.id in ids and seal.id not in ids


def test_in_stock_then_same_shop_then_cheaper(db_session):
    shop, other, keg = _keg_shop(db_session)
    out = _product(db_session, shop, "Ball lock disconnect gas A", price="1", in_stock=False)
    elsewhere = _product(db_session, other, "Ball lock disconnect gas B", price="2")
    dear = _product(db_session, shop, "Ball lock disconnect gas C", price="9")
    cheap = _product(db_session, shop, "Ball lock disconnect gas D", price="6")
    ids = [p.product.id for p in goes_with(db_session, keg.id)]
    assert ids == [cheap.id]
    assert out.id not in ids and elsewhere.id not in ids and dear.id not in ids


def test_bought_together_comes_first_and_says_so(db_session):
    shop, other, keg = _keg_shop(db_session)
    first = _product(db_session, shop, "Ball lock disconnect gas", price="7")
    second = _product(db_session, shop, "Ball lock disconnect liquid", price="20")
    gift = _product(db_session, shop, "Darčekový poukaz", path="Darčekové poukazy", price="20")
    when = datetime(2026, 11, 2, tzinfo=timezone.utc)
    for product in (keg, second, gift):
        db_session.add(WantedItem(product_id=product.id, quantity=1, status="received", ordered_at=when,
                                  ordered_from_supplier_id=shop.id, order_reference="2026-0042"))
    # Another shop's order with the same number is another order.
    db_session.add(WantedItem(product_id=first.id, quantity=1, status="received",
                              ordered_from_supplier_id=other.id, order_reference="2026-0042"))
    db_session.commit()

    assert bought_together(db_session, keg.id) == {second.id: 1, gift.id: 1}
    picks = goes_with(db_session, keg.id)
    assert picks[0].product.id == gift.id and picks[0].reason == "Bought together before"
    assert picks[1].product.id == second.id
    assert picks[1].reason == "Taps the keg · fits Ball lock · bought together before"
    assert picks[1].source == "order"


def test_sizes_of_one_product_and_gone_products_are_left_out(db_session):
    shop, other, keg = _keg_shop(db_session)
    _product(db_session, shop, "Keg 19 l ball lock Cornelius", path=KEGS, package_size="19 l")
    _product(db_session, shop, "Chemipro OXI 1000G", path="Sanitácia", package_size="1000G")
    _product(db_session, shop, "Chemipro OXI 500G", path="Sanitácia", package_size="500G")
    _product(db_session, shop, "Ball lock disconnect gas",
             disappeared_at=datetime(2026, 12, 1, tzinfo=timezone.utc))
    names = [p.product.name for p in goes_with(db_session, keg.id)]
    assert names == ["Chemipro OXI 1000G"]


def test_a_tri_clamp_ferrule_gets_parts_of_its_size(db_session):
    shop = _supplier(db_session)
    ferrule = _product(db_session, shop, "Tri-Clamp ferrule 50,5mm (1,5″)")
    clamp15 = _product(db_session, shop, "Nerezová objímka Tri-CLAMP 50,5mm (1,5″)")
    _product(db_session, shop, "Nerezová objímka Tri-Clamp 64mm (2″)")
    gasket15 = _product(db_session, shop, "Tesnenie silikónové Tri Clamp 50,5mm (1,5″)")
    picks = goes_with(db_session, ferrule.id)
    assert [p.product.id for p in picks] == [clamp15.id, gasket15.id]
    assert picks[1].reason.startswith("Gasket of the same size · fits")


def test_the_limit_and_an_unknown_product(db_session):
    shop, other, keg = _keg_shop(db_session)
    for i in range(6):
        _product(db_session, shop, f"Ball lock disconnect gas {i}", price=str(5 + i))
        _product(db_session, shop, f"CO2 regulator {i}", path="CO2 > Redukčné ventily", price=str(40 + i))
    for i in range(4):
        _product(db_session, shop, f"Chemipro OXI {i} kind", path="Sanitácia", price="9")
    assert len(goes_with(db_session, keg.id, limit=2)) == 2
    assert len(goes_with(db_session, keg.id)) == 3  # one of each kind there is
    with pytest.raises(ProductNotFound):
        goes_with(db_session, 999999)


# ----------------------------------------------------------------------
# Near-duplicates: one of each kind, and the same thing only once
# ----------------------------------------------------------------------


@pytest.mark.parametrize("name, size, key", [
    ("Tesnenie silikónové Tri Clamp 50,5mm (1,5″)", None, "tesnenie silikonove tri clamp"),
    ("Tesnenie silikonove TRI-CLAMP 64mm (2″) 2 ks", None, "tesnenie silikonove tri clamp"),
    ("Chemipro OXI 1000G", "1000G", "chemipro oxi"),
    ("SafAle US-05 11,5 g", None, "safale us"),
    ("Kulový ventil DN25 1″", None, "kulovy ventil"),
])
def test_the_name_compared_has_no_sizes_or_packaging(name, size, key):
    class Row:
        pass
    row = Row()
    row.name, row.package_size = name, size
    assert _name_key(row) == key


def test_a_tri_clamp_gets_one_gasket_and_one_valve(db_session):
    """The owner's 1.5" clamp page showed two near-identical gaskets and two
    near-identical valves: now one of each, and the clamp itself at another
    shop is not offered as "a clamp of the same size"."""
    shop = _supplier(db_session)
    other = _supplier(db_session, "Third Example Shop")
    clamp = _product(db_session, shop, "Nerezová objímka Tri-CLAMP 50,5mm (1,5″)", price="4")
    # The same clamp elsewhere, cheaper: the best-ranked "tri-clamp" candidate.
    same_clamp = _product(db_session, other, "Nerezova objimka TRI-CLAMP 50,5 mm (1,5″)", price="2")
    ferrule = _product(db_session, other, "Tri-Clamp ferrule 50,5mm (1,5″)", price="3")
    gasket = _product(db_session, shop, "Tesnenie silikónové Tri Clamp 50,5mm (1,5″)", price="1")
    gasket_epdm = _product(db_session, shop, "Tesnenie EPDM Tri Clamp 50,5mm (1,5″)", price="1.2")
    gasket_elsewhere = _product(db_session, other, "Tesnenie silikonove Tri Clamp 50,5mm (1,5″)", price="0.9")
    # Two of the shop's own near-identical valves.
    valve = _product(db_session, shop, "Klapkový škrtiaci ventil Tri-Clamp 50,5mm (1,5″) NEREZ", price="25")
    valve_2 = _product(db_session, shop, "Klapkový škrtiaci ventil Tri-Clamp 50,5mm (1,5″) NEREZ, plastové madlo",
                       price="27")
    _product(db_session, shop, "Tesnenie silikónové Tri Clamp 64mm (2″)", price="1")
    assert {gasket.taxonomy_subcategory, gasket_epdm.taxonomy_subcategory} == {"seals"}
    assert {valve.taxonomy_subcategory, valve_2.taxonomy_subcategory} == {"valves"}
    assert ferrule.taxonomy_subcategory == "tri-clamp"

    picks = goes_with(db_session, clamp.id)
    assert [p.product.id for p in picks] == [ferrule.id, gasket.id, valve.id]
    kinds = [p.product.taxonomy_subcategory for p in picks]
    assert len(kinds) == len(set(kinds))
    assert not {same_clamp.id, gasket_epdm.id, gasket_elsewhere.id, valve_2.id} & {p.product.id for p in picks}


def test_a_keg_gets_one_coupler_one_seal_kit_and_one_sanitiser(db_session):
    shop, other, keg = _keg_shop(db_session)
    gas = _product(db_session, shop, "Ball lock disconnect gas", price="7")
    _product(db_session, shop, "Ball lock disconnect liquid", price="8")
    _product(db_session, other, "Ball lock disconnect gas", price="6")
    _product(db_session, shop, "CO2 regulator dual gauge", path="CO2 > Redukčné ventily", price="45")
    reg = _product(db_session, shop, "CO2 regulator single gauge", path="CO2 > Redukčné ventily", price="35")
    seals = _product(db_session, shop, "O-ring set for Cornelius keg", path="Tesnenia", price="4")
    _product(db_session, other, "O-ring set for Cornelius keg 10 pcs", path="Tesnenia", price="3")
    san = _product(db_session, shop, "Chemipro OXI 1000G", path="Sanitácia", package_size="1000G")
    _product(db_session, other, "Chemipro OXI 500 g", path="Sanitácia")
    _product(db_session, shop, "Star San 250 ml", path="Sanitácia", price="15")
    assert seals.taxonomy_subcategory == "seals"

    picks = goes_with(db_session, keg.id)
    assert [p.product.id for p in picks] == [gas.id, reg.id, seals.id, san.id]
    kinds = [p.product.taxonomy_subcategory for p in picks]
    assert kinds == ["couplers", "co2-regulators", "seals", "cleaners-sanitisers"]
    assert len(picks) <= 8


# ----------------------------------------------------------------------
# The endpoint, and the same product at other shops
# ----------------------------------------------------------------------


def test_goes_with_endpoint(client, db_session):
    shop, other, keg = _keg_shop(db_session)
    ball = _product(db_session, shop, "Ball lock disconnect gas", price="7",
                    image_url="https://shop.example/ball.jpg")
    body = client.get(f"/supplier-products/{keg.id}/goes-with").json()
    assert body == [{
        "id": ball.id, "name": "Ball lock disconnect gas", "supplier_id": shop.id,
        "manufacturer": None, "price": "7.00", "currency": "EUR", "package_size": None,
        "package_unit": None, "in_stock": True, "image_url": "https://shop.example/ball.jpg",
        "image_local_path": None, "taxonomy_subcategory": "couplers",
        "reason": "Taps the keg · fits Ball lock", "source": "map",
    }]
    assert client.get(f"/supplier-products/{keg.id}/goes-with", params={"limit": 0}).status_code == 422
    assert client.get("/supplier-products/999999/goes-with").status_code == 404


def test_the_same_product_elsewhere_ignores_accents_and_other_kinds(client, db_session):
    shop, other, _ = _keg_shop(db_session)
    malt = _product(db_session, shop, "Slad plzeňský 1kg", category="fermentable", path="Varenie piva > Slady")
    same = _product(db_session, other, "SLAD PLZENSKÝ", category="fermentable")
    # A similar name of another kind is not the same product.
    _product(db_session, other, "Plzeňský pohár 0,5 l")
    body = client.get(f"/supplier-products/{malt.id}/comparisons").json()
    assert [c["id"] for c in body] == [same.id]
    assert "Same kind" in body[0]["match_reasons"]
