<script setup lang="ts">
/**
 * Product Edit Page
 * 
 * Edit an existing supplier product with price history tracking
 */
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { PRODUCT_MALT_CATEGORY, normalizeProductCategory } from '~/composables/productCatalog'
import { errorMessage } from '~/lib/errors'
import { withIds } from '~/lib/withIds'

definePageMeta({
    layout: 'default',
})

const route = useRoute()
const router = useRouter()
const productId = parseInt(route.params.id as string)

const {
    suppliers,
    loading,
    error,
    fetchSuppliers,
    getProduct,
    updateProduct,
    fetchProductPriceHistory,
} = useSupplierScraper()

// Currency options come from the single source of truth (useCurrency),
// which is EUR-first and excludes USD per FRONTEND_ARCHITECTURE.md.
const { supportedCurrencies } = useCurrency()

// Form state
const product = ref<SupplierProduct | null>(null)
const saving = ref(false)
const saveError = ref<string | null>(null)
const priceHistory = ref<Array<{ price: number; currency: string; recorded_at: string }>>([])

// Categories. Malts are saved as "fermentable", as the scrapers save them, so
// the Malts card and filter find them (#528).
const categories = [
    { value: PRODUCT_MALT_CATEGORY, label: 'Malt' },
    { value: 'hop', label: 'Hops' },
    { value: 'yeast', label: 'Yeast' },
    { value: 'misc', label: 'Miscellaneous' },
    { value: 'adjunct', label: 'Adjunct' },
    { value: 'equipment', label: 'Equipment' },
]

// Load data
onMounted(async () => {
    await fetchSuppliers()
    const data = await getProduct(productId)
    if (data) {
        product.value = { ...data }
        // An older hand-made product says "malt": show it as the Malt option.
        if (normalizeProductCategory(data.category) === PRODUCT_MALT_CATEGORY) {
            product.value.category = PRODUCT_MALT_CATEGORY
        }
        // Fetch price history
        const history = await fetchProductPriceHistory(productId)
        if (history) {
            priceHistory.value = history
        }
    } else {
        router.push('/products')
    }
})

// Save changes
const handleSave = async () => {
    if (!product.value) return

    saving.value = true
    saveError.value = null

    // A refused save is said above the buttons and the form stays; it no
    // longer swaps the form for a spinner while it runs (#600).
    try {
        await updateProduct(product.value.id!, {
            name: product.value.name,
            manufacturer: product.value.manufacturer,
            category: product.value.category,
            price: product.value.price,
            currency: product.value.currency,
            package_size: product.value.package_size,
            package_unit: product.value.package_unit,
            in_stock: product.value.in_stock,
            stock_quantity: product.value.stock_quantity,
            product_url: product.value.product_url,
            image_url: product.value.image_url,
            product_data: product.value.product_data,
        })

        router.push(`/products/${productId}`)
    } catch (err) {
        saveError.value = errorMessage(err, 'Failed to save product')
    } finally {
        saving.value = false
    }
}

// Cancel and go back
const handleCancel = () => {
    router.push(`/products/${productId}`)
}

// Format date
const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
    })
}
</script>

