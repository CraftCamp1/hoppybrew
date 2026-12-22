<script setup lang="ts">
import { beverageHasFigure, beverageNoun } from '~/lib/beverageTypes'
import { errorMessage } from '~/lib/errors'
import { plural } from '~/lib/plural'
/**
 * Style Match Card Component
 * 
 * Shows how well a recipe matches recognized BJCP/BA styles of its drink.
 * Displays percentage match with breakdown by parameter (OG, FG, ABV, IBU, EBC).
 * A drink that has no IBU or colour figure (a cider) gets neither column:
 * its styles have no such range, and the column read as a dash and a "%".
 * 
 * Philosophy: Beer styles are "factual data" - recognized standards.
 * Recipes are "suggestions" - attempts to achieve a style.
 * This component bridges the two with objective comparison.
 */
import {
    Card,
    CardContent,
    CardDescription,
    CardHeader,
    CardTitle,
} from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

interface StyleMatchParameter {
    score: number
    in_range: boolean
    deviation: number
}

type MatchRating =
    | 'excellent'
    | 'good'
    | 'fair'
    | 'weak'
    | 'low_confidence'

interface StyleCharacter {
    recipe: string[]
    style: string[]
    delta: number
    reasons: string[]
}

interface StyleMatch {
    id: number
    name: string
    category?: string
    overall_match: number
    all_in_range: boolean
    is_declared?: boolean
    coverage_score?: number
    confidence_score?: number
    rating?: MatchRating
    character?: StyleCharacter
    parameters: {
        og?: StyleMatchParameter
        fg?: StyleMatchParameter
        abv?: StyleMatchParameter
        ibu?: StyleMatchParameter
        color?: StyleMatchParameter
    }
}

/**
 * One row of `GET /beer-styles/match-detailed`: the match with the style
 * nested under `style`. `fetchMatches` lifts the style's id, name and code to
 * the top level.
 */
type StyleMatchResponse = Omit<StyleMatch, 'id' | 'name' | 'category'> & {
    style?: { id: number; name: string; style_code?: string }
}

interface Props {
    recipeOg?: number | null
    recipeFg?: number | null
    recipeAbv?: number | null
    recipeIbu?: number | null
    recipeEbc?: number | null
    currentStyleName?: string | null
    currentStyleId?: number | null
    // Distinctive character traits detected in the recipe's ingredients
    // (e.g. ['sour']) — cross-checked against each style's own character.
    characterSignals?: string[] | null
    // What the recipe makes ('beer', 'cider'): only styles of that drink are
    // matched. Absent, every style is, as before.
    beverageType?: string | null
    // May this user load styles? A writer gets a link to the Styles page
    // (its "Load styles" button, or its Refresh) when none are loaded; a
    // viewer, text.
    canWrite?: boolean
}

const props = defineProps<Props>()
const emit = defineEmits<{
    (e: 'style-selected', style: StyleMatch): void
}>()

const api = useApi()
const loading = ref(false)
const error = ref<string | null>(null)
const matches = ref<StyleMatch[]>([])
const expanded = ref(false)
const selectedMatch = ref<StyleMatch | null>(null)
// No match at all can mean the styles table is empty (a fresh install before
// "Load styles"), which "No matching styles found" put down to the recipe.
// Asked only when a search comes back empty.
const noStylesLoaded = ref(false)
// ... or that it holds styles, but none of this recipe's drink: an install
// from before the cider styles has beer styles only until its next refresh.
const noStylesOfDrink = ref(false)

async function isEmpty(path: string): Promise<boolean> {
    const response = await api.get<unknown[]>(path)
    return !response.error.value && Array.isArray(response.data.value) && response.data.value.length === 0
}

async function checkStylesLoaded() {
    noStylesLoaded.value = await isEmpty('/beer-styles?limit=1')
    noStylesOfDrink.value =
        !noStylesLoaded.value && !!props.beverageType &&
        (await isEmpty(`/beer-styles?limit=1&beverage_type=${encodeURIComponent(props.beverageType)}`))
}

