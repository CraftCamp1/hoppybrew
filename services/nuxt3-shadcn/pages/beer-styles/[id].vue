<script setup lang="ts">
/**
 * Style Detail Page
 * Shows full information about a specific style.
 *
 * What a style shows follows its drink (lib/beverageTypes.ts). A cider style
 * has no IBU and no colour, so it has no glass preview, no recommended glass
 * and no IBU, SRM or EBC figure, where a beer style with none of those says
 * "N/A". A style HoppyBrew holds only the numbers of (the BJCP cider and
 * perry styles) says so and links to the full description on the source's
 * own site.
 */

import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import { DEFAULT_BEVERAGE_TYPE, beverageHasFigure, beverageTypeOf } from '@/lib/beverageTypes'

import { formatStyleGravityRange } from '@/composables/beerStyleList'
import { styleSourceAbbr, styleSourceColor } from '@/composables/styleSource'
import { onRefused, refusedAs } from '@/composables/useApi'
import { useBeerStyles } from '@/composables/useBeerStyles'
import { formatDate } from '@/lib/dates'
import type { BeerStyle, StyleGuidelineSource } from '~/types/beer-style'
import { ebcToSrmOrNull as ebcToSrm } from '@/lib/colour'
import { NO_COLOUR, srmColour } from '@/lib/beerColor'
import { errorMessage } from '@/lib/errors'
import { safeExternalUrl } from '@/lib/safeUrl'
import { tx } from '@/lib/translate'

definePageMeta({
    layout: 'default',
})

const route = useRoute()
const router = useRouter()
const {
    fetchStyle: requestStyle,
    fetchGuidelineSources,
    setFactCheck: requestFactCheck,
} = useBeerStyles()

const loading = ref(true)
const error = ref('')
const style = ref<BeerStyle | null>(null)
const sourceName = ref('')
// The badge is coloured by the source's abbreviation ("BA"), not by the name
// it shows ("Brewers Association 2026"): see composables/styleSource.ts.
const sourceAbbr = ref('')

