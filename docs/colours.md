# Colours

HoppyBrew's colours are named after what they mean, not what they look like.
A page says `bg-warn` or `text-hop`; which colour that is, in the dark and in
the light theme, is decided in one place:
[`assets/css/tailwind.css`](../services/nuxt3-shadcn/assets/css/tailwind.css).

The idea is stout and foam, lit by the beer. The dark theme is a stout, the
light theme is its foam, and the colour comes from what you brew. Both themes
are first-class: every rule below holds in both.

## The names

| Name | Means |
|------|-------|
| `background`, `card`, `muted`, `accent` | The surfaces, from the page to a hovered row |
| `foreground`, `muted-foreground` | Text, and text that matters less |
| `border`, `input` | A quiet line, and the edge of a field |
| `primary` | Pils: the one thing to press, and what is chosen |
| `here` | Amber: where you are (the menu, "now" in a chart) |
| `good`, `warn`, `bad`, `neutral` | How it is going |
| `stage-brewing`, `stage-fermenting`, `stage-conditioning`, `stage-packaging`, `stage-complete` | The stage of a batch, everywhere it is shown |
| `malt`, `hop`, `yeast`, `water`, `extra` | The ingredients |
| `temperature`, `ph` | What is measured. Gravity uses `malt`, pressure uses `water` |

Each meaning has three forms:

- `bg-hop`, `border-hop`, `fill-hop`: the colour itself. `bg-hop/15` is a tint.
- `text-hop`: a shade of it that can be read as words.
- `text-hop-foreground`: the label on a solid `bg-hop`. Always use the two
  together; the label is dark on one colour and white on another.

## Rules

- **Colour is never the only sign.** A stage has its name, a warning its icon.
- **Text has a contrast of at least 4.5:1**, also on a tint of its own colour. The edge of a
  field and a mark in a chart have at least 3:1.
- **Colours that stand next to each other differ for colour-blind readers too**:
  the stages, the ingredients and the lines of a chart were checked as sets.
- **No colours of your own in a page.** No `bg-blue-500` and no `#0ea5e9`.

`test/theme/` checks the contrasts and looks for raw colours, so a mistake
fails the tests.

## The colour of beer

`lib/beerColor.ts` has the only table from SRM to a colour on screen. The glass,
the styles, the malt swatches and the light below all use it.

## The light

A batch fades from the colour of its beer to the colour of its stage
(`batchLight`), and a recipe card glows in the colour of its beer (`glassLight`,
both in `composables/beerLight.ts`). A stout glows garnet, as it does in front
of a lamp. The light belongs on calm, large areas: never behind a chart, a
table or a form. It does not move, and it is off on paper and for readers who
ask their device for more contrast.

## Charts

A chart cannot read the theme file, so `lib/palette.ts` has the same colours as
plain hex. A test compares the two.

## To add or change a colour

1. Change it in `tailwind.css`, in `:root` (light) and in `.dark`.
2. A new meaning also needs its `-foreground` and `-text`, and its name in
   `MEANINGS` in `tailwind.config.js`.
3. If a chart uses it, change `lib/palette.ts` too.
4. Run `npx vitest run test/theme`.