<template>
    <div class="w-full py-6 max-w-4xl">
        <!-- Header -->
        <header class="flex items-center gap-3 mb-6">
            <Button variant="ghost" size="icon" @click="handleCancel">
                <Icon name="lucide:arrow-left" class="w-5 h-5" />
            </Button>
            <div>
                <h1 class="text-2xl font-bold tracking-tight">Edit Product</h1>
                <p class="text-muted-foreground">Update product information</p>
            </div>
        </header>

        <!-- Loading state -->
        <div v-if="loading" class="flex items-center justify-center py-12">
            <Icon name="lucide:loader-2" class="w-8 h-8 animate-spin text-muted-foreground" />
        </div>

        <!-- Error state -->
        <Alert v-else-if="error" variant="destructive" class="mb-6">
            <Icon name="lucide:alert-circle" class="w-4 h-4" />
            <AlertTitle>Error</AlertTitle>
            <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <!-- Form -->
        <div v-else-if="product" class="space-y-6">
            <Card>
                <CardHeader>
                    <CardTitle>Basic Information</CardTitle>
                </CardHeader>
                <CardContent class="space-y-4">
                    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div class="space-y-2">
                            <Label for="name">Product Name *</Label>
                            <Input id="name" v-model="product.name" placeholder="Enter product name" />
                        </div>
                        <div class="space-y-2">
                            <Label for="manufacturer">Manufacturer</Label>
                            <Input id="manufacturer" v-model="product.manufacturer" placeholder="Enter manufacturer" />
                        </div>
                    </div>

                    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div class="space-y-2">
                            <Label for="category">Category</Label>
                            <Select v-model="product.category">
                                <SelectTrigger>
                                    <SelectValue placeholder="Select category" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="cat in categories" :key="cat.value" :value="cat.value">
                                        {{ cat.label }}
                                    </SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                        <div class="space-y-2">
                            <Label for="supplier">Supplier</Label>
                            <Select v-model="product.supplier_id" disabled>
                                <SelectTrigger>
                                    <SelectValue placeholder="Select supplier" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="sup in withIds(suppliers)" :key="sup.id" :value="sup.id">
                                        {{ sup.name }}
                                    </SelectItem>
                                </SelectContent>
                            </Select>
                            <p class="text-xs text-muted-foreground">Supplier cannot be changed after creation</p>
                        </div>
                    </div>
                </CardContent>
            </Card>

            <Card>
                <CardHeader>
                    <CardTitle>Pricing & Availability</CardTitle>
                </CardHeader>
                <CardContent class="space-y-4">
                    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                        <div class="space-y-2">
                            <Label for="price">Price</Label>
                            <Input id="price" v-model.number="product.price" type="number" step="0.01" min="0"
                                placeholder="0.00" />
                        </div>
                        <div class="space-y-2">
                            <Label for="currency">Currency</Label>
                            <Select v-model="product.currency">
                                <SelectTrigger>
                                    <SelectValue placeholder="Select currency" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="c in supportedCurrencies" :key="c.code" :value="c.code">
                                        {{ c.code }} ({{ c.symbol }})
                                    </SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                        <div class="space-y-2">
                            <Label for="stock_quantity">Stock Quantity</Label>
                            <Input id="stock_quantity" v-model.number="product.stock_quantity" type="number" min="0"
                                placeholder="Optional" />
                        </div>
                    </div>

                    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                        <div class="space-y-2">
                            <Label for="package_size">Package Size</Label>
                            <Input id="package_size" v-model="product.package_size" placeholder="e.g., 25kg, 100g" />
                        </div>
                        <div class="space-y-2">
                            <Label for="package_unit">Package Unit</Label>
                            <Select v-model="product.package_unit">
                                <SelectTrigger>
                                    <SelectValue placeholder="Select unit" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem value="kg">kg</SelectItem>
                                    <SelectItem value="g">g</SelectItem>
                                    <SelectItem value="lb">lb</SelectItem>
                                    <SelectItem value="oz">oz</SelectItem>
                                    <SelectItem value="piece">piece</SelectItem>
                                    <SelectItem value="pack">pack</SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                        <div class="space-y-2">
                            <Label>In Stock</Label>
                            <div class="flex items-center space-x-2 pt-2">
                                <Switch id="in_stock" v-model:checked="product.in_stock" />
                                <Label for="in_stock" class="font-normal">{{ product.in_stock ? 'Available' : 'Out of stock' }}</Label>
                            </div>
                        </div>
                    </div>
                </CardContent>
            </Card>

            <Card>
                <CardHeader>
                    <CardTitle>Links & Media</CardTitle>
                </CardHeader>
                <CardContent class="space-y-4">
                    <div class="space-y-2">
                        <Label for="product_url">Product URL *</Label>
                        <Input id="product_url" v-model="product.product_url" type="url" placeholder="https://..." />
                    </div>
                    <div class="space-y-2">
                        <Label for="image_url">Image URL</Label>
                        <Input id="image_url" v-model="product.image_url" type="url" placeholder="https://..." />
                    </div>
                    <div v-if="product.image_url" class="mt-4">
                        <Label>Preview</Label>
                        <img :src="product.image_url" :alt="product.name"
                            class="mt-2 max-w-[200px] rounded-lg border" />
                    </div>
                </CardContent>
            </Card>

            <!-- Price History -->
            <Card v-if="priceHistory.length > 0">
                <CardHeader>
                    <CardTitle class="flex items-center gap-2">
                        <Icon name="lucide:trending-up" class="w-5 h-5" />
                        Price History
                    </CardTitle>
                    <CardDescription>Track price changes over time</CardDescription>
                </CardHeader>
                <CardContent>
                    <div class="space-y-2">
                        <div v-for="(record, index) in priceHistory" :key="index"
                            class="flex items-center justify-between py-2 border-b last:border-0">
                            <div class="flex items-center gap-2">
                                <Icon name="lucide:calendar" class="w-4 h-4 text-muted-foreground" />
                                <span class="text-sm text-muted-foreground">{{ formatDate(record.recorded_at) }}</span>
                            </div>
                            <div class="font-medium">
                                {{ record.price.toFixed(2) }} {{ record.currency }}
                            </div>
                        </div>
                    </div>
                </CardContent>
            </Card>

            <!-- Save Error -->
            <Alert v-if="saveError" variant="destructive">
                <Icon name="lucide:alert-circle" class="w-4 h-4" />
                <AlertTitle>Error</AlertTitle>
                <AlertDescription>{{ saveError }}</AlertDescription>
            </Alert>

            <!-- Actions -->
            <div class="flex justify-end gap-4">
                <Button variant="outline" @click="handleCancel" :disabled="saving">
                    Cancel
                </Button>
                <Button @click="handleSave" :disabled="saving || !product.name || !product.product_url">
                    <Icon v-if="saving" name="lucide:loader-2" class="w-4 h-4 mr-2 animate-spin" />
                    {{ saving ? 'Saving...' : 'Save Changes' }}
                </Button>
            </div>
        </div>
    </div>
</template>
