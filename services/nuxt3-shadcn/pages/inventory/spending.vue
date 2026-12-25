<script setup lang="ts">
import { fromServer } from '@/lib/translateServer'
import { plural } from '~/lib/plural'
import { errorMessage } from '~/lib/errors'
import { formatMoney } from '~/composables/orderTotals'
import {
    barWidths,
    spendingAmount,
    useSpending,
    type SpendingBasis,
    type SpendingEntry,
    type SpendingFigures,
    type SpendingSummary,
} from '~/composables/useSpending'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

const router = useRouter()
const { fetchSpending } = useSpending()

const loading = ref(true)
const error = ref<string | null>(null)
const summary = ref<SpendingSummary | null>(null)
const basis = ref<SpendingBasis>('gross')

onMounted(async () => {
    try {
        summary.value = await fetchSpending()
    } catch (e) {
        error.value = errorMessage(e, tx('Failed to load spending'))
    } finally {
        loading.value = false
    }
})

const amount = (entry: SpendingFigures) => spendingAmount(entry, basis.value)
const basisLabel = computed(() => (basis.value === 'gross' ? tx('incl. VAT') : tx('excl. VAT')))

const sinceYear = computed(() => summary.value?.first_ordered_at?.slice(0, 4) ?? null)
const latestYear = computed(() => {
    const years = (summary.value?.by_year ?? []).filter(y => y.key !== 'Unknown')
    return years.length ? years[years.length - 1] : null
})
const yearsCounted = computed(() => (summary.value?.by_year ?? []).filter(y => y.key !== 'Unknown').length)

interface Section {
    title: string
    icon: string
    entries: SpendingEntry[]
}

const sections = computed((): Section[] => {
    const s = summary.value
    if (!s) return []
    return [
        { title: tx('Per year'), icon: 'lucide:calendar', entries: s.by_year },
        { title: tx('Per category'), icon: 'lucide:layers', entries: s.by_group },
        { title: tx('Per country'), icon: 'lucide:globe', entries: s.by_country },
    ]
})

const widths = (entries: readonly SpendingEntry[]) => barWidths(entries, basis.value)

const supplierEntries = computed(() => summary.value?.by_supplier ?? [])
</script>

