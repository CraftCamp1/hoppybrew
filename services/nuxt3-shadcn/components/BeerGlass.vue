<template>
    <div class="beer-glass-container" :style="{ width: size + 'px', height: size * heightRatio + 'px' }">
        <svg :viewBox="glassViewBox" class="w-full h-full" preserveAspectRatio="xMidYMid meet">
            <defs>
                <!-- Gradient for beer fill -->
                <linearGradient :id="gradientId" x1="0%" y1="0%" x2="0%" y2="100%">
                    <stop offset="0%" :style="{ stopColor: lightenColor(resolvedFill, 20), stopOpacity: 0.9 }" />
                    <stop offset="50%" :style="{ stopColor: resolvedFill, stopOpacity: 1 }" />
                    <stop offset="100%" :style="{ stopColor: darkenColor(resolvedFill, 15), stopOpacity: 1 }" />
                </linearGradient>
                <!-- Foam gradient -->
                <linearGradient :id="foamGradientId" x1="0%" y1="0%" x2="0%" y2="100%">
                    <stop offset="0%" style="stop-color: #FFFEF7; stop-opacity: 1" />
                    <stop offset="100%" style="stop-color: #F5F0D6; stop-opacity: 1" />
                </linearGradient>
                <!-- Glass highlight -->
                <linearGradient :id="highlightId" x1="0%" y1="0%" x2="100%" y2="0%">
                    <stop offset="0%" style="stop-color: white; stop-opacity: 0.4" />
                    <stop offset="30%" style="stop-color: white; stop-opacity: 0.1" />
                    <stop offset="70%" style="stop-color: white; stop-opacity: 0" />
                    <stop offset="100%" style="stop-color: white; stop-opacity: 0.2" />
                </linearGradient>
            </defs>

            <!-- Pilsner Glass -->
            <g v-if="glassType === 'pilsner'">
                <!-- Beer fill -->
                <path :d="pilsnerBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="pilsnerFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline -->
                <path
                    d="M 25 10 Q 22 50 18 90 L 18 95 L 82 95 L 82 90 Q 78 50 75 10 Q 75 5 50 5 Q 25 5 25 10 Z"
                    fill="none" stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path d="M 30 15 Q 28 50 25 85" fill="none" :stroke="`url(#${highlightId})`" stroke-width="4" />
            </g>

            <!-- Weizen Glass -->
            <g v-else-if="glassType === 'weizen'">
                <!-- Beer fill -->
                <path :d="weizenBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="weizenFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline -->
                <path
                    d="M 30 5 Q 25 20 28 40 Q 32 60 30 75 Q 28 85 30 95 L 70 95 Q 72 85 70 75 Q 68 60 72 40 Q 75 20 70 5 Q 50 0 30 5 Z"
                    fill="none" stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path
                    d="M 35 10 Q 32 40 35 70 Q 33 85 35 90" fill="none" :stroke="`url(#${highlightId})`"
                    stroke-width="4" />
            </g>

            <!-- Tulip Glass -->
            <g v-else-if="glassType === 'tulip'">
                <!-- Beer fill -->
                <path :d="tulipBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="tulipFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline -->
                <path
                    d="M 30 5 Q 20 15 22 30 Q 25 45 35 55 Q 40 58 40 65 L 40 75 L 35 78 L 35 80 L 65 80 L 65 78 L 60 75 L 60 65 Q 60 58 65 55 Q 75 45 78 30 Q 80 15 70 5 Q 50 0 30 5 Z"
                    fill="none" stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path
                    d="M 35 10 Q 30 25 32 40 Q 38 50 40 55" fill="none" :stroke="`url(#${highlightId})`"
                    stroke-width="3" />
            </g>

            <!-- Goblet/Chalice Glass -->
            <g v-else-if="glassType === 'goblet'">
                <!-- Beer fill -->
                <path :d="gobletBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="gobletFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline -->
                <path
                    d="M 20 5 Q 15 25 20 45 Q 30 55 40 58 L 40 70 L 35 73 L 35 75 L 65 75 L 65 73 L 60 70 L 60 58 Q 70 55 80 45 Q 85 25 80 5 Q 50 0 20 5 Z"
                    fill="none" stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path d="M 28 10 Q 25 30 30 45" fill="none" :stroke="`url(#${highlightId})`" stroke-width="4" />
            </g>

            <!-- Snifter Glass -->
            <g v-else-if="glassType === 'snifter'">
                <!-- Beer fill -->
                <path :d="snifterBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="snifterFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline -->
                <path
                    d="M 35 10 Q 20 20 18 40 Q 20 55 30 60 Q 40 63 40 68 L 40 75 L 30 78 L 30 80 L 70 80 L 70 78 L 60 75 L 60 68 Q 60 63 70 60 Q 80 55 82 40 Q 80 20 65 10 Q 50 5 35 10 Z"
                    fill="none" stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path
                    d="M 40 15 Q 30 30 30 45 Q 35 55 38 58" fill="none" :stroke="`url(#${highlightId})`"
                    stroke-width="3" />
            </g>

            <!-- Stange Glass (Kölsch) -->
            <g v-else-if="glassType === 'stange'">
                <!-- Beer fill -->
                <path :d="stangeBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="stangeFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline -->
                <path
                    d="M 35 5 L 33 95 L 67 95 L 65 5 Q 50 2 35 5 Z" fill="none" stroke="currentColor" stroke-width="2"
                    class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path d="M 40 10 L 38 88" fill="none" :stroke="`url(#${highlightId})`" stroke-width="4" />
            </g>

            <!-- Mug/Stein -->
            <g v-else-if="glassType === 'mug'">
                <!-- Beer fill -->
                <path :d="mugBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="mugFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass body outline -->
                <path
                    d="M 20 10 L 18 90 L 18 95 L 70 95 L 70 90 L 68 10 Q 45 5 20 10 Z" fill="none"
                    stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Handle -->
                <path
                    d="M 70 25 Q 90 30 90 50 Q 90 70 70 75" fill="none" stroke="currentColor" stroke-width="3"
                    class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path d="M 28 15 L 26 85" fill="none" :stroke="`url(#${highlightId})`" stroke-width="4" />
            </g>

            <!-- IPA Glass -->
            <g v-else-if="glassType === 'ipa'">
                <!-- Beer fill -->
                <path :d="ipaBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="ipaFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline - IPA glass has ridges at bottom -->
                <path
                    d="M 35 5 Q 30 10 28 20 Q 25 35 30 50 Q 32 55 32 60 L 30 65 Q 28 70 30 75 Q 32 80 30 85 L 28 95 L 72 95 L 70 85 Q 68 80 70 75 Q 72 70 70 65 L 68 60 Q 68 55 70 50 Q 75 35 72 20 Q 70 10 65 5 Q 50 0 35 5 Z"
                    fill="none" stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path
                    d="M 40 10 Q 37 30 40 50 Q 38 70 40 88" fill="none" :stroke="`url(#${highlightId})`"
                    stroke-width="3" />
            </g>

            <!-- Stout Glass -->
            <g v-else-if="glassType === 'stout'">
                <!-- Beer fill -->
                <path :d="stoutBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="stoutFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline -->
                <path
                    d="M 30 5 Q 20 15 18 40 Q 15 70 20 90 L 20 95 L 80 95 L 80 90 Q 85 70 82 40 Q 80 15 70 5 Q 50 0 30 5 Z"
                    fill="none" stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path
                    d="M 35 10 Q 28 35 28 60 Q 26 80 30 90" fill="none" :stroke="`url(#${highlightId})`"
                    stroke-width="4" />
            </g>

            <!-- Pint Glass (Nonic) - Default -->
            <g v-else>
                <!-- Beer fill -->
                <path :d="pintBeerPath" :fill="`url(#${gradientId})`" />
                <!-- Foam -->
                <path :d="pintFoamPath" :fill="`url(#${foamGradientId})`" />
                <!-- Glass outline with nonic bulge -->
                <path
                    d="M 28 10 L 25 35 Q 20 40 20 45 Q 20 50 25 55 L 22 90 L 22 95 L 78 95 L 78 90 L 75 55 Q 80 50 80 45 Q 80 40 75 35 L 72 10 Q 50 5 28 10 Z"
                    fill="none" stroke="currentColor" stroke-width="2" class="text-muted-foreground/50" />
                <!-- Glass highlight -->
                <path
                    d="M 33 15 L 31 35 Q 28 42 30 50 L 28 88" fill="none" :stroke="`url(#${highlightId})`"
                    stroke-width="4" />
            </g>
        </svg>
        <!-- Label: custom text (e.g. "10 SRM") or the glass type -->
        <div
            v-if="label || showLabel"
            class="text-xs text-center text-muted-foreground mt-1"
            :class="{ capitalize: !label }"
        >
            {{ label || glassType }}
        </div>
    </div>
