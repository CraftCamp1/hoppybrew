<script setup lang="ts">
/**
 * The order's attachments: the list with download and remove, the hidden
 * file box and the drop zones that open it. Upload and remove are events; the
 * page does the work. Extracted from pages/inventory/orders/[ref].vue (#66).
 *
 * The drop zones take dropped files and are buttons, so a keyboard reaches
 * them and Enter or Space opens the file box (#719.2): they said "Drop an
 * invoice PDF here" and did nothing with a drop. `upload` sends the files.
 */
import { ref } from 'vue'
import {
    formatOrderBytes as formatBytes,
    formatOrderDate as formatDate,
    orderFileIcon as fileIcon,
    type OrderAttachment,
} from '~/composables/orderDetail'

const props = defineProps<{
    orderRef: string
    attachments: OrderAttachment[]
    uploading: boolean
}>()

const emit = defineEmits<{
    upload: [files: File[]]
    remove: [attachment: OrderAttachment]
}>()

const fileInputRef = ref<HTMLInputElement | null>(null)
/** A file is being dragged over a drop zone. */
const dragging = ref(false)

const pickFiles = () => {
    if (!props.uploading) fileInputRef.value?.click()
}

// The box is emptied after every pick, so the same file can be picked again.
const onPicked = (event: Event) => {
    const input = event.target as HTMLInputElement
    const files = Array.from(input.files ?? [])
    input.value = ''
    if (files.length) emit('upload', files)
}

const onDragOver = (event: DragEvent) => {
    if (event.dataTransfer) event.dataTransfer.dropEffect = props.uploading ? 'none' : 'copy'
    dragging.value = true
}

const onDrop = (event: DragEvent) => {
    dragging.value = false
    const files = Array.from(event.dataTransfer?.files ?? [])
    if (files.length && !props.uploading) emit('upload', files)
}

const getDownloadUrl = (a: OrderAttachment) => {
    const { buildUrl } = useApiConfig()
    return buildUrl(`/api/inventory/orders/${encodeURIComponent(props.orderRef)}/attachments/${a.id}/download`)
}
</script>

<template>
    <Card>
        <CardHeader>
            <div class="flex items-center justify-between">
                <CardTitle class="text-base flex items-center gap-2">
                    <Icon name="lucide:paperclip" class="w-4 h-4" />
                    Attachments
                    <Badge variant="secondary" class="ml-1">{{ attachments.length }}</Badge>
                </CardTitle>
                <div>
                    <input
                        ref="fileInputRef" type="file" class="hidden" multiple tabindex="-1"
                        accept=".pdf,.doc,.docx,.jpg,.jpeg,.png,.gif,.webp,.txt"
                        data-testid="order-attachment-input"
                        @change="onPicked" />
                    <Button
                        size="sm" variant="outline" :disabled="uploading"
                        @click="pickFiles">
                        <Icon name="lucide:upload" class="w-4 h-4 mr-1.5" />
                        {{ uploading ? 'Uploading…' : 'Upload' }}
                    </Button>
                </div>
            </div>
            <CardDescription>
                Attach invoices, delivery notes, or other documents to this order
            </CardDescription>
        </CardHeader>
        <CardContent>
            <button
                v-if="attachments.length === 0"
                type="button"
                data-testid="order-attachment-drop"
                class="block w-full text-center py-8 border-2 border-dashed rounded-lg cursor-pointer hover:border-primary/50 hover:bg-muted/30 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
                :class="dragging ? 'border-primary bg-primary/5' : ''"
                :disabled="uploading"
                @click="pickFiles"
                @dragenter.prevent="onDragOver"
                @dragover.prevent="onDragOver"
                @dragleave="dragging = false"
                @drop.prevent="onDrop">
                <Icon name="lucide:paperclip" class="mx-auto h-8 w-8 text-muted-foreground mb-2" />
                <span class="block text-sm text-muted-foreground">
                    {{ uploading ? 'Uploading…' : 'Drop an invoice PDF here or click to upload' }}
                </span>
            </button>
            <div v-else class="space-y-2">
                <div
                    v-for="att in attachments" :key="att.id"
                    class="flex items-center gap-3 p-3 rounded-lg border bg-muted/20 hover:bg-muted/40 transition-colors">
                    <Icon :name="fileIcon(att.mime_type)" class="w-8 h-8 text-muted-foreground flex-shrink-0" />
                    <div class="flex-1 min-w-0">
                        <div class="font-medium text-sm truncate">{{ att.filename }}</div>
                        <div class="text-xs text-muted-foreground flex flex-wrap items-center gap-x-2 gap-y-1">
                            <span v-if="att.file_size" class="whitespace-nowrap">{{ formatBytes(att.file_size) }}</span>
                            <span v-if="att.created_at" class="whitespace-nowrap">{{ formatDate(att.created_at) }}</span>
                            <Badge variant="outline" class="text-xs py-0">{{ att.category }}</Badge>
                        </div>
                    </div>
                    <div class="flex gap-1 flex-shrink-0">
                        <a :href="getDownloadUrl(att)" target="_blank" download>
                            <Button size="icon" variant="ghost" title="Download">
                                <Icon name="lucide:download" class="w-4 h-4" />
                            </Button>
                        </a>
                        <Button
                            size="icon" variant="ghost"
                            class="text-destructive hover:text-destructive hover:bg-destructive/10"
                            title="Delete" @click="emit('remove', att)">
                            <Icon name="lucide:trash" class="w-4 h-4" />
                        </Button>
                    </div>
                </div>
                <!-- drop zone when attachments already exist -->
                <button
                    type="button"
                    data-testid="order-attachment-drop"
                    class="flex w-full items-center justify-center p-3 border-2 border-dashed rounded-lg cursor-pointer hover:border-primary/50 hover:bg-muted/30 transition-colors text-sm text-muted-foreground gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
                    :class="dragging ? 'border-primary bg-primary/5' : ''"
                    :disabled="uploading"
                    @click="pickFiles"
                    @dragenter.prevent="onDragOver"
                    @dragover.prevent="onDragOver"
                    @dragleave="dragging = false"
                    @drop.prevent="onDrop">
                    <Icon name="lucide:upload" class="w-4 h-4" />
                    {{ uploading ? 'Uploading…' : 'Add another file' }}
                </button>
            </div>
        </CardContent>
    </Card>
</template>