// Glass type mapping based on beer style name/category
const getGlassType = (styleName: string, category?: string): string => {
    const name = styleName?.toLowerCase() || ''
    const cat = category?.toLowerCase() || ''

    // Wheat beers → Weizen glass
    if (name.includes('weizen') || name.includes('weissbier') || name.includes('witbier') ||
        name.includes('wheat') || name.includes('hefeweizen') || name.includes('dunkelweizen') ||
        name.includes('kristallweizen') || cat.includes('wheat')) {
        return 'weizen'
    }

    // Pilsners and light lagers → Pilsner glass
    if (name.includes('pilsner') || name.includes('pils') || name.includes('pilsen') ||
        name.includes('helles') || name.includes('light lager') || name.includes('pale lager') ||
        name.includes('bohemian') || (name.includes('czech') && (name.includes('lager') || name.includes('pils')))) {
        return 'pilsner'
    }

    // Belgian strong ales, Tripels, Quads → Goblet/Chalice
    if (name.includes('tripel') || name.includes('quadrupel') || name.includes('quad') ||
        name.includes('belgian strong') || name.includes('belgian dark') || name.includes('belgian golden') ||
        name.includes('dubbel') || name.includes('abbey') || name.includes('trappist') ||
        (cat.includes('belgian') && (name.includes('strong') || name.includes('ale')))) {
        return 'goblet'
    }

    // Belgian ales, Sours → Tulip
    if (name.includes('saison') || name.includes('farmhouse') || name.includes('biere de garde') ||
        name.includes('sour') || name.includes('lambic') || name.includes('gueuze') || name.includes('gose') ||
        name.includes('flanders') || name.includes('fruit beer') || name.includes('belgian pale') ||
        name.includes('belgian blonde') || name.includes('wild ale')) {
        return 'tulip'
    }

    // IPAs → IPA glass
    if (name.includes('ipa') || name.includes('india pale') || name.includes('american pale') ||
        name.includes('double ipa') || name.includes('imperial ipa') || name.includes('session ipa') ||
        name.includes('hazy') || name.includes('neipa') || name.includes('new england')) {
        return 'ipa'
    }

    // Stouts and Porters → Stout glass
    if (name.includes('stout') || name.includes('porter') || name.includes('schwarzbier') ||
        name.includes('black ale') || name.includes('dark ale') || name.includes('imperial stout')) {
        return 'stout'
    }

    // Barleywines, Imperial/High ABV → Snifter
    if (name.includes('barleywine') || name.includes('barley wine') || name.includes('old ale') ||
        name.includes('imperial') || name.includes('strong ale') || name.includes('eisbock') ||
        name.includes('doppelbock') || name.includes('wheatwine')) {
        return 'snifter'
    }

    // Kölsch, Altbier → Stange
    if (name.includes('kolsch') || name.includes('kölsch') || name.includes('altbier') ||
        (name.includes('alt') && cat.includes('german'))) {
        return 'stange'
    }

    // Scottish/Scotch ales → Tulip (closest to thistle)
    if (name.includes('scotch') || name.includes('scottish') || name.includes('wee heavy')) {
        return 'tulip'
    }

    // German lagers, Bocks, Märzen → Mug/Stein
    if (name.includes('bock') || name.includes('märzen') || name.includes('marzen') ||
        name.includes('oktoberfest') || name.includes('festbier') || name.includes('vienna') ||
        name.includes('dunkel') || name.includes('rauchbier') || name.includes('kellerbier') ||
        (cat.includes('german') && name.includes('lager'))) {
        return 'mug'
    }

    // British ales → Pint (nonic)
    if (name.includes('bitter') || name.includes('esb') || name.includes('mild') ||
        name.includes('brown ale') || name.includes('english') || name.includes('british') ||
        name.includes('nut brown') || name.includes('amber ale') || name.includes('red ale') ||
        cat.includes('english') || cat.includes('british')) {
        return 'pint'
    }

    // American ales → IPA glass (versatile)
    if (name.includes('american') || name.includes('cream ale') || name.includes('blonde ale') ||
        cat.includes('american')) {
        return 'ipa'
    }

    // Default to pint glass
    return 'pint'
}

// What the style's drink has figures for: a cider has no IBU and no colour.
const hasIbu = computed(() => beverageHasFigure(style.value?.beverage_type, 'ibu'))
const hasColour = computed(() => beverageHasFigure(style.value?.beverage_type, 'colour'))
// The badge says what the style is for when that is not a beer, as on a batch.
const showBeverageType = computed(
    () => beverageTypeOf(style.value?.beverage_type) !== DEFAULT_BEVERAGE_TYPE
)

// Glass type for this style
const recommendedGlass = computed(() => {
    if (!style.value) return 'pint'
    return getGlassType(style.value.name, style.value.subcategory)
})

// Get array of SRM colors for the style's range
const colorRangeGlasses = computed(() => {
    if (!style.value) return [{ color: NO_COLOUR, srm: null }]

    const minSrm = style.value.color_min_srm ?? (style.value.color_min_ebc ? ebcToSrm(style.value.color_min_ebc) : null)
    const maxSrm = style.value.color_max_srm ?? (style.value.color_max_ebc ? ebcToSrm(style.value.color_max_ebc) : null)

    // If no color data, show single grey glass
    if (minSrm === null && maxSrm === null) {
        return [{ color: NO_COLOUR, srm: null }]
    }

    // If only one value, use it for both
    const effectiveMin = minSrm ?? maxSrm!
    const effectiveMax = maxSrm ?? minSrm!
    const range = effectiveMax - effectiveMin

    // Determine how many glasses to show based on range
    if (range <= 3) {
        // Narrow range: show 1 glass with average color
        const avgSrm = Math.round((effectiveMin + effectiveMax) / 2)
        return [{ color: srmColour(avgSrm), srm: avgSrm }]
    } else if (range <= 10) {
        // Medium range: show 3 glasses
        const midSrm = Math.round((effectiveMin + effectiveMax) / 2)
        return [
            { color: srmColour(effectiveMin), srm: Math.round(effectiveMin) },
            { color: srmColour(midSrm), srm: midSrm },
            { color: srmColour(effectiveMax), srm: Math.round(effectiveMax) }
        ]
    } else {
        // Wide range: show 5 glasses
        const step = range / 4
        return [
            { color: srmColour(effectiveMin), srm: Math.round(effectiveMin) },
            { color: srmColour(effectiveMin + step), srm: Math.round(effectiveMin + step) },
            { color: srmColour(effectiveMin + step * 2), srm: Math.round(effectiveMin + step * 2) },
            { color: srmColour(effectiveMin + step * 3), srm: Math.round(effectiveMin + step * 3) },
            { color: srmColour(effectiveMax), srm: Math.round(effectiveMax) }
        ]
    }
})

