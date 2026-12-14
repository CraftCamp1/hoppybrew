/**
 * The Supplier Management page's "Configure Scraper" dialog: loads the
 * supplier's configuration (or starts from the defaults with its website) and
 * creates or updates it.
 *
 * Extracted from pages/suppliers.vue (#66).
 */
import { ref } from 'vue'
import type { Ref } from 'vue'
import type {
  ScraperConfiguration,
  ScrapingSupplier,
  useSupplierScraper,
} from '~/composables/useSupplierScraper'
import { defaultScraperConfig } from '~/composables/supplierPage'

type SupplierScraper = ReturnType<typeof useSupplierScraper>

export function useSupplierConfigDialog(options: {
  scraper: SupplierScraper
  selectedSupplier: Ref<ScrapingSupplier | null>
}) {
  const { scraper, selectedSupplier } = options
  const { fetchSuppliers, getScraperConfig, createScraperConfig, saveScraperConfig } = scraper

  const showConfigDialog = ref(false)
  const scraperConfig = ref<Partial<ScraperConfiguration>>(defaultScraperConfig(''))
  const configExists = ref(false)

  const openConfigDialog = async (supplier: ScrapingSupplier) => {
    selectedSupplier.value = supplier
    // Try to load existing config
    const existingConfig = await getScraperConfig(supplier.id!)
    if (existingConfig) {
      scraperConfig.value = { ...existingConfig }
      configExists.value = true
    } else {
      // Reset to defaults with supplier URL
      scraperConfig.value = defaultScraperConfig(supplier.website_url)
      configExists.value = false
    }
    showConfigDialog.value = true
  }

  const handleSaveConfig = async () => {
    if (!selectedSupplier.value?.id) return

    const result = configExists.value
      ? await saveScraperConfig(selectedSupplier.value.id, scraperConfig.value)
      : await createScraperConfig(
          selectedSupplier.value.id,
          scraperConfig.value as Parameters<typeof createScraperConfig>[1]
        )

    if (result) {
      showConfigDialog.value = false
      await fetchSuppliers() // Refresh to clear any config error
    }
  }

  return { showConfigDialog, scraperConfig, configExists, openConfigDialog, handleSaveConfig }
}
