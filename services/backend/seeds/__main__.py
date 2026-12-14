"""``python -m seeds``: list the seeds; ``python -m seeds <name> [options]``: run one.

The built-in seeds and the ones plugins register (modules/plugins.py) are
found the same way, so a private add-on's seed runs as
``python -m seeds <its name>`` in the same container.
"""

from __future__ import annotations

import logging
import sys
from typing import List, Optional


def main(argv: Optional[List[str]] = None, *, session_factory=None) -> int:
    from modules.plugins import get_registry

    args = list(sys.argv[1:] if argv is None else argv)
    registry = get_registry()
    if not args or args[0] in ("-h", "--help", "list"):
        print("Seeds (python -m seeds <name>):")
        for seed in registry.seeds():
            source = "" if seed.source == "built-in" else f"  [plugin {seed.source}]"
            print(f"  {seed.name:<20} {seed.description}{source}")
        return 0

    seed = registry.seed(args[0])
    if seed is None:
        print(f"No seed called {args[0]!r}. Run python -m seeds to list them.", file=sys.stderr)
        return 2

    if session_factory is None:
        from database import get_session_local

        session_factory = get_session_local()
    session = session_factory()
    try:
        # Anything after the seed's name goes to the seed itself (``demo
        # --remove``). A seed that takes no options is called as before.
        rest = args[1:]
        result = seed.fn(session, *rest) if rest else seed.fn(session)
    finally:
        session.close()
    print(f"{seed.name}: {result}")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(main())
