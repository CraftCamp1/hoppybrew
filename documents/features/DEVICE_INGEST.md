# Device ingest: getting readings from an iSpindel

How a brewing device sends fermentation readings to HoppyBrew, and how to set
one up by hand.

## What it is

One endpoint:

```
POST /api/ingest/ispindel
```

It takes the JSON body the stock iSpindel firmware posts in HTTP ("generic")
service mode, authenticates it with that device's own token, and writes a row
into `fermentation_readings` against the batch the device is assigned to. The
reading history and all four fermentation charts already read that table, so
nothing else had to be built for the readings to appear.

## Setting up a device

1. **Settings -> External Devices -> Add Device.** Name it, choose type
   **iSpindel**, pick the batch it will report into, and say whether the device
   sends gravity as **specific gravity** or **degrees Plato** - match the
   setting on the device itself (see "Units", below; HoppyBrew will not guess).
2. HoppyBrew shows the **server URL and the token, once.** Copy both.
   - The URL must be the server's address **on your home network**, e.g.
     `http://192.168.1.10:3010/api/ingest/ispindel`. A public address behind
     an access proxy such as Cloudflare Access will not work: a device cannot
     sign in to it.
   - The token is stored only as a SHA-256 digest, so it cannot be shown again.
     Lost it? Press **New token**, which also invalidates the old one.
3. On the iSpindel's configuration page: Service Type **HTTP**, Server URL and
   Token as above. Nothing else needs to change.
4. The device card shows **Last reported**. "Never" means no contact yet. The
   batch's fermentation tab names the device feeding it and turns amber when it
   has been quiet for three reporting intervals.
5. **Packaging unassigns it.** Recording a packaging run (**Keg or bottle
   it** on the fermentation page) takes every device off the batch and closes its assignment, because the
   beer has left the fermenter the device measures. Its next post gets the
   `409` below until it is assigned to another batch. While the batch is
   conditioning, its page points out a device that is still assigned.

## Keeping Brewfather as well

An iSpindel has **one** Server URL, so pointing it at HoppyBrew would normally
mean Brewfather stops receiving anything. It does not have to: HoppyBrew can
pass each reading straight on.

1. In Brewfather, open its settings page and enable iSpindel. It gives you a
   **Server Address** and a **Server URL**; joined together they are
   `http://log.brewfather.net/ispindel?id=<your logging id>`. That is the URL
   the device has in it today.
2. In HoppyBrew: **Settings -> External Devices -> Edit** on the device,
   **Forward readings to Brewfather**, paste that URL, Save.
3. Point the device at HoppyBrew (above). Brewfather carries on as before -
   same device, same name, same batch link, because HoppyBrew sends on the
   device's own message with its own `name` field untouched.

The device card then says where it forwards to and what happened to the last
reading: *sent 12:15*, *skipped (under 14 min since 12:15)*, or *failed at
12:15: HTTP 503*.

Things worth knowing:

- **The `id` in that URL is a password**, in the sense that anyone holding it
  can write to your Brewfather account. HoppyBrew stores it, never shows it
  again (the card shows `log.brewfather.net/ispindel?id=...aBc3`) and never
  writes it to a log. To change it, paste a new one; to stop forwarding, tick
  **Stop forwarding to Brewfather**.
- **Only Brewfather's iSpindel URL is accepted.** Any other address is refused,
  so the field cannot be used to make the server call something else. The
  Custom Stream URL (`/stream?id=...`) is refused too: it expects differently
  named fields and would log your gravity with no temperature.
- **Brewfather ignores anything logged less than 15 minutes apart.** HoppyBrew
  holds extra readings back (and says "skipped") rather than sending them.
  Keep the device's update interval at **900**, which is Brewfather's own
  documented minimum. HoppyBrew still stores every reading it receives,
  whatever Brewfather does with them.
- **A forward never affects your reading.** It happens after the reading is
  saved and the device has been answered. If Brewfather is down, slow or
  unreachable, the card says so, one warning is logged, and nothing is retried
  - the next reading is a quarter of an hour away.
- **Forwarding continues even when HoppyBrew cannot store the reading**, for
  example while the device is not assigned to a batch. A gap on this side
  should not cost you your Brewfather history.

