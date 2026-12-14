/**
 * The measured brewhouse efficiency, where it now shows (#457).
 *
 * What these hold down:
 *  1. The planner's equipment card keeps the recipe's OG at its own planned
 *     efficiency, and beside it shows the OG at the efficiency the pot
 *     measured -- with #525's source label -- but only once a brew has
 *     measured it. A typed or default efficiency gets no such line.
 *  2. Only the mashed part of the OG moves with the efficiency; kettle sugar
 *     (its share worked out by the backend) stays put.
 *  3. The results table at the end sets the measured brewhouse efficiency
 *     against the recipe's, right after the OG, and says "not recorded" with
 *     what is missing rather than showing the recipe's figure.
 *
 * The worked example is batch 34 on live (SELECTs only, 10 Dec 2026): OG
 * 1.060 planned at 75 %, all grain; 1.060 measured with 52 L into the
 * fermenter, which the backend works out at 74.2 % over pot 2's one measured
 * brew (`test_batch_34_worked_example` in `test_brew_losses.py`).
 */
import { describe, it, expect } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { mount } from '@vue/test-utils'
import EquipmentProfileCard from '@/components/batch/EquipmentProfileCard.vue'
import BatchAsBrewed from '@/components/batch/BatchAsBrewed.vue'
import BatchCompletedPhase from '@/components/batch/BatchCompletedPhase.vue'
import {
  measuredOgHint,
  ogAtEfficiency,
  type PlannedOgBasis,
} from '@/composables/useBatchEquipmentSelection'
import { brewhouseEfficiencyRow, resultRows, type AsBrewed } from '@/composables/asBrewed'
import type { BrewLosses, EfficiencyFigure } from '@/composables/brewVolumes'

const BATCH_34_BASIS: PlannedOgBasis = { og: 1.06, efficiency_pct: 75, kettle_sugar_share: 0 }

// Pot 2, "Kettle 70 L": brewhouse efficiency typed as 75.8 %, and
// measured at 74.2 % over batch 34.
const POT_2 = {
  name: 'Kettle 70 L',
  max_volume: 70,
  brewhouse_efficiency: 75.8,
  evap_rate: 0,
  trub_chiller_loss: 1,
  measured_from_brews: {
    brewhouse_efficiency_pct: { mean: 74.2, brews: 1 },
    grain_absorption_l_per_kg: { mean: 0.797, brews: 1 },
  },
}

describe('the recipe OG at another efficiency', () => {
  it('moves every point of an all-grain OG with the efficiency (batch 34)', () => {
    // 60 points x 74.2 / 75 = 59.36 points.
    const og = ogAtEfficiency(BATCH_34_BASIS, 74.2)
    expect(og).toBeCloseTo(1.05936, 5)
    expect(og!.toFixed(3)).toBe('1.059')
  })

  it('leaves the kettle sugar part where it is', () => {
    // 1.050 at 75 %, 14.29 % of the points from sugar: at 60 % only the
    // other 85.71 % shrink, by 60/75. 50 x (0.8571 x 0.8 + 0.1429) = 41.43.
    const og = ogAtEfficiency({ og: 1.05, efficiency_pct: 75, kettle_sugar_share: 0.1429 }, 60)
    expect(og).toBeCloseTo(1.04143, 4)
    // All grain would have fallen further: 50 x 0.8 = 40 points.
    expect(ogAtEfficiency({ og: 1.05, efficiency_pct: 75, kettle_sugar_share: 0 }, 60)).toBeCloseTo(1.04, 5)
  })

  it('gives nothing when the recipe cannot say how its OG splits', () => {
    expect(ogAtEfficiency({ ...BATCH_34_BASIS, kettle_sugar_share: null }, 74.2)).toBeNull()
    expect(ogAtEfficiency({ ...BATCH_34_BASIS, og: null }, 74.2)).toBeNull()
    expect(ogAtEfficiency({ ...BATCH_34_BASIS, efficiency_pct: null }, 74.2)).toBeNull()
    expect(ogAtEfficiency(null, 74.2)).toBeNull()
  })

  it('hints only at a measured efficiency', () => {
    const hint = measuredOgHint(BATCH_34_BASIS, POT_2)
    expect(hint?.efficiency).toEqual({ value: 74.2, source: 'measured', brews: 1 })

    // The same pot before any brew measured it: the typed 75.8 % is no
    // measurement, so no hint.
    expect(measuredOgHint(BATCH_34_BASIS, { ...POT_2, measured_from_brews: null })).toBeNull()
    expect(measuredOgHint(BATCH_34_BASIS, {
      ...POT_2,
      measured_from_brews: { brewhouse_efficiency_pct: { mean: null, brews: 0 } },
    })).toBeNull()
    expect(measuredOgHint(BATCH_34_BASIS, null)).toBeNull()
  })
})

