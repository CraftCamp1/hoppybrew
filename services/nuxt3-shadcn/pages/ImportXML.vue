<template>
  <div class="w-full">
    <!-- Three columns on a wide screen, stacked on a phone. Side by side at
         390px the Import button ends up off the right edge of the screen,
         where it cannot even be tapped. -->
    <div class="flex flex-col gap-6 sm:flex-row sm:items-start sm:gap-8">
      <div>
        <input type="file" @change="handleFileUpload" />
      </div>
      <div>
        <div v-if="recipe && recipe.length">
          <h2>Recipe:</h2>
          <ul>
            <li v-for="(found, index) in recipe" :key="index">
              <label class="flex items-center gap-2 py-2">
                <input
                  v-model="selectedRecipe"
                  type="checkbox"
                  :value="found"
                  class="h-5 w-5"
                />
                {{ found.name }}
              </label>
            </li>
          </ul>
        </div>
        <div v-else>
          <p>No recipe found.</p>
        </div>
      </div>
      <div>
        <p>Import selected recipe:</p>
        <Button :disabled="importing" @click="importRecipe">
          {{ importing ? 'Importing...' : 'Import' }}
        </Button>
      </div>
    </div>

    <div
      v-if="importStatus"
      class="my-4 rounded-lg border p-4"
      :class="
        importStatus.ok
          ? 'border-good/40 bg-good/10'
          : 'border-bad/40 bg-bad/10'
      "
    >
      <p class="font-medium">{{ importStatus.message }}</p>
      <ul v-if="importStatus.errors.length" class="mt-2 list-disc pl-5 text-sm">
        <li v-for="(message, index) in importStatus.errors" :key="index">
          {{ message }}
        </li>
      </ul>
      <NuxtLink
        v-if="importStatus.ok"
        to="/recipes"
        class="mt-2 inline-block text-sm underline"
      >
        Go to recipes
      </NuxtLink>
    </div>
    <div v-if="selectedRecipe.length > 0" class="grid gap-4 lg:grid-cols-3">
      <XMLBeerCard
        v-for="(selected, index) in selectedRecipe"
        :key="index"
        :card="selected"
      />
    </div>
  </div>
</template>

<script>
import { parseBeerXmlPreview, recipeElements } from '~/components/BeerXML/beerxmlPreview'
import { ApiError, uploadRefusalMessage } from '~/composables/useApi'
import { useImports } from '~/composables/useImports'
import { useUploadLimits } from '~/composables/useUploadLimits'
import { tx } from '@/lib/translate'
import { plural } from '@/lib/plural'

const { importBeerXmlFile } = useImports()
const { checkUploadSize } = useUploadLimits()

export default {
  data() {
    return {
      xmlData: null,
      recipe: [],
      selectedRecipe: [],
      importing: false,
      // { ok, message, errors } - the real result from the backend, or null.
      importStatus: null,
    }
  },
  methods: {
    async handleFileUpload(event) {
      const file = event.target.files[0]
      if (file) {
        this.importStatus = null
        this.selectedRecipe = []
        const reader = new FileReader()
        reader.onload = (e) => {
          const xmlContent = e.target.result
          this.xmlData = xmlContent
          this.parseXMLData()
        }
        reader.readAsText(file)
      }
    },
    parseXMLData() {
      // Missing-safe for every element, optional or not (#499): see
      // components/BeerXML/beerxmlPreview.ts.
      this.recipe = parseBeerXmlPreview(this.xmlData)
    },
    /**
     * Build a BeerXML document containing just the selected <RECIPE> nodes.
     *
     * The backend endpoint imports every recipe in the file it is given, so to
     * honour the tick boxes we hand it a document with only those recipes in
     * it. Re-parsed from the text we kept rather than from stored nodes.
     *
     * This re-serialises as UTF-8 from the text FileReader gave us. BeerSmith
     * writes windows-1252, which readAsText misreads - but that happens before
     * this point, so the preview list the user ticked has the same mangling.
     * Fixing it means decoding by the declared encoding on read, which is a
     * separate job from getting the import to land at all.
     */
    buildSelectedBeerXml(indexes) {
      const xmlDoc = new DOMParser().parseFromString(this.xmlData, 'text/xml')
      const recipeNodes = recipeElements(xmlDoc)
      const serializer = new XMLSerializer()
      const selected = indexes
        .filter((i) => recipeNodes[i])
        .map((i) => serializer.serializeToString(recipeNodes[i]))
      return `<?xml version="1.0" encoding="UTF-8"?>\n<RECIPES>\n${selected.join('\n')}\n</RECIPES>`
    },
    async importRecipe() {
      if (!this.selectedRecipe.length) {
        this.importStatus = {
          ok: false,
          message: tx('Tick at least one recipe to import.'),
          errors: [],
        }
        return
      }

      this.importing = true
      this.importStatus = null
      try {
        const indexes = this.selectedRecipe.map((r) => r.xmlIndex)
        const xml = this.buildSelectedBeerXml(indexes)
        // What is sent is the ticked recipes, not the whole file: that is
        // what has to fit under the server's cap (#554).
        const refusal = await checkUploadSize(new Blob([xml]), 'xml_import')
        if (refusal) {
          this.importStatus = { ok: false, message: refusal, errors: [] }
          return
        }
        let payload
        try {
          // Multipart upload of just the ticked recipes (useImports).
          payload = await importBeerXmlFile(xml)
        } catch (error) {
          if (!(error instanceof ApiError)) throw error
          // The server's sentence, a 422's field list read as one, or -- for
          // a 413 with no sentence of its own, a proxy's -- that the file is
          // too large (#554). It used to show "Import failed (HTTP 413)."
          const message = error.body && error.body.message
          this.importStatus = {
            ok: false,
            message: uploadRefusalMessage(
              error.status,
              error.body,
              (typeof message === 'string' && message) ||
                tx('Import failed (HTTP {0}).', [error.status])
            ),
            errors: [],
          }
          return
        }

        const imported = payload?.imported_count ?? 0
        const skipped = payload?.skipped_count ?? 0
        this.importStatus = {
          ok: imported > 0,
          message:
            imported > 0
              ? skipped
                ? tx('Imported {0}, skipped {1}.', [plural(imported, 'recipe'), skipped])
                : tx('Imported {0}.', [plural(imported, 'recipe')])
              : tx('Nothing was imported.'),
          errors: payload?.errors || [],
        }
        if (imported > 0) {
          this.selectedRecipe = []
        }
      } catch (error) {
        console.error(error)
        this.importStatus = {
          ok: false,
          message: tx('Could not reach the server. The import did not happen.'),
          errors: [],
        }
      } finally {
        this.importing = false
      }
    },
  },
}
</script>