// EBC <-> SRM: lib/colour.ts, shared with the style list (#427).

const formatRange = (min: number | null | undefined, max: number | null | undefined, suffix = ''): string => {
    if (min === null || min === undefined) min = null
    if (max === null || max === undefined) max = null
    if (min === null && max === null) return 'N/A'
    if (min !== null && max !== null) return `${min}-${max}${suffix}`
    if (min !== null) return `${min}+${suffix}`
    if (max !== null) return `0-${max}${suffix}`
    return 'N/A'
}

// "Source: Brewers Association 2026 Beer Style Guidelines" reads as something
// a brewer can decide whether to click; a bare "Source" did not (#438). A
// style with no stored link says nothing at all rather than offering a dead
// one.
const hasStyleCode = computed(() => {
    const code = (style.value?.style_code || '').trim()
    return code !== '' && code.toLowerCase() !== 'none'
})

// The link itself: only a web address (release phase 4). source_url comes
// from the style scrapers and imports, and a javascript: address in an href
// runs on click.
const sourceHref = computed(() => safeExternalUrl(style.value?.source_url))

// "bjcp.org": where the link goes, for the sentence that sends a reader there.
const sourceHost = computed(() => {
    try {
        return new URL(sourceHref.value || '').hostname.replace(/^www\./, '')
    } catch {
        return ''
    }
})

const sourceSite = computed(() => sourceHost.value || tx('its own site'))

const sourceLinkLabel = computed(() => {
    if (sourceName.value && sourceName.value !== 'Unknown') {
        // "BJCP Cider 2025 Style Guidelines": only a beer style's are beer guidelines.
        return showBeverageType.value
            ? tx('{0} Style Guidelines', [sourceName.value])
            : tx('{0} Beer Style Guidelines', [sourceName.value])
    }
    return sourceHost.value || tx('the original guideline')
})

// Fetch style details
async function fetchStyle() {
    try {
        loading.value = true
        style.value = await requestStyle(route.params.id as string).catch(
            refusedAs(tx('Style not found'))
        )

        // Fetch source name
        if (style.value.guideline_source_id) {
            // A refused list leaves the source unnamed, as before.
            const sources: StyleGuidelineSource[] | null = await fetchGuidelineSources().catch(
                onRefused((): null => null)
            )
            if (sources) {
                const source = sources.find((s) => s.id === style.value.guideline_source_id)
                sourceName.value = source?.name || source?.abbreviation || 'Unknown'
                sourceAbbr.value = source ? styleSourceAbbr(source) : ''
            }
        }
    } catch (e) {
        error.value = errorMessage(e, tx('Failed to load style'))
    } finally {
        loading.value = false
    }
}

onMounted(fetchStyle)

// ── Fact-check / verification (issue #45) ───────────────────────────────────
const factCheckSaving = ref(false)

