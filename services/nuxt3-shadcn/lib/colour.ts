/**
 * Colour scales in the browser: the one place a page converts between EBC,
 * SRM and degrees Lovibond (GitHub #427).
 *
 * This mirrors `services/backend/modules/colour.py`, which explains where the
 * numbers come from. Only the scale conversions are mirrored, because a page
 * has to show a style range in the unit the brewer picked without a request
 * per row. Morey's equation is **not** here: computing a beer's colour from a
 * grain bill is the backend's job (`POST /api/calculators/srm`, and recipe
 * metrics), so there is one implementation of it.
 *
 * Both files are tested against the same reference values,
 * `services/backend/tests/fixtures/colour_reference.json`. Before this the
 * frontend alone had three spellings of the EBC/SRM ratio (`* 0.508`,
 * `/ 1.97` and `* 1.97`) in five files.
 */

export type ColourUnit = 'ebc' | 'srm' | 'lovibond'

/** EBC = 1.97 x SRM. */
export const EBC_PER_SRM = 1.97

/** SRM = 1.3546 x degL - 0.76. */
export const LOVIBOND_SLOPE = 1.3546
export const LOVIBOND_OFFSET = 0.76

/**
 * The unit a recipe (and batch) fermentable's `color` is stored in. It is the
 * backend's `STORED_MALT_COLOUR_UNIT`; the shared reference file holds both
 * declarations to the same value. Send it as `color_unit` when a stored colour
 * goes to a calculator, rather than converting it here.
 */
export const STORED_MALT_COLOUR_UNIT: ColourUnit = 'srm'

export function srmToEbc(srm: number): number {
  return srm * EBC_PER_SRM
}

export function ebcToSrm(ebc: number): number {
  return ebc / EBC_PER_SRM
}

export function lovibondToSrm(lovibond: number): number {
  return LOVIBOND_SLOPE * lovibond - LOVIBOND_OFFSET
}

export function srmToLovibond(srm: number): number {
  return (srm + LOVIBOND_OFFSET) / LOVIBOND_SLOPE
}

/** Through SRM, never around it: 10 EBC is 4.31 degL. */
export function ebcToLovibond(ebc: number): number {
  return srmToLovibond(ebcToSrm(ebc))
}

export function lovibondToEbc(lovibond: number): number {
  return srmToEbc(lovibondToSrm(lovibond))
}

/**
 * The same conversions for a value that may not be there. A style with no
 * colour range has none in any unit; `null` in, `null` out, so a page can
 * chain these without guarding each call.
 */
export function ebcToSrmOrNull(ebc: number | null | undefined): number | null {
  return typeof ebc === 'number' && Number.isFinite(ebc) ? ebcToSrm(ebc) : null
}

export function srmToEbcOrNull(srm: number | null | undefined): number | null {
  return typeof srm === 'number' && Number.isFinite(srm) ? srmToEbc(srm) : null
}

/**
 * A stored colour, in EBC, for display: a recipe or batch fermentable's
 * `color` and a recipe's `est_color` are both SRM (the malt one is
 * `STORED_MALT_COLOUR_UNIT`; `est_color` is Brewfather's recipe `color` and
 * BeerXML's `EST_COLOR`, both SRM). Pages that labelled the stored number
 * "EBC" were showing an SRM figure, about half the EBC one (#427).
 */
export function storedColourToEbc(stored: number | null | undefined): number | null {
  return srmToEbcOrNull(stored)
}

/**
 * A stored colour (SRM: a fermentable's `color`, a recipe's `est_color`) on
 * the scale the brewer reads, `'ebc'` or `'srm'` (the Settings colour unit,
 * `useColourUnit`). `null` in, `null` out. The recipe page, the recipe list
 * and the ingredient dialog all show colour through this, so a brewer who
 * picked SRM never sees an EBC figure there.
 */
export function storedColourIn(
  stored: number | null | undefined,
  unit: 'ebc' | 'srm'
): number | null {
  if (typeof stored !== 'number' || !Number.isFinite(stored)) return null
  return unit === 'srm' ? stored : srmToEbc(stored)
}