</template>

<script setup lang="ts">
import { computed, useId } from 'vue'
import { getBeerHexFromColor } from '@/lib/beerColor'

// Single shared beer-glass component (issue #98). Accepts either an explicit
// `fillColor` (beer-styles usage) or an `srm` value (batches/recipes), deriving
// the colour from SRM when no explicit colour is given.
const props = withDefaults(
    defineProps<{
        glassType?: string
        fillColor?: string
        srm?: number | string | null
        size?: number
        showLabel?: boolean
        label?: string
    }>(),
    {
        glassType: 'pint',
        fillColor: '',
        srm: null,
        size: 60,
        showLabel: false,
        label: '',
    }
)

const resolvedFill = computed(() => {
    if (props.fillColor) return props.fillColor
    const n = typeof props.srm === 'string' ? parseFloat(props.srm) : props.srm
    return getBeerHexFromColor(typeof n === 'number' && Number.isFinite(n) ? n : null)
})

// Stable, SSR-safe gradient IDs (useId avoids hydration mismatches when the
// same glass renders on the server and client).
const uid = useId()
const gradientId = `beer-fill-${uid}`
const foamGradientId = `foam-fill-${uid}`
const highlightId = `highlight-${uid}`

// Glass viewBox
const glassViewBox = '0 0 100 100'

