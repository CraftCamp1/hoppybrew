/**
 * Equipment selection in the batch planning phase.
 *
 * The report was "when I select the equipment it's not saved to the plan". It
 * was saved: the 2026-10-25 live dump has `equipment_id` set on all 34
 * batches, and batch 34 -- the one in the report -- has pointed at profile 2
 * (a 70 L pot, 50 L batch) since 2026-10-24. What was broken was showing
 * it back, because `e.id === String(props.batch.equipment_id)` asked whether
 * `2 === "2"`. The card then rendered "No equipment selected", and the water
 * and boil figures fell back to the 60 min / 10 %/hr / 2 L defaults.
 *
 * The first test below is that bug, written with number ids exactly as
 * `GET /equipment-profiles` sends them: it is red against the old comparison.
 *
 * Tested through `useBatchEquipmentSelection` rather than by mounting
 * `BatchPlanningPhase.vue` -- ~4800 lines with a dozen fetches in `onMounted`,
 * which is why the rules were extracted in the first place.
 */

import { describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import {
  useBatchEquipmentSelection,
  type EquipmentSelectionBatch,
} from '@/composables/useBatchEquipmentSelection'

/**
 * Two rows shaped like the real response: `id` is a **number**, because
 * `EquipmentProfile.id` is an `int` and JSON has no other option. Getting this
 * wrong in the fixture is the only way this suite could pass while the bug is
 * still there.
 */
const API_ROWS = [
  {
    id: 1,
    name: 'kettle 40',
    max_volume: 40,
    brewhouse_efficiency: 72,
    mash_efficiency: 80,
    evap_rate: 8,
    trub_chiller_loss: 1.5,
    notes: null as string | null,
  },
  {
    id: 2,
    name: 'Kettle 70L',
    max_volume: 70,
    brewhouse_efficiency: 75,
    mash_efficiency: 82,
    evap_rate: 9,
    trub_chiller_loss: 2.5,
    notes: null,
  },
]

function selection(
  initial: EquipmentSelectionBatch | null = { equipment_id: null },
  rows: unknown[] = API_ROWS
) {
  const batch = ref<EquipmentSelectionBatch | null>(initial)
  const onSave = vi.fn()
  const loadProfiles = vi.fn(async () => rows)
  return {
    batch,
    onSave,
    loadProfiles,
    ...useBatchEquipmentSelection(batch, onSave, loadProfiles),
  }
}

describe('the plan shows the equipment it was saved with', () => {
  it('restores the batch equipment from a number id', async () => {
    // Batch 34's actual state on live.
    const { selected, selectedId, refresh } = selection({ equipment_id: 2 })

    await refresh()
    await nextTick()

    expect(selected.value?.name).toBe('Kettle 70L')
    expect(selectedId.value).toBe('2')
  })

  it('restores when the batch arrives after the profile list', async () => {
    // Two independent fetches, no guaranteed order: the list can win.
    const { batch, selected, refresh } = selection(null)

    await refresh()
    await nextTick()
    expect(selected.value).toBeNull()

    batch.value = { equipment_id: 1 }
    await nextTick()

    expect(selected.value?.name).toBe('kettle 40')
  })

  it('restores when the profile list arrives after the batch', async () => {
    const { selected, refresh } = selection({ equipment_id: 1 })

    // Before the list lands there is nothing to resolve the id against, and
    // the card is honestly empty rather than wrong.
    await nextTick()
    expect(selected.value).toBeNull()

    await refresh()
    await nextTick()

    expect(selected.value?.name).toBe('kettle 40')
  })

  it('carries the figures the water maths needs', async () => {
    // `waterLossParams` reads these off `selected`; while the restore was
    // broken they silently used 10 %/hr and 2 L.
    //
    // `boil_time` and `batch_size` used to be asserted here too and are gone
    // with the columns (#451): a boil time belongs to the recipe, and
    // `equipmentBoilTime` reads it from the batch's recipe copy now.
    const { selected, refresh } = selection({ equipment_id: 2 })

    await refresh()
    await nextTick()

    expect(selected.value?.evap_rate).toBe(9)
    expect(selected.value?.trub_chiller_loss).toBe(2.5)
    expect(selected.value?.max_volume).toBe(70)
  })

  it('shows nothing when the batch has no equipment', async () => {
    const { selected, selectedId, refresh } = selection({ equipment_id: null })

    await refresh()
    await nextTick()

    // Not profile 1, and not a 0: a missing value is never shown as a value.
    expect(selected.value).toBeNull()
    expect(selectedId.value).toBeNull()
  })

  it('clears the card when the equipment is taken off the batch', async () => {
    const { batch, selected, refresh } = selection({ equipment_id: 2 })

    await refresh()
    await nextTick()
    expect(selected.value?.name).toBe('Kettle 70L')

    batch.value = { equipment_id: null }
    await nextTick()

    expect(selected.value).toBeNull()
  })

  it('shows nothing when the batch points at a profile that is gone', async () => {
    // `equipment_id` is `ON DELETE SET NULL`, so this is a near-impossible
    // state -- but guessing at a profile would be worse than an empty card.
    const { selected, refresh } = selection({ equipment_id: 99 })

    await refresh()
    await nextTick()

    expect(selected.value).toBeNull()
  })
})

describe('picking equipment writes it to the batch', () => {
  it('sends equipment_id as the number the API wants', async () => {
    const { onSave, profiles, select, confirm, refresh } = selection()

    await refresh()
    select(profiles.value[1])
    confirm()

    // A number, not "2": `BatchUpdate.equipment_id` is `Optional[int]`.
    expect(onSave).toHaveBeenCalledWith({ equipment_id: 2 })
  })

  it('shows the pick on the card without waiting for the refetch', async () => {
    // The parent reloads the batch after every save, and reloading unmounts
    // this card -- but between the click and that, the card must already read
    // the way the brewer expects.
    const { selected, profiles, select, confirm, refresh } = selection()

    await refresh()
    select(profiles.value[0])
    confirm()

    expect(selected.value?.name).toBe('kettle 40')
  })

  it('closes the dialog on confirm and not before', async () => {
    const { dialogOpen, profiles, select, confirm, refresh } = selection()

    await refresh()
    dialogOpen.value = true
    select(profiles.value[0])
    expect(dialogOpen.value).toBe(true)

    confirm()

    expect(dialogOpen.value).toBe(false)
  })

  it('writes nothing when no row is ticked', async () => {
    const { onSave, confirm, refresh } = selection()

    await refresh()
    confirm()

    expect(onSave).not.toHaveBeenCalled()
  })

  it('refuses an id that is not a whole number instead of clearing', async () => {
    // `NaN` serialises to `null`, and a `null` here would wipe the brewhouse
    // the brewer already had.
    const { onSave, selected, profiles, select, confirm, refresh } = selection(
      { equipment_id: null },
      [{ ...API_ROWS[0], id: '2x' }]
    )

    await refresh()
    select(profiles.value[0])
    confirm()

    expect(onSave).not.toHaveBeenCalled()
    expect(selected.value).toBeNull()
  })

  it('leaves an open dialog alone when the batch is refetched underneath it', async () => {
    // Rule 3: a background refetch must not move the tick out from under
    // somebody who is mid-choice.
    const { batch, dialogOpen, selectedId, profiles, select, refresh } =
      selection({ equipment_id: 1 })

    await refresh()
    await nextTick()
    dialogOpen.value = true
    select(profiles.value[1])

    batch.value = { equipment_id: 1 }
    await nextTick()

    expect(selectedId.value).toBe('2')
  })
})

describe('the profile list', () => {
  it('normalises ids to strings at the boundary', async () => {
    const { profiles, refresh } = selection()

    await refresh()

    expect(profiles.value.map((p) => p.id)).toEqual(['1', '2'])
  })

  it('reports while it is loading and stops when it is done', async () => {
    const { loading, refresh } = selection()

    const inFlight = refresh()
    expect(loading.value).toBe(true)

    await inFlight
    expect(loading.value).toBe(false)
  })

  it('leaves the list empty and stops loading when the fetch fails', async () => {
    const batch = ref<EquipmentSelectionBatch | null>({ equipment_id: null })
    const failing = vi.fn(async () => {
      throw new Error('network down')
    })
    const consoleError = vi
      .spyOn(console, 'error')
      .mockImplementation(() => undefined)

    const { profiles, loading, refresh } = useBatchEquipmentSelection(
      batch,
      vi.fn(),
      failing as unknown as () => Promise<unknown[]>
    )

    // The dialog's own empty state is the message; it already offers
    // "Create Equipment Profile".
    await expect(refresh()).resolves.toBeUndefined()
    expect(profiles.value).toEqual([])
    expect(loading.value).toBe(false)

    consoleError.mockRestore()
  })
})
