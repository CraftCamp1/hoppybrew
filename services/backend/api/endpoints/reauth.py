"""The one URL that makes Cloudflare Access ask for the PIN again (#433).

HoppyBrew can be published behind Cloudflare Access, whose session lasts a
fixed time (168 hours on the original install). When it expires the app does
not find out the way a normal website would:

* the PWA service worker answers every navigation from the precached shell, so
  the page loads without Cloudflare ever being consulted and the PIN page is
  never shown;
* every ``fetch('/api/...')`` then gets Access's ``302`` to
  ``<team>.cloudflareaccess.com``, and a cross-origin redirect that carries no
  CORS headers is not something ``fetch`` may follow, so it throws.

The frontend can *diagnose* that (``lib/authFetch.ts``), but it cannot fix it:
only a **top-level navigation** gives Access a chance to intercept the request
and show its login page, and there is no page in the SPA that is safe to
navigate to for that purpose -- the service worker would serve the cached shell
for any of them and nothing would reach Cloudflare.

So this route exists purely as a navigation target that the service worker is
configured to leave alone (``navigateFallbackDenylist: [/^\\/api\\//]`` plus the
``request.mode !== 'navigate'`` condition on the runtime-caching route, both in
``nuxt.config.ts``). The sequence is:

1. the user clicks **Sign in again**; the browser navigates to
   ``/api/reauth?next=/dashboard``;
2. Cloudflare Access intercepts that navigation and shows the PIN page (it
   records ``redirect_url=/api/reauth%3Fnext%3D%2Fdashboard``, measured at the
   edge on 2026-10-24);
3. after the PIN, Access sends the browser back to ``/api/reauth?next=/dashboard``
   and this time the request reaches us;
4. we answer ``302 /dashboard``, and the user is back where they were, signed in.

Step 4 is all this module does. It is deliberately the dumbest route in the
codebase: no database, no token, no state.

**Why it is public.** The navigation carries no ``Authorization`` header -- the
app's JWT lives in ``localStorage`` and only JavaScript can attach it -- so
``main.enforce_authentication`` would answer 401 before Cloudflare ever got a
look in, and the button would appear to do nothing. ``REAUTH_PATH`` is therefore
in ``main._build_public_auth_paths``, under ``/api`` -- the only place
``api/router.py`` is mounted since #378. Nothing is disclosed by that: the
route reads no data and its entire output is a path the caller sent.

**The only spelling that works is ``/api/reauth``.** Bare ``/reauth`` is not a
route, and in the shipped single-container image it never reaches Python at
all: ``asgi.SinglePortApp.is_api_path`` routes only ``/api/**``, ``/health``,
``/openapi.json`` and the docs paths to the API, so ``/reauth`` is treated as a
client-side route and served the SPA shell -- and the service worker would serve
the shell for it anyway, since the denylist only covers ``/api/``. See
``tests/test_single_port_app.py``, which pins both halves of that so the button
is never "tidied up" to the shorter path.
"""

from __future__ import annotations

from urllib.parse import unquote

from fastapi import APIRouter, Query
from fastapi.responses import RedirectResponse

router = APIRouter()

# Registered path, bare. ``main._build_public_auth_paths`` reads this constant
# rather than repeating the string, so the allowlist and the route cannot drift.
REAUTH_PATH = "/reauth"

# Where a request goes when ``next`` is absent, empty or refused. The app's own
# root, never an error page: someone who has just signed in again should land in
# the app, not on a complaint about a query parameter they never typed.
REAUTH_FALLBACK = "/"

# Characters browsers delete from a URL before resolving it, which is what makes
# them dangerous here: ``/\t/evil.com`` is typed as a path but navigated as
# ``//evil.com``, i.e. a protocol-relative URL to another host. Stripping them
# before validating means the string we judge is the string the browser will
# act on.
_STRIPPED = "\t\n\r\x00\x0b\x0c"