// Height ratio varies by glass type
const heightRatio = computed(() => {
    switch (props.glassType) {
        case 'pilsner':
        case 'weizen':
        case 'stange':
            return 1.4
        case 'tulip':
        case 'goblet':
        case 'snifter':
            return 1.1
        default:
            return 1.2
    }
})

// Color utilities
function lightenColor(hex: string, percent: number): string {
    const num = parseInt(hex.replace('#', ''), 16)
    const amt = Math.round(2.55 * percent)
    const R = Math.min(255, (num >> 16) + amt)
    const G = Math.min(255, ((num >> 8) & 0x00FF) + amt)
    const B = Math.min(255, (num & 0x0000FF) + amt)
    return `#${(1 << 24 | R << 16 | G << 8 | B).toString(16).slice(1)}`
}

function darkenColor(hex: string, percent: number): string {
    const num = parseInt(hex.replace('#', ''), 16)
    const amt = Math.round(2.55 * percent)
    const R = Math.max(0, (num >> 16) - amt)
    const G = Math.max(0, ((num >> 8) & 0x00FF) - amt)
    const B = Math.max(0, (num & 0x0000FF) - amt)
    return `#${(1 << 24 | R << 16 | G << 8 | B).toString(16).slice(1)}`
}

// SVG paths for beer fill (slightly inside the glass outline)
const pilsnerBeerPath = 'M 27 18 Q 24 50 20 88 L 80 88 Q 76 50 73 18 Q 73 14 50 14 Q 27 14 27 18 Z'
const pilsnerFoamPath = 'M 27 18 Q 25 12 50 10 Q 75 12 73 18 Q 73 14 50 14 Q 27 14 27 18 Z'