// The figures this recipe's drink has: a cider has no IBU and no colour.
const showIbu = computed(() => beverageHasFigure(props.beverageType, 'ibu'))
const showColour = computed(() => beverageHasFigure(props.beverageType, 'colour'))
const breakdownColumns = computed(() => 3 + (showIbu.value ? 1 : 0) + (showColour.value ? 1 : 0))

// Fetch style matches
async function fetchMatches() {
    // Skip if we don't have at least some parameters
    if (!props.recipeOg && !props.recipeAbv && !props.recipeIbu) {
        return
    }

    loading.value = true
    error.value = null

    try {
        const params = new URLSearchParams()
        if (props.recipeOg) params.append('og', props.recipeOg.toString())
        if (props.recipeFg) params.append('fg', props.recipeFg.toString())
        if (props.recipeAbv) params.append('abv', props.recipeAbv.toString())
        if (props.recipeIbu) params.append('ibu', props.recipeIbu.toString())
        if (props.recipeEbc) params.append('ebc', props.recipeEbc.toString())
        // Always surface the recipe's own declared style, even if it ranks low.
        if (props.currentStyleId) params.append('declared_style_id', props.currentStyleId.toString())
        // Ingredient-derived character (sour/roast/smoke) disambiguates numeric twins.
        if (props.characterSignals?.length) params.append('character_signals', props.characterSignals.join(','))
        // Only the styles of the recipe's own drink (a cider against cider styles).
        if (props.beverageType) params.append('beverage_type', props.beverageType)
        params.append('limit', '10')

        const response = await api.get<StyleMatchResponse[]>(`/beer-styles/match-detailed?${params.toString()}`)
        if (response.error.value) {
            error.value = response.error.value
        } else {
            // API returns array directly, map to include style name at top level
            const rawMatches = response.data.value || []
            matches.value = rawMatches.map((m) => ({
                id: m.style?.id,
                name: m.style?.name,
                category: m.style?.style_code,
                overall_match: m.overall_match,
                all_in_range: m.all_in_range,
                is_declared: m.is_declared,
                coverage_score: m.coverage_score,
                confidence_score: m.confidence_score,
                rating: m.rating,
                character: m.character,
                parameters: m.parameters
            }))
            noStylesLoaded.value = false
            noStylesOfDrink.value = false
            if (matches.value.length === 0) await checkStylesLoaded()
        }
    } catch (err) {
        error.value = errorMessage(err, 'Failed to fetch style matches')
        console.error('Style match error:', err)
    } finally {
        loading.value = false
    }
}

// Auto-fetch on mount and when props change
watch(
    () => [props.recipeOg, props.recipeFg, props.recipeAbv, props.recipeIbu, props.recipeEbc, props.currentStyleId, (props.characterSignals || []).join(','), props.beverageType],
    () => {
        fetchMatches()
    },
    { immediate: true }
)

// Headline score shown to the user: the confidence composite (folds centrality
// + coverage + range-specificity) rather than raw overall_match, so unrelated
// broad/sparse styles can't all read as a perfect match. Falls back to
// overall_match if an older API response omits confidence_score.
function headlineScore(m: StyleMatch): number {
    return m.confidence_score ?? m.overall_match
}

// Get text color class based on match percentage
function getMatchTextColor(score: number): string {
    if (score >= 90) return 'text-green-600 dark:text-green-400'
    if (score >= 75) return 'text-lime-600 dark:text-lime-400'
    if (score >= 60) return 'text-yellow-600 dark:text-yellow-400'
    if (score >= 40) return 'text-orange-600 dark:text-orange-400'
    return 'text-red-600 dark:text-red-400'
}

// Confidence rating → label + badge styling (issue #47).
const RATING_LABELS: Record<MatchRating, string> = {
    excellent: 'Excellent match',
    good: 'Good match',
    fair: 'Fair match',
    weak: 'Weak match',
    low_confidence: 'Low confidence',
}