<template>
    <div class="w-full py-6 space-y-6">
        <header class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div class="flex items-center gap-3">
                <Button
                    variant="ghost" size="icon" aria-label="Back to orders"
                    @click="router.push('/inventory/orders')">
                    <Icon name="lucide:arrow-left" class="w-5 h-5" />
                </Button>
                <div>
                    <h1 class="text-3xl font-bold tracking-tight">Spending</h1>
                    <p class="text-muted-foreground">
                        What brewing has cost<span v-if="sinceYear"> since {{ sinceYear }}</span>, from your orders
                    </p>
                </div>
            </div>
            <div class="flex gap-2" role="group" aria-label="Amounts">
                <Button :variant="basis === 'gross' ? 'default' : 'outline'" size="sm" @click="basis = 'gross'">
                    Incl. VAT
                </Button>
                <Button :variant="basis === 'ex_vat' ? 'default' : 'outline'" size="sm" @click="basis = 'ex_vat'">
                    Excl. VAT
                </Button>
            </div>
        </header>

        <div v-if="loading" class="flex items-center justify-center py-12">
            <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>

        <Card v-else-if="error" class="border-destructive">
            <CardContent class="pt-6 text-destructive">{{ error }}</CardContent>
        </Card>

        <Card v-else-if="!summary || summary.all_time.lines === 0" class="text-center py-12">
            <CardContent>
                <Icon name="lucide:chart-column" class="mx-auto h-12 w-12 text-muted-foreground mb-4" />
                <h3 class="text-lg font-semibold mb-2">Nothing spent yet</h3>
                <p class="text-muted-foreground">Orders with a cost show up here once they are ordered.</p>
            </CardContent>
        </Card>

        <template v-else>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <Card>
                    <CardHeader class="pb-2">
                        <CardTitle class="text-sm font-medium text-muted-foreground">All time</CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div class="text-2xl font-bold" data-test="all-time">{{ formatMoney(amount(summary.all_time)) }}</div>
                        <div class="text-xs text-muted-foreground mt-1 space-y-0.5">
                            <div>excl. VAT: {{ formatMoney(summary.all_time.ex_vat) }}</div>
                            <div>VAT: {{ formatMoney(summary.all_time.vat) }}</div>
                        </div>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader class="pb-2">
                        <CardTitle class="text-sm font-medium text-muted-foreground">
                            {{ latestYear ? latestYear.label : 'This year' }}
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div class="text-2xl font-bold">{{ latestYear ? formatMoney(amount(latestYear)) : '–' }}</div>
                        <div v-if="yearsCounted > 1" class="text-xs text-muted-foreground mt-1">
                            {{ formatMoney(amount(summary.all_time) / yearsCounted) }} a year on average over the {{ yearsCounted }} years with orders
                        </div>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader class="pb-2">
                        <CardTitle class="text-sm font-medium text-muted-foreground">Orders</CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div class="text-2xl font-bold">{{ summary.all_time.orders }}</div>
                        <div class="text-xs text-muted-foreground mt-1 space-y-0.5">
                            <div>{{ summary.all_time.lines }} lines</div>
                            <div v-if="summary.pending.orders > 0" data-test="pending">
                                {{ summary.pending.orders }} not received yet: {{ formatMoney(amount(summary.pending)) }}
                            </div>
                        </div>
                    </CardContent>
                </Card>
            </div>

            <p v-if="summary.uncosted_lines > 0" class="text-sm text-muted-foreground" data-test="uncosted">
                <Icon name="lucide:info" class="w-4 h-4 inline mr-1" />
                {{ summary.uncosted_lines === 1 ? '1 ordered item has no cost and is not in these totals.' : `${summary.uncosted_lines} ordered items have no cost and are not in these totals.` }}
            </p>

            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <Card v-for="section in sections" :key="section.title">
                    <CardHeader class="pb-2">
                        <CardTitle class="text-base flex items-center gap-2">
                            <Icon :name="section.icon" class="w-4 h-4" />{{ section.title }}
                            <span class="ml-auto text-xs font-normal text-muted-foreground">{{ basisLabel }}</span>
                        </CardTitle>
                    </CardHeader>
                    <CardContent class="space-y-3">
                        <div v-for="(entry, i) in section.entries" :key="entry.key" :data-test="`row-${entry.key}`">
                            <div class="flex items-baseline justify-between gap-3 text-sm">
                                <span class="font-medium truncate">{{ fromServer(entry.label) }}</span>
                                <span class="tabular-nums whitespace-nowrap">{{ formatMoney(amount(entry)) }}</span>
                            </div>
                            <div class="h-2 mt-1 rounded bg-muted overflow-hidden">
                                <div class="h-full rounded bg-primary" :style="{ width: `${widths(section.entries)[i]}%` }"></div>
                            </div>
                        </div>
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader class="pb-2">
                        <CardTitle class="text-base flex items-center gap-2">
                            <Icon name="lucide:store" class="w-4 h-4" />Per supplier
                            <span class="ml-auto text-xs font-normal text-muted-foreground">{{ basisLabel }}</span>
                        </CardTitle>
                    </CardHeader>
                    <CardContent class="space-y-3">
                        <div v-for="(entry, i) in supplierEntries" :key="entry.key" :data-test="`supplier-${entry.key}`">
                            <div class="flex items-baseline justify-between gap-3 text-sm">
                                <span class="min-w-0 break-words">
                                    <NuxtLink
                                        v-if="entry.supplier_id" :to="`/suppliers/${entry.supplier_id}`"
                                        class="font-medium hover:text-primary hover:underline">{{ entry.label }}</NuxtLink>
                                    <span v-else class="font-medium">{{ entry.label }}</span>
                                    <Badge v-if="entry.country" variant="outline" class="ml-2 text-xs py-0">{{ entry.country }}</Badge>
                                    <span class="ml-2 text-xs text-muted-foreground whitespace-nowrap">{{ plural(entry.orders, 'order') }}</span>
                                </span>
                                <span class="tabular-nums whitespace-nowrap">{{ formatMoney(amount(entry)) }}</span>
                            </div>
                            <div class="h-2 mt-1 rounded bg-muted overflow-hidden">
                                <div class="h-full rounded bg-primary" :style="{ width: `${widths(supplierEntries)[i]}%` }"></div>
                            </div>
                        </div>
                    </CardContent>
                </Card>
            </div>
        </template>
    </div>
</template>
