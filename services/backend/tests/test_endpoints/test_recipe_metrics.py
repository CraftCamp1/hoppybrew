"""
Regression tests for recipe metric calculation (api.endpoints.recipes).

These guard the IBU call site, which was silently broken: it called
calculate_ibu_tinseth with wrong keyword names, raising TypeError that the
surrounding `except (TypeError, ValueError): continue` swallowed — so IBU was
never computed. The test asserts a boil-hop recipe yields IBU > 0.
"""

from types import SimpleNamespace

from api.endpoints.recipes import _calculate_recipe_metrics


def _hop(alpha, amount_g, time_min, use="boil"):
    # amount is in grams (Brewfather convention), matching the endpoint.
    return SimpleNamespace(alpha=alpha, amount=amount_g, time=time_min, use=use)


def _recipe(og=1.050, fg=1.010, hops=None, fermentables=None):
    return SimpleNamespace(
        og=og,
        fg=fg,
        hops=hops or [],
        fermentables=fermentables or [],
    )


def test_boil_hops_produce_positive_ibu():
    recipe = _recipe(hops=[_hop(12.0, 28.0, 60)])  # ~1 oz, 12% AA, 60 min
    metrics = _calculate_recipe_metrics(
        recipe, target_batch_size=20.0, boil_volume=23.0
    )
    assert metrics.ibu is not None
    assert metrics.ibu > 0
    # Sanity: a single ~1oz 12% 60-min addition in ~23 L sits in a plausible range.
    assert 10 < metrics.ibu < 120


def test_more_hops_means_more_ibu():
    one = _calculate_recipe_metrics(
        _recipe(hops=[_hop(12.0, 28.0, 60)]), 20.0, 23.0
    )
    two = _calculate_recipe_metrics(
        _recipe(hops=[_hop(12.0, 28.0, 60), _hop(12.0, 28.0, 60)]), 20.0, 23.0
    )
    assert two.ibu > one.ibu


def test_dry_hops_do_not_contribute_ibu():
    # 'dry hop' is not a boil-utilization use → no IBU.
    metrics = _calculate_recipe_metrics(
        _recipe(hops=[_hop(12.0, 50.0, 0, use="dry hop")]), 20.0, 23.0
    )
    assert metrics.ibu is None


def test_the_boil_volume_does_not_enter_the_ibu():
    """IBU is over the batch volume, as Brewfather computes it (#454).

    It used to be divided by the pre-boil volume -- and was skipped without
    one -- which put every boil-only recipe 20-44 % below Brewfather's figure.
    """
    recipe = _recipe(hops=[_hop(12.0, 28.0, 60)])
    without = _calculate_recipe_metrics(recipe, 20.0, boil_volume=None)
    with_boil = _calculate_recipe_metrics(recipe, 20.0, boil_volume=23.0)
    assert without.ibu is not None
    assert without.ibu == with_boil.ibu


def test_no_batch_size_skips_ibu():
    metrics = _calculate_recipe_metrics(
        _recipe(hops=[_hop(12.0, 28.0, 60)]), None, boil_volume=23.0
    )
    assert metrics.ibu is None


def test_abv_is_computed_from_og_fg():
    metrics = _calculate_recipe_metrics(_recipe(), 20.0, 23.0)
    assert metrics.abv is not None
    assert metrics.abv > 0
