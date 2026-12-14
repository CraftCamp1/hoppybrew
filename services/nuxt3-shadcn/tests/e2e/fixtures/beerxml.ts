/**
 * BeerXML documents for the import specs.
 *
 * Every element the import page's preview reads is present, down to the
 * fermentable's NOTES: the preview indexes into each of them without checking,
 * so a file that leaves one out is not previewed at all. That is a limit of the
 * page, not of BeerXML; `beerXmlFileWithoutNotes` and the fixme in
 * beerxml-import.spec.ts record it.
 */

export interface BeerXmlRecipe {
  name: string
  hop?: string
  fermentable?: string
  yeast?: string
}

const recipeXml = ({
  name,
  hop = 'Cascade',
  fermentable = 'Pale Malt',
  yeast = 'US-05',
}: BeerXmlRecipe): string => `  <RECIPE>
    <NAME>${name}</NAME>
    <VERSION>1</VERSION>
    <TYPE>All Grain</TYPE>
    <BREWER>E2E Importer</BREWER>
    <BATCH_SIZE>19.0</BATCH_SIZE>
    <BOIL_SIZE>25.0</BOIL_SIZE>
    <BOIL_TIME>60.0</BOIL_TIME>
    <EFFICIENCY>72.0</EFFICIENCY>
    <HOPS>
      <HOP>
        <NAME>${hop}</NAME>
        <VERSION>1</VERSION>
        <ALPHA>7.5</ALPHA>
        <AMOUNT>0.050</AMOUNT>
        <USE>Boil</USE>
        <TIME>60.0</TIME>
      </HOP>
    </HOPS>
    <FERMENTABLES>
      <FERMENTABLE>
        <NAME>${fermentable}</NAME>
        <VERSION>1</VERSION>
        <TYPE>Grain</TYPE>
        <AMOUNT>5.0</AMOUNT>
        <YIELD>80.0</YIELD>
        <COLOR>4.0</COLOR>
        <NOTES>Base malt</NOTES>
      </FERMENTABLE>
    </FERMENTABLES>
    <MISCS/>
    <YEASTS>
      <YEAST>
        <NAME>${yeast}</NAME>
        <VERSION>1</VERSION>
        <TYPE>Ale</TYPE>
        <FORM>Dry</FORM>
        <AMOUNT>0.011</AMOUNT>
        <ATTENUATION>77.0</ATTENUATION>
      </YEAST>
    </YEASTS>
    <STYLE>
      <NAME>American Pale Ale</NAME>
      <VERSION>1</VERSION>
      <CATEGORY>Pale American Ale</CATEGORY>
      <CATEGORY_NUMBER>18</CATEGORY_NUMBER>
      <STYLE_LETTER>B</STYLE_LETTER>
      <STYLE_GUIDE>BJCP</STYLE_GUIDE>
      <TYPE>Ale</TYPE>
      <OG_MIN>1.045</OG_MIN>
      <OG_MAX>1.060</OG_MAX>
      <FG_MIN>1.010</FG_MIN>
      <FG_MAX>1.015</FG_MAX>
      <IBU_MIN>30</IBU_MIN>
      <IBU_MAX>50</IBU_MAX>
      <COLOR_MIN>5</COLOR_MIN>
      <COLOR_MAX>10</COLOR_MAX>
      <ABV_MIN>4.5</ABV_MIN>
      <ABV_MAX>6.2</ABV_MAX>
      <NOTES>Hoppy and refreshing.</NOTES>
      <PROFILE>Clean, moderate hop aroma.</PROFILE>
    </STYLE>
  </RECIPE>`

/** A BeerXML file holding the given recipes, as an upload for `setInputFiles`. */
export const beerXmlFile = (...recipes: BeerXmlRecipe[]) => ({
  name: 'recipes.xml',
  mimeType: 'text/xml',
  buffer: Buffer.from(
    `<?xml version="1.0" encoding="UTF-8"?>\n<RECIPES>\n${recipes
      .map(recipeXml)
      .join('\n')}\n</RECIPES>\n`
  ),
})

/**
 * A valid BeerXML recipe whose fermentable has no NOTES. BeerXML 1.0 makes
 * that element optional, and exports that have nothing to say leave it out.
 */
export const beerXmlFileWithoutNotes = (name: string) => ({
  name: 'no-notes.xml',
  mimeType: 'text/xml',
  buffer: Buffer.from(
    `<?xml version="1.0" encoding="UTF-8"?>\n<RECIPES>\n${recipeXml({
      name,
    }).replace(/\s*<NOTES>Base malt<\/NOTES>/, '')}\n</RECIPES>\n`
  ),
})

/** Well-formed XML that is not BeerXML: no RECIPE in it. */
export const notBeerXmlFile = () => ({
  name: 'not-a-recipe.xml',
  mimeType: 'text/xml',
  buffer: Buffer.from(
    '<?xml version="1.0"?>\n<INVENTORY><ITEM>Not a recipe</ITEM></INVENTORY>\n'
  ),
})
