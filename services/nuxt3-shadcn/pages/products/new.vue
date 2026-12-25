<script setup lang="ts">
/**
 * Product Create Page
 * 
 * Create a new supplier product
 */
import { errorMessage } from '~/lib/errors'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { PRODUCT_MALT_CATEGORY } from '~/composables/productCatalog'
import { withIds } from '~/lib/withIds'
import { currencyOptionLabel } from '~/composables/useCurrency'
import { tx } from '@/lib/translate'

definePageMeta({
    layout: 'default',
})

const router = useRouter()

const {
    suppliers,
    loading,
    fetchSuppliers,
    createProduct,
} = useSupplierScraper()

// Currency options come from the single source of truth (useCurrency).
const { supportedCurrencies } = useCurrency()

// Form state
const product = ref<Partial<SupplierProduct>>({
    name: '',
    manufacturer: '',
    category: PRODUCT_MALT_CATEGORY,
    price: undefined,
    currency: 'EUR',
    package_size: '',
    package_unit: 'kg',
    in_stock: true,
    stock_quantity: undefined,
    product_url: '',
    image_url: '',
    supplier_id: undefined,
    match_status: 'pending',
    manually_reviewed: false,
})

const saving = ref(false)
const saveError = ref<string | null>(null)

// Categories. Malts are saved as "fermentable", as the scrapers save them, so
// the Malts card and filter find them (#528).
const categories = [
    { value: PRODUCT_MALT_CATEGORY, label: tx('Malt') },
    { value: 'hop', label: tx('Hops') },
    { value: 'yeast', label: tx('Yeast') },
    { value: 'misc', label: tx('Miscellaneous') },
    { value: 'adjunct', label: tx('Adjunct') },
    { value: 'equipment', label: tx('Equipment') },
]

// Load suppliers
onMounted(async () => {
    await fetchSuppliers()
    // Set first supplier as default if available
    if (suppliers.value.length > 0) {
        product.value.supplier_id = suppliers.value[0].id
    }
})

// Save new product
const handleSave = async () => {
    if (!product.value.name || !product.value.product_url || !product.value.supplier_id) {
        saveError.value = tx('Please fill in all required fields')
        return
    }

    saving.value = true
    saveError.value = null

    try {
        const result = await createProduct({
            name: product.value.name!,
            manufacturer: product.value.manufacturer,
            category: product.value.category,
            price: product.value.price,
            currency: product.value.currency || 'EUR',
            package_size: product.value.package_size,
            package_unit: product.value.package_unit,
            in_stock: product.value.in_stock ?? true,
            stock_quantity: product.value.stock_quantity,
            product_url: product.value.product_url!,
            image_url: product.value.image_url,
            supplier_id: product.value.supplier_id!,
            match_status: 'pending',
            // No manually_reviewed: the create schema has no such field (the
            // column defaults to false), so it is a 422 since #430.
        })

        if (result) {
            router.push(`/products/${result.id}`)
        } else {
            saveError.value = tx('Failed to create product')
        }
    } catch (err) {
        saveError.value = errorMessage(err, tx('An error occurred'))
    } finally {
        saving.value = false
    }
}

// Cancel and go back
const handleCancel = () => {
    router.push('/products')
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
                <h1 class="text-2xl font-bold tracking-tight">Add New Product</h1>
                <p class="text-muted-foreground">Create a new product in the catalog</p>
            </div>
        </header>

        <!-- Loading state -->
        <div v-if="loading" class="flex items-center justify-center py-12">
            <Icon name="lucide:loader-2" class="w-8 h-8 animate-spin text-muted-foreground" />
        </div>

        <!-- No suppliers warning -->
        <Alert v-else-if="suppliers.length === 0" variant="default" class="mb-6">
            <Icon name="lucide:info" class="w-4 h-4" />
            <AlertTitle>No Suppliers</AlertTitle>
            <AlertDescription>
                You need to create a supplier first before adding products.
                <NuxtLink to="/suppliers" class="underline ml-1">Go to Suppliers</NuxtLink>
            </AlertDescription>
        </Alert>

        <!-- Form -->
        <div v-else class="space-y-6">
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
                            <Label for="supplier">Supplier *</Label>
                            <Select v-model="product.supplier_id">
                                <SelectTrigger>
                                    <SelectValue placeholder="Select supplier" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="sup in withIds(suppliers)" :key="sup.id" :value="sup.id">
                                        {{ sup.name }}
                                    </SelectItem>
                                </SelectContent>
                            </Select>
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
                                        {{ currencyOptionLabel(c) }}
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
                <Button @click="handleSave"
                    :disabled="saving || !product.name || !product.product_url || !product.supplier_id">
                    <Icon v-if="saving" name="lucide:loader-2" class="w-4 h-4 mr-2 animate-spin" />
                    {{ saving ? 'Creating...' : 'Create Product' }}
                </Button>
            </div>
        </div>
    </div>
</template>
