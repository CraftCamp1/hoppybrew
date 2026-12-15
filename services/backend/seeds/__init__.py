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
    from .starter_library import add_missing as starter_library

    return {
        # Opens its own session.
        "american_ipa": (lambda session: seed_american_ipa_recipe(), "One example recipe"),
        # A fresh database gets it from migration 0095; this adds what is
        # missing on an existing install.
        "starter_library": (
            starter_library,
            "The generic starter library: adds the entries not there yet",
        ),
        # Opt-in only: third-party links, and named commercial strains with
        # their labs' product codes. Neither runs on a fresh install.
        "references": (seed_references, "8 reference links"),
        "yeast_strains": (seed_yeast_strains, "12 commercial yeast strains (lab names and codes)"),
        # Takes ``--remove`` (python -m seeds demo --remove).
        "demo": (demo, "A made-up demo brewery; --remove deletes exactly it"),
    }