function ratingLabel(m: StyleMatch): string {
    return m.rating ? RATING_LABELS[m.rating] : `${Math.round(m.overall_match)}%`
}

function ratingBadgeClass(rating?: MatchRating): string {
    switch (rating) {
        case 'excellent':
            return 'bg-green-600 dark:bg-green-700 text-white'
        case 'good':
            return 'bg-lime-600 dark:bg-lime-700 text-white'
        case 'fair':
            return 'bg-yellow-500 text-black'
        case 'weak':
            return 'bg-orange-500 dark:bg-orange-700 text-white'
        default:
            return 'bg-muted text-muted-foreground'
    }
}

// A high raw % but low confidence (sparse params / broad ranges) is misleading.
function isLowConfidence(m: StyleMatch): boolean {
    return m.rating === 'low_confidence' ||
        (m.confidence_score != null && m.confidence_score < 50)
}

// Format deviation text
function formatDeviation(param: StyleMatchParameter | undefined): string {
    if (!param) return '—'
    if (param.in_range) return 'In range'
    const sign = param.deviation > 0 ? '+' : ''
    return `${sign}${(param.deviation * 100).toFixed(0)}%`
}

// Check if this is the current recipe style
function isCurrentStyle(style: StyleMatch): boolean {
    if (!props.currentStyleName) return false
    return style.name.toLowerCase().includes(props.currentStyleName.toLowerCase())
}

// Clicking a match opens that beer style's page (and still emits for any parent
// that wants to react). match.id is the beer-style id, which /beer-styles/[id]
// fetches directly.
function selectStyle(style: StyleMatch) {
    selectedMatch.value = style
    emit('style-selected', style)
    if (style.id != null) navigateTo(`/beer-styles/${style.id}`)
}

// The recipe's own declared style, if it came back flagged by the API (backend
// guarantees it's present even when it ranks outside the top N). Fall back to a
// name match for older responses that don't send is_declared.
const declaredMatch = computed<StyleMatch | null>(() => {
    const flagged = matches.value.find(m => m.is_declared)
    if (flagged) return flagged
    if (props.currentStyleName) {
        return matches.value.find(m => isCurrentStyle(m)) || null
    }
    return null
})

// The other numeric neighbours ("also consistent with"), declared style removed,
// preserving the backend's confidence ordering.
const otherMatches = computed(() =>
    matches.value.filter(m => m !== declaredMatch.value)
)

// Top match for summary display when there is no declared style.
const topMatch = computed(() => otherMatches.value[0] || matches.value[0] || null)

// Distinctive character traits detected in the recipe's ingredients (props),
// shown as a chip row so the user knows what's influencing the ranking.
const recipeCharacter = computed(() => props.characterSignals || [])

// A character reason is "positive" when it reinforces the style, else a caveat.
function reasonIsPositive(reason: string): boolean {
    return reason.includes('matches')
}

// A plain-language note on how well the recipe fits its declared style.
const declaredFitNote = computed(() => {
    const m = declaredMatch.value
    if (!m) return null
    if (isLowConfidence(m)) {
        return 'Too few comparable vitals to judge the fit confidently.'
    }
    const rating = m.rating
    if (rating === 'excellent' || rating === 'good') {
        return 'Your vitals are a solid fit for this style.'
    }
    return showIbu.value
        ? 'Your vitals drift from this style — tweak OG/IBU/colour to tighten the match.'
        : 'Your vitals drift from this style: adjust the OG or the FG to tighten the match.'
})
</script>

