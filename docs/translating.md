# Translating HoppyBrew

HoppyBrew is written in English and can show other languages. Slovak and
Czech are complete. A text without a translation is shown in English, so a language can
be added bit by bit. Everybody picks their own in **Settings → Language**.

## Improve a language

The translations are in one file for each language, such as
[`services/nuxt3-shadcn/public/locales/sk.json`](../services/nuxt3-shadcn/public/locales/sk.json):
the English text on the left, the translation on the right.

```json
"Shopping List": "Nákupný zoznam",
"{0} of {1} counted": "Spočítané: {0} z {1}",
"{0} batches": { "one": "{0} várka", "few": "{0} várky", "many": "{0} várky", "other": "{0} várok" }
```

- `{0}` and `{1}` are filled in by the app. Move them where your language needs
  them, or leave one out.
- A count can have a form for each plural of your language. The names are those
  of [`Intl.PluralRules`](https://developer.mozilla.org/docs/Web/JavaScript/Reference/Global_Objects/Intl/PluralRules).
- `{0:t}` translates the value as well, for a word such as "beer".
- Do not change the English side: it is how the app finds the text.
- HoppyBrew talks brewer to brewer. Use the informal form (Slovak and Czech: "ty"), and
  avoid wording that assumes the reader is a man or a woman.

The flavour wheel has two extras, and neither is counted as missing:

- `"Rotten egg##short": "Vajce"` is a shorter name for a segment the full name does
  not fit in. `npx vitest run test/lib/flavoursTranslated.spec.ts` lists the names
  that do not fit.
- `"soapy##synonyms": "mydlo, saponát, šampón"` are words that find a flavour, with a
  comma and a space between them. The part before `##` is the key of the flavour in
  `lib/flavours/data.ts`.

In `services/nuxt3-shadcn`, `node scripts/translations.mjs` shows how far each
language is, and `node scripts/translations.mjs sk components/batch` lists what
one part of the app still lacks.

## Add a language

1. Add it to `LANGUAGES` in `lib/translate.ts`.
2. Create `public/locales/<code>.json` with `{}` and start filling it.
3. Give the language a few words in `TYPED` in `test/lib/flavoursTranslated.spec.ts`.

## In the code

- **Templates:** write plain English. The build finds the texts between tags,
  in titles, labels and placeholders, and in `{{ open ? 'Hide' : 'Show' }}`.
- **Scripts:** wrap what the brewer reads: `tx('Saved')`,
  `tx('{0} of {1}', [done, all])`. Count with `plural(3, 'batch', 'batches')`.
- **Never** wrap a value that is saved or compared, or something a brewer typed.
- An English word with two meanings says which: `tx('Close##alike')`.
- **Stored words** (an ingredient's type or use, a default task) stay English in the
  database and are looked up where they are shown: `{{ tx(hop.use) }}`. List them in
  `BY_VALUE` in `scripts/translations.mjs`.
- **What the server says** (a refusal, a warning on the dashboard) is English. List
  the sentence in `lib/translateServer.ts` and show it with `fromServer(...)`. A test
  fails when the server's wording changes.
- Dates and prices take `uiLocale()` as their locale.
