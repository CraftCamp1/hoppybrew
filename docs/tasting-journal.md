# The Tasting Journal

**Library > Tasting Journal** is for beers and ciders you drink somewhere else:
on a brewery trip, in a bar, at a friend's. A photo of the bottle, the label or
the tap list is enough for an entry. The name, a comment, a rating, flavours
with how strong they are, and the rest can be added then or days later.

It is made for a phone in one hand and for places without a connection. Only
the person who wrote an entry can see it.

## Before a trip

1. Put HoppyBrew on the phone's home screen and **open it once with a
   connection**. The phone then has the app, and knows whose journal it is.
2. After an update of HoppyBrew, open it once more with a connection, and accept
   the update when the app offers it.
3. Use the **https** address. On a plain `http://` address the journal keeps
   photos too, but a browser does not open the app there without a connection.
4. A private window forgets everything when it closes. The page says so.

On the way, the line at the top says what still waits on the phone. It uploads
by itself **while the app is open**: when the app opens, when a connection comes
back, and every half minute. Before you delete the app or clear the browser's
data, open the journal and see that nothing waits.

## Photos

- **Take a photo** opens the phone's camera. **Choose photos** adds photos taken
  before, several at once, as one drink or a drink each.
- The date comes from the photo, and can be changed. A camera that never had its
  clock set, or a date in the future, is not believed.
- **The place in a photo stays on the phone.** The app copies only the pixels,
  so GPS position, time and phone model are gone before the upload. The server
  does the same again with whatever it is sent.
- JPEG, PNG and WebP. HEIC works where the browser can read it (Safari can);
  elsewhere the page says how to get a JPEG.
- A photo that has been uploaded shows as an icon without a connection. The
  phone keeps only the photos that still wait.

| Limit | |
|---|---|
| A photo, as stored | 2000 pixels on its long side, and a thumbnail of 400 |
| One upload to the API | 15 MB and 64 megapixels; the app sends about 1 MB |
| Photos in one entry | 10 |
| Entries for each person | 10,000 |
| Photos of each person, together | 1 GB, `MAX_JOURNAL_STORAGE_PER_USER` |

## Privacy

- Every query is by the person's own id. An entry or a photo of somebody else is
  a 404, for an administrator too. Whoever runs the server can read its database
  and its files, as with everything in HoppyBrew.
- A viewer may keep a journal: it changes nothing that others see.
- With sign-in switched off there is one journal for everybody. Its entries are
  not shown once sign-in is on, because nobody can say whose they are.
- Deleting an entry deletes its photos. Deleting an account deletes its journal.
- Signing out removes the copy of the list from the phone. What was not uploaded
  yet stays there, and is shown and sent only when the same person signs in
  again. On a phone or computer you share, look that nothing waits first.
- **Download everything**, or one trip, gives a zip: `journal.csv` for a
  spreadsheet, `journal.json` with everything, and the photos.

The photos are files under `journal/` in the `uploads` volume. Back it up
together with the database.

---

The rest of this page is for whoever changes the code.

## Where things are

| What | Where |
|---|---|
| The page, and its parts | `pages/library/journal/index.vue`, `components/journal/` |
| Everything a page needs | `composables/useJournal.ts` |
| Entries: reading, finding, grouping, a trip's sums | `lib/journal/entries.ts` |
| What waits, and what to send next | `lib/journal/queue.ts` |
| IndexedDB, or memory without it | `lib/journal/store.ts` |
| Sending | `lib/journal/sync.ts` |
| A photo's date, turning and shrinking | `lib/journal/photo.ts` |
| Sending on any page of the app | `plugins/journal.client.ts` |
| The API | `services/backend/api/endpoints/journal.py` |
| The rules, the export | `modules/journal_service.py` |
| The files | `modules/journal_photos.py` |

An entry is a row of `tastings` without a batch, so a flavour, a rating or a
date is the same thing in both. `tasting_photos` has the photos. Both came with
migration 0106.

## How nothing gets lost

- **The phone is written first, always.** With and without a connection a change
  goes into the queue in IndexedDB and is sent from there. There is one way to
  save, and it is the safe one.
- **The ids are made on the phone** (UUIDs). `PUT` with the same id again changes
  nothing, so whatever got no answer is sent again.
- **Only our own answer counts.** An entry leaves the queue when the server's
  answer names it. A login page, a hotel's Wi-Fi page and a proxy's error page
  that say "200" or "404" do not.
- **A photo carries its entry's fields**, and the server stores both or neither.
- One change of an entry is one transaction in the database. Two open windows
  take turns with a lock.
- An expired session does not send anybody away from this page: what is written
  is kept, and a line offers to sign in. The request says whose journal it means
  (`for_user`); if somebody else is signed in, the server answers 412.
- When the phone is full, the photo is still in the page's memory, and the page
  offers to save it as a file.
- An entry deleted on one device and changed on another comes back, with the
  change. What somebody wrote is not thrown away.

**API answers are never cached by the service worker**, on this page neither: a
copy of the list is in IndexedDB, by account.
`test/pwa/noRuntimeCache.spec.ts` holds that.

What it does not do: upload while the app is closed (iPhones have no way to), or
merge two texts written in the same box on two devices. The later one stays.
