<script setup lang="ts">
/**
 * The product view's "Add to Shopping List" dialog: quantity, priority and an
 * optional reason. Extracted from pages/products/[id]/index.vue (#66); the
 * values and the request live in useProductDetail on the page.
 */
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import type { WantedItemPriority } from '@/composables/useInventoryLedger'

const open = defineModel<boolean>('open', { default: false })
const quantity = defineModel<number>('quantity', { required: true })
const priority = defineModel<WantedItemPriority>('priority', { required: true })
const reason = defineModel<string>('reason', { required: true })
defineProps<{
  productName?: string
  adding: boolean
}>()
const emit = defineEmits<{ add: [] }>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Add to Shopping List</DialogTitle>
        <DialogDescription>
          Add {{ productName }} to your shopping list
        </DialogDescription>
      </DialogHeader>
      <div class="space-y-4">
        <div>
          <Label>Quantity</Label>
          <Input v-model.number="quantity" type="number" min="1" step="1" />
        </div>
        <div>
          <Label>Priority</Label>
          <Select v-model="priority">
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="low">Low</SelectItem>
              <SelectItem value="normal">Normal</SelectItem>
              <SelectItem value="high">High</SelectItem>
              <SelectItem value="urgent">Urgent</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div>
          <Label>Reason (optional)</Label>
          <Textarea v-model="reason" placeholder="Why do you need this?" rows="2" />
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button :disabled="adding" @click="emit('add')">
          <Icon v-if="adding" name="lucide:loader-2" class="w-4 h-4 mr-2 animate-spin" />
          Add to List
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
