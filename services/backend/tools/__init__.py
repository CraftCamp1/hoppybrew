"""Commands meant to be run by hand inside the app container.

They are part of the backend image (``COPY services/backend/ .``), so a
maintainer can run them without an admin password or an open API port::

    docker exec hoppybrew-app python -m tools.refresh_beer_styles --dry-run
"""