## Testing it without a device

```bash
curl -s -X POST http://<server>:<port>/api/ingest/ispindel \
  -H 'Content-Type: application/json' \
  -d '{"name":"iSpindel000","ID":3735928559,"token":"<the token>",
       "angle":55.14,"temperature":21.1,"temp_units":"C","battery":4.05,
       "gravity":1.0121,"interval":900,"RSSI":-47}'
```

A stored reading answers `{"status":"stored","reading_id":...,"batch_id":...}`.

## What it answers, and why

| Situation | Answer |
|---|---|
| Stored | `200 {"status": "stored", ...}` |
| Repeat inside the device's dedupe window | `200 {"status": "ignored", "reason": "..."}` - a repeat is not the device's fault, and fire-and-forget firmware has nowhere to put an error |
| Device is inactive | `200 {"status": "ignored", ...}` |
| Missing, unknown or wrong token | `401 Invalid device token` - the same answer for all four, so the endpoint cannot be used to find out which tokens exist |
| Device is not assigned to a batch | `409`, and the reading is **discarded**. There is nowhere to put it: `fermentation_readings.batch_id` is NOT NULL and every chart queries by it. `last_seen_at` still advances, so the UI says "reporting, but not assigned" |
| Device is not an iSpindel | `409` |
| Too many requests from one source | `429` (`RATE_LIMIT_DEVICE_INGEST`, default `30/minute`) |

## Units

Gravity is interpreted by the device's **declared** unit
(`configuration.gravity_unit`: `sg` or `plato`), never by the size of the
number. The usual shortcut - "below 1.2 must be specific gravity" - is wrong
exactly where it matters: a fully attenuated light beer reads about 1.5-2.5
degrees Plato, which that rule would store as a specific gravity of
1.0015-1.0025 and draw as a finished fermentation at the wrong value. An
unrecognised unit means "already specific gravity", i.e. the number is passed
through rather than transformed wrongly.

Temperature uses the firmware's own `temp_units` (`C`, `F` or `K`) and is stored
in Celsius. Conversions and their cited sources are in
`services/backend/modules/unit_conversions.py`.

The gravity and temperature **as received, with their units**, are kept in the
reading's `raw` column, so a mis-set unit is a recoverable mistake rather than a
corrupted history.

## Duplicates

Two layers, because the obvious one does nothing on its own - the firmware sends
no timestamp, so two posts a second apart would get two different server stamps:

1. The server stamp is truncated to the second, and a partial unique index on
   `(device_id, timestamp)` is the hard guard. This is the layer that holds when
   two requests race.
2. A reading arriving less than `configuration.min_interval_seconds` (default
   30, clamped to 3600) after that device's newest reading is not stored.

The index is **partial** (`WHERE device_id IS NOT NULL`), so hand-entered
readings are completely unaffected - two of those at the same instant stay
legal.

## Security notes

- This is the **only** route reachable without a JWT. Two independent decisions
  make that so: the two path spellings in `main._PUBLIC_AUTH_PATHS` (matched by
  equality, never prefix) and the router being registered with no dependency.
  `tests/test_ingest_auth_exception.py` pins both.
- A device token is **not** a JWT and grants nothing anywhere else: presenting
  one to `/api/batches` gets a 401.
- No token is ever logged, and no token is ever stored in `raw`.
- No environment variable is needed for any of this. Device tokens are digests,
  so there is no key to configure. (The old `DEVICE_TOKEN_KEY` and
  `utils/token_encryption.py` were deleted in this release.)

## Readings are lost while HoppyBrew is down

The stock firmware wakes, posts once and sleeps - no queue, no retry. So a
restart costs whatever readings would have arrived during it. At a 15-minute
interval an hour of downtime is four readings out of hundreds and a gravity
curve does not care, but it is a real difference from posting to a hosted
service, and it is the reason `last_seen_at` is surfaced rather than left in the
database. A store-and-forward buffer would need custom firmware and is not
planned.

## Not built

The Brewfather readings *importer* (pulling readings Brewfather already has
into HoppyBrew), the Home Assistant entity bridge (which is how Inkbirds would
be read), and server-side recalibration of stored readings from their stored
`angle`. The last one is possible because `raw.angle` is kept; see the status
note.