<template>
    <Card class="w-full">
        <CardHeader class="pb-3">
            <div class="flex items-center justify-between">
                <div>
                    <CardTitle class="text-lg flex items-center gap-2">
                        <Icon name="lucide:target" class="w-5 h-5 text-primary" />
                        Style Match
                    </CardTitle>
                    <CardDescription>
                        How well this recipe matches recognized {{ beverageNoun(beverageType) }} styles
                    </CardDescription>
                </div>
                <Button v-if="matches.length > 0" variant="ghost" size="sm" @click="expanded = !expanded">
                    <Icon :name="expanded ? 'lucide:chevron-up' : 'lucide:chevron-down'" class="w-4 h-4" />
                </Button>
            </div>
        </CardHeader>

        <CardContent class="space-y-4">
            <!-- Loading state -->
            <div v-if="loading" class="flex items-center justify-center py-6">
                <Icon name="lucide:loader-2" class="w-6 h-6 animate-spin text-muted-foreground" />
            </div>

            <!-- Error state -->
            <div v-else-if="error" class="text-sm text-destructive">
                {{ error }}
            </div>

            <!-- No recipe parameters -->
            <div v-else-if="!recipeOg && !recipeAbv && !recipeIbu"
                class="text-sm text-muted-foreground text-center py-4">
                Add recipe parameters ({{ showIbu ? 'OG, ABV, IBU' : 'OG, FG, ABV' }}) to see style matches
            </div>

            <!-- No styles to match against: the table is empty -->
            <div
                v-else-if="matches.length === 0 && noStylesLoaded"
                class="text-sm text-muted-foreground text-center py-4" data-testid="style-match-no-styles">
                No styles loaded yet.
                <NuxtLink
                    v-if="canWrite" to="/beer-styles"
                    class="text-primary underline-offset-4 hover:underline pointer-coarse:inline-block pointer-coarse:min-h-10 pointer-coarse:py-2">
                    Load them on the Styles page
                </NuxtLink>
            </div>

            <!-- Styles, but none of this drink (an install from before them) -->
            <div
                v-else-if="matches.length === 0 && noStylesOfDrink"
                class="text-sm text-muted-foreground text-center py-4" data-testid="style-match-no-styles-of-drink">
                No {{ beverageNoun(beverageType) }} styles loaded yet.
                <NuxtLink
                    v-if="canWrite" to="/beer-styles"
                    class="text-primary underline-offset-4 hover:underline pointer-coarse:inline-block pointer-coarse:min-h-10 pointer-coarse:py-2">
                    Refresh the list on the Styles page to get them
                </NuxtLink>
            </div>

            <!-- No matches found -->
            <div v-else-if="matches.length === 0" class="text-sm text-muted-foreground text-center py-4">
                No matching styles found
            </div>

            <!-- Match results -->
            <div v-else class="space-y-4">
                <!-- Ingredient-derived character that's cross-checking the vitals. -->
                <div v-if="recipeCharacter.length"
                    class="flex items-center gap-2 flex-wrap text-xs text-muted-foreground">
                    <Icon name="lucide:flask-conical" class="w-3.5 h-3.5" />
                    <span>Character from your ingredients:</span>
                    <Badge v-for="c in recipeCharacter" :key="c" variant="outline" class="capitalize text-[10px]">
                        {{ c }}
                    </Badge>
                </div>

                <!-- Declared-style panel: how the recipe compares to its OWN
                     intended style (always shown, even on a weak fit). -->
                <div v-if="declaredMatch"
                    class="flex items-center gap-4 p-4 rounded-lg border-2 border-primary/40 bg-primary/5">
                    <div class="flex-1">
                        <div class="flex items-center gap-2 flex-wrap">
                            <Badge variant="secondary" class="text-[10px] uppercase tracking-wide">Your style</Badge>
                            <span class="font-semibold">{{ declaredMatch.name }}</span>
                            <Badge :class="ratingBadgeClass(declaredMatch.rating)" class="text-xs">
                                {{ ratingLabel(declaredMatch) }}
                            </Badge>
                        </div>
                        <p v-if="declaredMatch.category" class="text-sm text-muted-foreground">{{ declaredMatch.category }}</p>
                        <p v-if="declaredFitNote" class="text-xs mt-0.5 flex items-center gap-1"
                            :class="isLowConfidence(declaredMatch) ? 'text-amber-600 dark:text-amber-400' : 'text-muted-foreground'">
                            <Icon v-if="isLowConfidence(declaredMatch)" name="lucide:alert-triangle" class="w-3 h-3" />
                            {{ declaredFitNote }}
                        </p>
                        <p v-for="(r, i) in (declaredMatch.character?.reasons || [])" :key="i"
                            class="text-[11px] mt-0.5 flex items-center gap-1"
                            :class="reasonIsPositive(r) ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'">
                            <Icon :name="reasonIsPositive(r) ? 'lucide:check' : 'lucide:alert-triangle'" class="w-3 h-3 shrink-0" />
                            {{ r }}
                        </p>
                    </div>
                    <div class="text-right">
                        <div :class="['text-3xl font-bold', getMatchTextColor(headlineScore(declaredMatch))]">
                            {{ headlineScore(declaredMatch).toFixed(0) }}%
                        </div>
                        <p class="text-xs text-muted-foreground">Match confidence</p>
                        <p class="text-[11px] text-muted-foreground">Vitals fit {{ declaredMatch.overall_match.toFixed(0) }}%</p>
                    </div>
                </div>

                <!-- Best match summary (only when the recipe has no declared style) -->
                <div v-else-if="topMatch" class="flex items-center gap-4 p-4 bg-muted/50 rounded-lg">
                    <div class="flex-1">
                        <div class="flex items-center gap-2">
                            <span class="font-semibold">{{ topMatch.name }}</span>
                            <Badge :class="ratingBadgeClass(topMatch.rating)" class="text-xs">
                                {{ ratingLabel(topMatch) }}
                            </Badge>
                        </div>
                        <p v-if="topMatch.category" class="text-sm text-muted-foreground">{{ topMatch.category }}</p>
                        <p v-if="isLowConfidence(topMatch)"
                            class="text-xs text-amber-600 dark:text-amber-400 flex items-center gap-1 mt-0.5">
                            <Icon name="lucide:alert-triangle" class="w-3 h-3" />
                            Low confidence — few parameters compared or a broad style range
                        </p>
                    </div>
                    <div class="text-right">
                        <div :class="['text-3xl font-bold', getMatchTextColor(headlineScore(topMatch))]">
                            {{ headlineScore(topMatch).toFixed(0) }}%
                        </div>
                        <p class="text-xs text-muted-foreground">Best match</p>
                        <p class="text-[11px] text-muted-foreground">Vitals fit {{ topMatch.overall_match.toFixed(0) }}%</p>
                    </div>
                </div>

                <!-- Reframe the numeric neighbours: your vitals are consistent with
                     these too, but they aren't necessarily what you're brewing. -->
                <p v-if="declaredMatch && otherMatches.length && expanded"
                    class="text-xs font-medium text-muted-foreground pt-1">
                    Your vitals are also consistent with:
                </p>

                <!-- Expanded list of matches -->
                <div v-if="expanded" class="space-y-3">
                    <div v-for="(match, index) in otherMatches" :key="match.id"
                        class="border rounded-lg p-3 cursor-pointer hover:bg-muted/30 hover:border-primary/40 transition-colors"
                        role="link" :title="`Open ${match.name}`"
                        @click="selectStyle(match)">
                        <!-- Match header -->
                        <div class="flex items-center justify-between mb-2">
                            <div class="flex items-center gap-2">
                                <span class="text-sm font-medium text-muted-foreground w-6">#{{ index + 1 }}</span>
                                <span class="font-medium">{{ match.name }}</span>
                                <Badge :class="ratingBadgeClass(match.rating)" class="text-xs">
                                    {{ ratingLabel(match) }}
                                </Badge>
                                <Icon v-if="isLowConfidence(match)" name="lucide:alert-triangle"
                                    class="w-3 h-3 text-amber-500" title="Low confidence" />
                            </div>
                            <div :class="['font-bold', getMatchTextColor(headlineScore(match))]">
                                {{ headlineScore(match).toFixed(0) }}%
                            </div>
                        </div>

                        <!-- Progress bar (simple div-based) -->
                        <div class="relative h-2 bg-muted rounded-full overflow-hidden mb-3">
                            <div class="absolute h-full bg-primary rounded-full transition-all"
                                :style="{ width: `${headlineScore(match)}%` }"></div>
                        </div>

                        <!-- Character cross-check reasons (why this style was nudged up/down) -->
                        <div v-if="match.character?.reasons?.length" class="mb-3 space-y-0.5">
                            <p v-for="(r, i) in match.character.reasons" :key="i"
                                class="text-[11px] flex items-center gap-1"
                                :class="reasonIsPositive(r) ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'">
                                <Icon :name="reasonIsPositive(r) ? 'lucide:check' : 'lucide:alert-triangle'" class="w-3 h-3 shrink-0" />
                                {{ r }}
                            </p>
                        </div>

                        <!-- Parameter breakdown -->
                        <div
                            class="grid gap-2 text-xs" data-testid="style-match-breakdown"
                            :style="{ gridTemplateColumns: `repeat(${breakdownColumns}, minmax(0, 1fr))` }">
                            <!-- OG -->
                            <div class="text-center" :title="formatDeviation(match.parameters.og)">
                                <div class="font-medium">OG</div>
                                <div :class="match.parameters.og?.in_range ? 'text-green-600' : 'text-orange-600'"
                                    class="font-mono">
                                    {{ match.parameters.og?.score?.toFixed(0) || '—' }}%
                                </div>
                            </div>

                            <!-- FG -->
                            <div class="text-center" :title="formatDeviation(match.parameters.fg)">
                                <div class="font-medium">FG</div>
                                <div :class="match.parameters.fg?.in_range ? 'text-green-600' : 'text-orange-600'"
                                    class="font-mono">
                                    {{ match.parameters.fg?.score?.toFixed(0) || '—' }}%
                                </div>
                            </div>

                            <!-- ABV -->
                            <div class="text-center" :title="formatDeviation(match.parameters.abv)">
                                <div class="font-medium">ABV</div>
                                <div :class="match.parameters.abv?.in_range ? 'text-green-600' : 'text-orange-600'"
                                    class="font-mono">
                                    {{ match.parameters.abv?.score?.toFixed(0) || '—' }}%
                                </div>
                            </div>

                            <!-- IBU -->
                            <div v-if="showIbu" class="text-center" :title="formatDeviation(match.parameters.ibu)">
                                <div class="font-medium">IBU</div>
                                <div :class="match.parameters.ibu?.in_range ? 'text-green-600' : 'text-orange-600'"
                                    class="font-mono">
                                    {{ match.parameters.ibu?.score?.toFixed(0) || '—' }}%
                                </div>
                            </div>

                            <!-- EBC/Color -->
                            <div v-if="showColour" class="text-center" :title="formatDeviation(match.parameters.color)">
                                <div class="font-medium">EBC</div>
                                <div :class="match.parameters.color?.in_range ? 'text-green-600' : 'text-orange-600'"
                                    class="font-mono">
                                    {{ match.parameters.color?.score?.toFixed(0) || '—' }}%
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Show more button -->
                <Button v-if="!expanded && otherMatches.length > (declaredMatch ? 0 : 1)" variant="ghost" size="sm"
                    class="w-full" @click="expanded = true">
                    {{ declaredMatch ? `Compare ${plural(otherMatches.length, 'other style')}` : `Show ${plural(otherMatches.length - 1, 'more style')}` }}
                    <Icon name="lucide:chevron-down" class="w-4 h-4 ml-2" />
                </Button>
            </div>
        </CardContent>
    </Card>
</template>