describe('the planner equipment card', () => {
  const mountCard = (equipment: any, plannedOg: PlannedOgBasis | null) =>
    mount(EquipmentProfileCard, { props: { equipment, plannedOg } })

  it("shows the OG at the pot's measured efficiency beside the recipe's own (batch 34)", () => {
    const wrapper = mountCard(POT_2, BATCH_34_BASIS)

    const row = wrapper.get('[data-testid="planned-og"]')
    // The recipe's own figures, as they are.
    expect(row.text()).toContain('1.060 at 75% planned')
    expect(wrapper.get('[data-testid="og-at-measured"]').text()).toBe('At your measured 74.2%: OG 1.059')
    // #525's source label.
    expect(wrapper.get('[data-testid="source-og-at-measured"]').text()).toBe('measured over 1 brew')
    // The efficiency row above it says the same.
    expect(wrapper.get('[data-testid="source-brewhouse-efficiency"]').text()).toBe('measured over 1 brew')
  })

  it('counts the brews in the label', () => {
    const wrapper = mountCard(
      { ...POT_2, measured_from_brews: { brewhouse_efficiency_pct: { mean: 74, brews: 2 } } },
      { og: 1.059, efficiency_pct: 75, kettle_sugar_share: 0 }
    )
    expect(wrapper.get('[data-testid="og-at-measured"]').text()).toBe('At your measured 74%: OG 1.058')
    expect(wrapper.get('[data-testid="source-og-at-measured"]').text()).toBe('measured over 2 brews')
  })

  it('shows only the recipe OG while no brew on the pot has measured the efficiency', () => {
    const wrapper = mountCard({ ...POT_2, measured_from_brews: null }, BATCH_34_BASIS)

    expect(wrapper.get('[data-testid="planned-og"]').text()).toContain('1.060 at 75% planned')
    expect(wrapper.find('[data-testid="og-at-measured"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="source-brewhouse-efficiency"]').text()).toBe('from profile')
  })

  it('shows no hint when the split of the OG is unknown, and no row without an OG', () => {
    expect(
      mountCard(POT_2, { ...BATCH_34_BASIS, kettle_sugar_share: null })
        .find('[data-testid="og-at-measured"]').exists()
    ).toBe(false)
    expect(mountCard(POT_2, null).find('[data-testid="planned-og"]').exists()).toBe(false)
    expect(
      mountCard(POT_2, { og: null, efficiency_pct: 75, kettle_sugar_share: 0 })
        .find('[data-testid="planned-og"]').exists()
    ).toBe(false)
  })
})

// ---------------------------------------------------------------------------
// the results at the end
// ---------------------------------------------------------------------------

const notRecorded = (missing: string[]): EfficiencyFigure =>
  ({ status: 'not_recorded', pct: null, implausible_pct: null, missing })

const losses = (brewhouse: EfficiencyFigure, planned: number | null = 75): BrewLosses => ({
  steps: [],
  boil_minutes: 60,
  mash_efficiency: notRecorded(['post_boil_volume_l']),
  brewhouse_efficiency: brewhouse,
  planned_efficiency_pct: planned,
})