def _looks_relative(candidate: str) -> bool:
    """Is this a path inside our own origin, and nothing else?

    One leading slash and no second one. ``//evil.com`` is protocol-relative and
    goes to another host; ``/\\evil.com`` is the same thing to every browser,
    which is why no backslash is tolerated anywhere rather than only in front.
    A scheme (``https:``, ``javascript:``) cannot survive the leading-slash rule
    on its own, but ``/\\/evil.com`` can, so both rules are needed.
    """
    if not candidate.startswith("/"):
        return False
    if candidate.startswith("//"):
        return False
    if "\\" in candidate:
        return False
    return True


def safe_next_path(raw: str | None) -> str:
    """The path to send the browser to: ``raw`` if it is safe, else ``/``.

    An open redirect here would be worth something to an attacker -- the link
    sits on a hostname behind Cloudflare Access, so it carries a trust a bare
    phishing link does not.

    The governing rule is that this function never *edits* a path. It returns
    the value it was given, or it returns ``/``. Anything else means the
    browser is sent somewhere nobody chose: a validator that strips the
    ``\\r\\n`` out of ``/dashboard\\r\\nX-Injected: 1`` and redirects to
    ``/dashboardX-Injected: 1`` has invented a URL, and inventing URLs is how a
    rule that holds for every case in the test file stops holding for the one
    that is not. So:

    1. nothing -> the fallback;
    2. it must contain none of the characters browsers delete from a URL before
       resolving it (see ``_STRIPPED``) and no leading or trailing whitespace.
       Those change what the string *means* in the address bar -- ``/\\t/evil``
       navigates to ``//evil`` -- and a value that needs cleaning up is not a
       value this app produced, so it is refused rather than cleaned;
    3. it must be a relative path (``_looks_relative``);
    4. and it must still be one after percent-decoding, so ``/%2f%2fevil.com``
       and ``/%5cevil.com`` are refused too. Decoding repeats until it settles,
       which closes ``/%252f%252fevil.com``.

    A query string therefore survives exactly as sent
    (``/batches/12?tab=notes``), which is the point of the parameter: putting
    the user back on the page they were reading, open tab and all.
    """
    if not raw:
        return REAUTH_FALLBACK

    # Refuse, never repair. `raw.strip()` catches the leading space in
    # `  //evil.com`, which a browser drops before resolving the URL.
    if any(char in raw for char in _STRIPPED) or raw != raw.strip():
        return REAUTH_FALLBACK

    if not _looks_relative(raw):
        return REAUTH_FALLBACK

    # Decode until it stops changing, judging every intermediate form: a single
    # pass would let a double-encoded slash through, and an undecoded form that
    # is already unsafe is caught above. A decoded form that reintroduces a
    # stripped character (`/%09/evil.com`) is refused on the same grounds.
    seen = raw
    for _ in range(4):
        decoded = unquote(seen)
        if decoded == seen:
            break
        if any(char in decoded for char in _STRIPPED):
            return REAUTH_FALLBACK
        if not _looks_relative(decoded):
            return REAUTH_FALLBACK
        seen = decoded

    return raw


@router.get(
    REAUTH_PATH,
    summary="Return here after signing in to Cloudflare Access",
    response_description="A 302 to the in-app path given by `next`.",
    responses={302: {"description": "Redirect to `next`, or to `/`."}},
    include_in_schema=False,
)
async def reauth(
    next: str | None = Query(
        default=None,
        description=(
            "Where to send the browser afterwards. Must be a path inside this "
            "app, starting with a single '/'. Anything else is ignored and the "
            "user lands on '/'."
        ),
    ),
):
    """Bounce the browser to ``next`` so Access gets to show its login page.

    ``no-store`` matters: this redirect is the tail end of a sign-in, and a
    cached copy of it would send a later visitor to a stale page.
    """
    return RedirectResponse(
        url=safe_next_path(next),
        status_code=302,
        headers={"Cache-Control": "no-store"},
    )
