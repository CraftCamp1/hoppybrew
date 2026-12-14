<script setup lang="ts">
/**
 * The "Water Chemistry Profiles" card: the profiles of the chosen tab and
 * their row actions. Extracted from pages/profiles/water.vue (#66); the
 * buttons only say which action was asked for.
 */
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type { WaterProfileRow } from '@/composables/waterProfilePage'

defineProps<{ profiles: WaterProfileRow[] }>()
const emit = defineEmits<{
  view: [profile: WaterProfileRow]
  apply: [profile: WaterProfileRow]
  edit: [profile: WaterProfileRow]
  delete: [profile: WaterProfileRow]
}>()
</script>

<template>
  <!-- Water Profiles Table -->
  <Card>
    <CardHeader>
      <CardTitle>Water Chemistry Profiles</CardTitle>
      <!-- The count is in the page header (#122), not repeated here. -->
    </CardHeader>
    <CardContent>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Name</TableHead>
            <TableHead>Type</TableHead>
            <TableHead class="text-right">Ca²⁺</TableHead>
            <TableHead class="text-right">Mg²⁺</TableHead>
            <TableHead class="text-right">Na⁺</TableHead>
            <TableHead class="text-right">Cl⁻</TableHead>
            <TableHead class="text-right">SO₄²⁻</TableHead>
            <TableHead class="text-right">HCO₃⁻</TableHead>
            <TableHead class="text-center">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="profile in profiles" :key="profile.id">
            <TableCell class="font-medium">
              {{ profile.name }}
              <Badge v-if="profile.is_default" variant="outline" class="ml-2"
                >Default</Badge
              >
            </TableCell>
            <TableCell>
              <Badge
                :variant="
                  profile.profile_type === 'source' ? 'secondary' : 'default'
                "
              >
                {{ profile.profile_type }}
              </Badge>
            </TableCell>
            <TableCell class="text-right">{{ profile.calcium }}</TableCell>
            <TableCell class="text-right">{{ profile.magnesium }}</TableCell>
            <TableCell class="text-right">{{ profile.sodium }}</TableCell>
            <TableCell class="text-right">{{ profile.chloride }}</TableCell>
            <TableCell class="text-right">{{ profile.sulfate }}</TableCell>
            <TableCell class="text-right">{{
              profile.bicarbonate
            }}</TableCell>
            <TableCell class="text-center">
              <div class="flex justify-center gap-2">
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="View"
                  @click="emit('view', profile)"
                >
                  <Icon name="lucide:eye" class="h-4 w-4" />
                  <span class="sr-only">View</span>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Apply Profile"
                  @click="emit('apply', profile)"
                >
                  <Icon name="lucide:check" class="h-4 w-4" />
                  <span class="sr-only">Apply</span>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Edit"
                  :disabled="profile.is_default"
                  @click="emit('edit', profile)"
                >
                  <Icon name="lucide:pencil" class="h-4 w-4" />
                  <span class="sr-only">Edit</span>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Delete"
                  :disabled="profile.is_default"
                  @click="emit('delete', profile)"
                >
                  <Icon name="lucide:trash" class="h-4 w-4 text-destructive" />
                  <span class="sr-only">Delete</span>
                </Button>
              </div>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </CardContent>
  </Card>
</template>