async function setFactCheck(status: 'draft' | 'verified' | 'disputed') {
    if (!style.value || factCheckSaving.value) return
    factCheckSaving.value = true
    try {
        // A refused change leaves the badge as it was, without a message.
        const updated = await requestFactCheck(style.value.id, status).catch(
            onRefused((): null => null)
        )
        if (updated) style.value = updated
    } catch (e) {
        console.error('Failed to update fact-check status:', e)
    } finally {
        factCheckSaving.value = false
    }
}

function factCheckBadgeClass(status?: string): string {
    if (status === 'verified') return 'bg-good text-good-foreground'
    if (status === 'disputed') return 'bg-bad text-bad-foreground'
    return 'bg-muted text-muted-foreground'
}

function factCheckLabel(status?: string): string {
    if (status === 'verified') return tx('Verified')
    if (status === 'disputed') return tx('Disputed')
    return tx('Draft')
}

// Description sections
const descriptionSections = computed(() => {
    if (!style.value) return []
    const sections: { title: string; content: string; icon: string }[] = []

    if (style.value.overall_impression) {
        sections.push({ title: tx('Overall Impression'), content: style.value.overall_impression, icon: 'lucide:star' })
    }
    if (style.value.aroma) {
        sections.push({ title: tx('Aroma'), content: style.value.aroma, icon: 'lucide:wind' })
    }
    if (style.value.appearance) {
        sections.push({ title: tx('Appearance'), content: style.value.appearance, icon: 'lucide:eye' })
    }
    if (style.value.flavor) {
        sections.push({ title: tx('Flavor'), content: style.value.flavor, icon: 'lucide:utensils' })
    }
    if (style.value.mouthfeel) {
        sections.push({ title: tx('Mouthfeel'), content: style.value.mouthfeel, icon: 'lucide:droplets' })
    }
    if (style.value.comments) {
        sections.push({ title: tx('Comments'), content: style.value.comments, icon: 'lucide:message-square' })
    }
    if (style.value.history) {
        sections.push({ title: tx('History'), content: style.value.history, icon: 'lucide:clock' })
    }
    if (style.value.ingredients) {
        sections.push({ title: tx('Characteristic Ingredients'), content: style.value.ingredients, icon: 'lucide:package' })
    }
    if (style.value.comparison) {
        sections.push({ title: tx('Style Comparison'), content: style.value.comparison, icon: 'lucide:git-compare' })
    }
    if (style.value.examples) {
        sections.push({ title: tx('Commercial Examples'), content: style.value.examples, icon: 'lucide:beer' })
    }
    if (style.value.description && sections.length === 0) {
        sections.push({ title: tx('Description'), content: style.value.description, icon: 'lucide:file-text' })
    }

    return sections
})
</script>