const BATCH_34_LOSSES = losses({ status: 'recorded', pct: 74.2, implausible_pct: null, missing: [] })

const AS_BREWED: AsBrewed = {
  basis: 'fermenter',
  figures: [
    { key: 'og', label: 'Original gravity', unit: '', value: 1.06, planned: 1.06, status: 'measured', note: null },
    { key: 'abv', label: 'ABV', unit: '%', value: 5.9, planned: 5.9, status: 'expected', note: null },
  ],
}

const stubs = {
  Card: { template: '<div><slot /></div>' },
  CardHeader: { template: '<div><slot /></div>' },
  CardTitle: { template: '<div><slot /></div>' },
  CardDescription: { template: '<div><slot /></div>' },
  CardContent: { template: '<div><slot /></div>' },
  AlertDialog: { template: '<div><slot /></div>' },
  AlertDialogContent: { template: '<div><slot /></div>' },
  AlertDialogHeader: { template: '<div><slot /></div>' },
  AlertDialogTitle: { template: '<h2><slot /></h2>' },
  AlertDialogDescription: { template: '<p><slot /></p>' },
  AlertDialogFooter: { template: '<div><slot /></div>' },
  BatchTasteSheet: true,
  BatchBrewVolumesSheet: true,
  Icon: true,
}

describe('the brewhouse efficiency row of the results', () => {
  it('sets the measured efficiency against the recipe (batch 34)', () => {
    expect(brewhouseEfficiencyRow(BATCH_34_LOSSES)).toEqual({
      key: 'brewhouse_efficiency',
      label: 'Brewhouse efficiency',
      status: 'measured',
      value: '74.2 %',
      planned: '75.0 %',
      change: '−0.8 %',
      note: null,
    })
  })

  it('reads "not recorded" with what it needs, never the recipe figure', () => {
    const row = brewhouseEfficiencyRow(losses(notRecorded(['fermenter_volume_l'])))
    expect(row?.status).toBe('not_recorded')
    expect(row?.value).toBeNull()
    expect(row?.planned).toBe('75.0 %')
    expect(row?.note).toMatch(/^Needs .*fermenter/)
  })

  it('says an impossible figure is one, and asks for the OG and volumes to be checked', () => {
    const row = brewhouseEfficiencyRow(
      losses({ status: 'inconsistent', pct: null, implausible_pct: 112.4, missing: [] })
    )
    expect(row?.value).toBeNull()
    expect(row?.note).toContain('112.4 %')
    expect(row?.note).toContain('Check the OG and the volumes')
  })

  it('sits right after the OG, and is absent without losses', () => {
    expect(resultRows(AS_BREWED, BATCH_34_LOSSES).map((r) => r.key)).toEqual([
      'og', 'brewhouse_efficiency', 'abv',
    ])
    expect(resultRows(AS_BREWED, null).map((r) => r.key)).toEqual(['og', 'abv'])
  })

  it('is in the as-brewed card', () => {
    const wrapper = mount(BatchAsBrewed, {
      props: { asBrewed: AS_BREWED, brewLosses: BATCH_34_LOSSES },
      global: { stubs },
    })
    const row = wrapper.get('[data-testid="as-brewed-brewhouse_efficiency"]')
    expect(row.attributes('data-status')).toBe('measured')
    expect(row.text()).toContain('Brewhouse efficiency')
    expect(row.text()).toContain('75.0 %')
    expect(row.text()).toContain('74.2 %')
    expect(row.text()).toContain('−0.8 %')
  })

  it('reaches the card from the complete phase', () => {
    const wrapper = mount(BatchCompletedPhase, {
      props: {
        batch: asBatch({
          id: 34, batch_name: 'Done', status: 'complete', as_brewed: AS_BREWED,
          brew_losses: BATCH_34_LOSSES, fermenter_volume_l: 52,
        }),
        history: [],
      },
      global: { stubs },
    })
    expect(wrapper.get('[data-testid="as-brewed-brewhouse_efficiency"]').text()).toContain('74.2 %')
  })
})