const weizenBeerPath = 'M 32 15 Q 28 30 30 50 Q 34 65 32 80 Q 30 88 32 92 L 68 92 Q 70 88 68 80 Q 66 65 70 50 Q 73 30 68 15 Q 50 10 32 15 Z'
const weizenFoamPath = 'M 32 15 Q 30 10 50 7 Q 70 10 68 15 Q 50 10 32 15 Z'

const tulipBeerPath = 'M 32 15 Q 24 25 26 38 Q 30 50 38 58 Q 42 60 42 65 L 58 65 Q 58 60 62 58 Q 70 50 74 38 Q 76 25 68 15 Q 50 10 32 15 Z'
const tulipFoamPath = 'M 32 15 Q 28 10 50 7 Q 72 10 68 15 Q 50 10 32 15 Z'

const gobletBeerPath = 'M 24 15 Q 20 30 25 48 Q 35 56 42 58 L 58 58 Q 65 56 75 48 Q 80 30 76 15 Q 50 8 24 15 Z'
const gobletFoamPath = 'M 24 15 Q 20 10 50 6 Q 80 10 76 15 Q 50 8 24 15 Z'

const snifterBeerPath = 'M 38 18 Q 26 28 24 45 Q 28 58 38 62 Q 45 64 45 68 L 55 68 Q 55 64 62 62 Q 72 58 76 45 Q 74 28 62 18 Q 50 12 38 18 Z'
const snifterFoamPath = 'M 38 18 Q 35 12 50 10 Q 65 12 62 18 Q 50 12 38 18 Z'

const stangeBeerPath = 'M 37 12 L 35 90 L 65 90 L 63 12 Q 50 10 37 12 Z'
const stangeFoamPath = 'M 37 12 Q 35 8 50 6 Q 65 8 63 12 Q 50 10 37 12 Z'

const mugBeerPath = 'M 22 18 L 20 88 L 68 88 L 66 18 Q 45 14 22 18 Z'
const mugFoamPath = 'M 22 18 Q 20 12 45 10 Q 68 12 66 18 Q 45 14 22 18 Z'

const ipaBeerPath = 'M 37 12 Q 33 18 32 28 Q 30 42 34 55 Q 35 60 35 65 L 34 70 Q 32 75 34 80 Q 35 85 34 88 L 34 92 L 66 92 L 66 88 Q 65 85 66 80 Q 68 75 66 70 L 65 65 Q 65 60 66 55 Q 70 42 68 28 Q 67 18 63 12 Q 50 8 37 12 Z'
const ipaFoamPath = 'M 37 12 Q 33 8 50 5 Q 67 8 63 12 Q 50 8 37 12 Z'

const stoutBeerPath = 'M 32 15 Q 25 28 24 50 Q 22 75 26 88 L 74 88 Q 78 75 76 50 Q 75 28 68 15 Q 50 8 32 15 Z'
const stoutFoamPath = 'M 32 15 Q 28 10 50 6 Q 72 10 68 15 Q 50 8 32 15 Z'

const pintBeerPath = 'M 30 18 L 28 40 Q 24 45 24 50 Q 24 55 28 60 L 26 88 L 74 88 L 72 60 Q 76 55 76 50 Q 76 45 72 40 L 70 18 Q 50 14 30 18 Z'
const pintFoamPath = 'M 30 18 Q 28 12 50 10 Q 72 12 70 18 Q 50 14 30 18 Z'
</script>

<style scoped>
.beer-glass-container {
    display: inline-flex;
    flex-direction: column;
    align-items: center;
}
</style>