<template>
    <div class="w-full py-6 space-y-6">
        <!-- Back button -->
        <Button variant="ghost" class="gap-2" @click="router.push('/beer-styles')">
            <Icon name="lucide:arrow-left" class="w-4 h-4" />
            Back to Styles
        </Button>

        <!-- Loading -->
        <div v-if="loading" class="flex items-center justify-center py-12">
            <Icon name="lucide:loader-2" class="w-8 h-8 animate-spin text-muted-foreground" />
        </div>

        <!-- Error -->
        <Alert v-else-if="error" variant="destructive">
            <Icon name="lucide:alert-circle" class="w-4 h-4" />
            <AlertTitle>Error</AlertTitle>
            <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <!-- Content -->
        <template v-else-if="style">
            <!-- Header -->
            <div class="space-y-4">
                <!-- Beer Glass Color Preview: not for a drink without a colour figure -->
                <div v-if="hasColour" class="flex items-center justify-center gap-4 py-4" data-testid="style-glasses">
                    <div v-for="(glass, index) in colorRangeGlasses" :key="index" class="flex flex-col items-center">
                        <BeerGlass :glass-type="recommendedGlass" :fill-color="glass.color" :size="80" />
                        <span class="text-xs text-muted-foreground mt-1">{{ glass.srm !== null ? `SRM ${glass.srm}` :
                            'Color N/A' }}</span>
                    </div>
                </div>

                <div class="flex items-start justify-between">
                    <div>
                        <!-- Below lg the badges wrap under a long name instead of
                             squeezing it into a narrow column (#180). -->
                        <div class="flex flex-wrap lg:flex-nowrap items-center gap-x-3 gap-y-2">
                            <h1 class="text-3xl font-bold">{{ style.name }}</h1>
                            <BeverageTypeBadge v-if="showBeverageType" :type="style.beverage_type" />
                            <Badge
                                :class="styleSourceColor(sourceAbbr)"
                                data-testid="style-source-badge"
                            >
                                {{ sourceName }}
                            </Badge>
                            <Badge :class="factCheckBadgeClass(style.fact_check_status)">
                                {{ factCheckLabel(style.fact_check_status) }}
                            </Badge>
                        </div>
                        <!-- Where this style is written down (#438) -->
                        <a
                            v-if="sourceHref" :href="sourceHref" target="_blank"
                            rel="noopener noreferrer" data-testid="style-source-link"
                            class="mt-2 inline-flex items-center gap-1.5 text-sm text-primary hover:underline">
                            <Icon name="lucide:external-link" class="w-4 h-4 shrink-0" />
                            <span>Source: {{ sourceLinkLabel }}</span>
                        </a>

                        <!-- Provenance + fact-check controls (#45) -->
                        <div class="mt-2 flex flex-wrap items-center gap-2 text-xs">
                            <span v-if="style.verified_at" class="text-muted-foreground">
                                Verified{{ style.verified_by ? ` by ${style.verified_by}` : '' }}
                                · {{ formatDate(style.verified_at) }}
                            </span>
                            <div class="flex items-center gap-1">
                                <Button
                                    size="sm" variant="outline" :disabled="factCheckSaving"
                                    @click="setFactCheck('verified')">Mark verified</Button>
                                <Button
                                    size="sm" variant="ghost" :disabled="factCheckSaving"
                                    @click="setFactCheck('disputed')">Dispute</Button>
                                <Button
                                    v-if="style.fact_check_status !== 'draft'" size="sm" variant="ghost"
                                    :disabled="factCheckSaving" @click="setFactCheck('draft')">Reset</Button>
                            </div>
                        </div>
                        <!-- An older import wrote the string "None" into
                             style_code for every Brewers Association style, so
                             the page printed "None" under the title. The
                             refresh clears it; this keeps it off the page in
                             the meantime (#438). -->
                        <p v-if="hasStyleCode" class="text-lg text-muted-foreground">
                            {{ style.style_code }}
                        </p>
                        <p v-if="style.subcategory" class="text-muted-foreground">
                            Category: {{ style.subcategory }}
                        </p>
                        <p v-if="hasColour" class="text-sm text-muted-foreground mt-1">
                            <span class="inline-flex items-center gap-1">
                                <Icon name="lucide:wine" class="w-4 h-4" />
                                Recommended glass: <span class="capitalize font-medium">{{ recommendedGlass }}</span>
                            </span>
                        </p>
                    </div>
                </div>
            </div>

            <!-- Vital Statistics -->
            <Card>
                <CardHeader>
                    <CardTitle class="flex items-center gap-2">
                        <Icon name="lucide:bar-chart-3" class="w-5 h-5 text-extra" />
                        Vital Statistics
                    </CardTitle>
                </CardHeader>
                <CardContent>
                    <div
                        class="grid grid-cols-2 md:grid-cols-3 gap-6"
                        :class="hasIbu || hasColour ? 'lg:grid-cols-6' : ''" data-testid="style-vital-statistics">
                        <div class="space-y-1">
                            <div class="text-sm text-muted-foreground">OG</div>
                            <div class="text-2xl font-bold">{{ formatStyleGravityRange(style.og_min, style.og_max) }}</div>
                        </div>
                        <div class="space-y-1">
                            <div class="text-sm text-muted-foreground">FG</div>
                            <div class="text-2xl font-bold">{{ formatStyleGravityRange(style.fg_min, style.fg_max) }}</div>
                        </div>
                        <div class="space-y-1">
                            <div class="text-sm text-muted-foreground">ABV</div>
                            <div class="text-2xl font-bold">{{ formatRange(style.abv_min, style.abv_max, '%') }}</div>
                        </div>
                        <div v-if="hasIbu" class="space-y-1">
                            <div class="text-sm text-muted-foreground">IBU</div>
                            <div class="text-2xl font-bold">{{ formatRange(style.ibu_min, style.ibu_max) }}</div>
                        </div>
                        <div v-if="hasColour" class="space-y-1">
                            <div class="text-sm text-muted-foreground">SRM</div>
                            <div class="text-2xl font-bold">{{ formatRange(style.color_min_srm, style.color_max_srm) }}
                            </div>
                        </div>
                        <div v-if="hasColour" class="space-y-1">
                            <div class="text-sm text-muted-foreground">EBC</div>
                            <div class="text-2xl font-bold">{{ formatRange(style.color_min_ebc, style.color_max_ebc) }}
                            </div>
                        </div>
                    </div>

                    <!-- Color visualization with beer glasses -->
                    <div v-if="hasColour" class="mt-6 space-y-3">
                        <div class="text-sm text-muted-foreground">Color Range</div>
                        <div class="flex items-end justify-center gap-6 py-4 bg-muted/30 rounded-lg">
                            <div
                                v-for="(glass, index) in colorRangeGlasses" :key="index"
                                class="flex flex-col items-center">
                                <BeerGlass :glass-type="recommendedGlass" :fill-color="glass.color" :size="60" />
                                <span class="text-xs text-muted-foreground mt-2">{{ glass.srm !== null ? `${glass.srm}
                                    SRM` : 'N/A' }}</span>
                            </div>
                        </div>
                        <div class="text-center text-xs text-muted-foreground">
                            {{ colorRangeGlasses[0]?.srm === null ? 'Color data not available' :
                                colorRangeGlasses.length === 1 ? 'Single color' :
                                    colorRangeGlasses.length === 3 ? 'Color range from light to dark' :
                                        'Wide color range showing spectrum' }}
                        </div>
                    </div>
                </CardContent>
            </Card>

            <!-- Description Sections -->
            <div v-if="descriptionSections.length > 0" class="grid gap-4 md:grid-cols-2">
                <Card v-for="section in descriptionSections" :key="section.title">
                    <CardHeader class="pb-2">
                        <CardTitle class="text-base flex items-center gap-2">
                            <Icon :name="section.icon" class="w-4 h-4 text-muted-foreground" />
                            {{ section.title }}
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <p class="text-sm text-muted-foreground whitespace-pre-wrap">{{ section.content }}</p>
                    </CardContent>
                </Card>
            </div>

            <!-- Numbers only, and the source has the rest: say so, and link to it -->
            <Card v-else-if="sourceHref" data-testid="style-description-elsewhere">
                <CardContent class="py-6 flex flex-col items-center gap-3 text-center sm:flex-row sm:text-left">
                    <Icon name="lucide:book-open" class="w-8 h-8 shrink-0 text-muted-foreground" aria-hidden="true" />
                    <p class="text-sm text-muted-foreground sm:flex-1">
                        HoppyBrew holds the numbers of this style.
                        The full description is on {{ sourceSite }}.
                    </p>
                    <Button as-child variant="outline" class="shrink-0">
                        <a :href="sourceHref" target="_blank" rel="noopener noreferrer" data-testid="style-description-link">
                            <Icon name="lucide:external-link" class="w-4 h-4 mr-2" aria-hidden="true" />
                            Read it on {{ sourceSite }}
                        </a>
                    </Button>
                </CardContent>
            </Card>

            <!-- No description available -->
            <Card v-else>
                <CardContent class="py-8 text-center">
                    <Icon name="lucide:file-question" class="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                    <p class="text-muted-foreground">No detailed description available for this style.</p>
                </CardContent>
            </Card>
        </template>
    </div>
</template>
