"""
Seed scripts for populating the HoppyBrew database.

``python -m seeds`` lists the seeds and ``python -m seeds <name>`` runs one:
the ones below and any a plugin registers (modules/plugins.py).
"""

from typing import Any, Callable, Dict, Tuple

from .seed_american_ipa import seed_american_ipa_recipe

__all__ = ["builtin_seeds", "seed_american_ipa_recipe"]


def builtin_seeds() -> Dict[str, Tuple[Callable[[Any], Any], str]]:
    """The seeds the public app ships, by name: ``(fn(session), description)``."""
    from .demo import run as demo
    from .seed_references import seed_references
    from .seed_yeast_strains import seed_yeast_strains

    return {
        # Opens its own session.
        "american_ipa": (lambda session: seed_american_ipa_recipe(), "One example recipe"),
        "references": (seed_references, "8 reference links"),
        "yeast_strains": (seed_yeast_strains, "12 common yeast strains"),
        # Takes ``--remove`` (python -m seeds demo --remove).
        "demo": (demo, "A made-up demo brewery; --remove deletes exactly it"),
    }
