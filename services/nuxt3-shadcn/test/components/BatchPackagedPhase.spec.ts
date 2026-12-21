/**
 * The packaged phase card and the packaging record it renders (T7b2).
 *
 * The card was a placeholder saying "Packaged phase component - placeholder
 * for now", so the record a brewer had just entered was nowhere on screen. It
 * now renders through `BatchMeasuredResults`, which is also what the batch
 * page uses for the measured numbers -- one component owns "what was actually
 * recorded", so the two cannot drift into disagreeing about the same OG.
 *
 * The rule under test is the house rule: a field that was never recorded says
 * "not recorded". Never 0 -- a batch with no measured FG did not finish at
 * 1.000 -- and never a bare dash, which reads like a value somebody entered.
 */
import { afterEach, beforeEach, describe, it, expect } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { mount } from '@vue/test-utils'
import BatchPackagedPhase from '@/components/batch/BatchPackagedPhase.vue'
import BatchMeasuredResults from '@/components/batch/BatchMeasuredResults.vue'
import { atBrewerTime, localDay, restoreClock } from '../utils/brewerClock'

const cardStubs = {
  Card: { template: '<div><slot /></div>' },
  CardHeader: { template: '<div><slot /></div>' },
  CardTitle: { template: '<div><slot /></div>' },
  CardDescription: { template: '<div><slot /></div>' },
  CardContent: { template: '<div><slot /></div>' },
  Icon: true,
  // Their own specs; here only whether they are shown.
  BatchCarbonationGuide: { props: ['batch'], template: '<div data-testid="guide-stub" />' },
  FermentationTracker: {
    props: ['batchId', 'phase', 'conditioningStart', 'packagedOn', 'asBrewed'],
    template: '<div data-testid="tracker-stub" :data-phase="phase" />',
  },
}

const mountPhase = (batch: any) =>
  mount(BatchPackagedPhase, {
    props: { batch },
    global: { stubs: cardStubs },
  })

const mountRecord = (batch: any) =>
  mount(BatchMeasuredResults, {
    props: { batch, section: 'packaging' },
    global: { stubs: cardStubs },
  })

/** A full record, as the sheet writes one. */
const KEGGED = {
  id: 11,
  status: 'packaging',
  packaging_date: '2026-10-21',
  package_type: 'keg',
  packaged_volume_l: 19,
  measured_og: 1.054,
  measured_fg: 1.012,
  measured_abv: 5.5,
  carbonation_method: 'forced',
  target_co2_volumes: 2.4,
  carb_pressure_psi: 10.8,
  carb_temp_c: 4,
  ready_to_drink_date: '2026-10-28',
  co2_volumes: 2.4,
}

/**
 * Live batch 4 as the 0065 backfill left it, then archived: a bottling date
 * from the 2021 import, priming, an imported ABV, and nothing else.
 */
const BACKFILLED = {
  id: 4,
  status: 'archived',
  packaging_date: '2021-12-27',
  package_type: null as string | null,
  packaged_volume_l: null as number | null,
  measured_og: null as number | null,
  measured_fg: null as number | null,
  measured_abv: 5.6,
  carbonation_method: 'priming',
  target_co2_volumes: null as number | null,
  priming_sugar_type: null as string | null,
  priming_sugar_g: null as number | null,
  priming_temp_c: null as number | null,
  ready_to_drink_date: null as string | null,
  co2_volumes: null as number | null,
}

describe('BatchPackagedPhase', () => {
  it('shows the record instead of a placeholder', () => {
    const wrapper = mountPhase(KEGGED)

    expect(wrapper.text()).not.toContain('placeholder')
    expect(wrapper.find('[data-testid="packaging-record"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('21 Oct 2026')
    expect(wrapper.text()).toContain('Keg')
  })

  it('offers Mark Complete only while the batch is in packaging', async () => {
    // The phase icons let any batch be looked at from any phase, so this card
    // renders for an archived batch too -- where finishing it is not an
    // action that exists.
    const packaging = mountPhase(KEGGED)
    const button = packaging.find('[data-testid="mark-complete"]')
    expect(button.exists()).toBe(true)
    await button.trigger('click')
    expect(packaging.emitted('complete-batch')).toHaveLength(1)

    // T7d point 5: the button is **absent** on a finished batch, not present
    // and disabled. A disabled control is still an invitation, and this one
    // was sitting under the sentence "Beer has been packaged and is
    // carbonating" on a batch archived in 2021.
    const archived = mountPhase(BACKFILLED)
    expect(archived.find('[data-testid="mark-complete"]').exists()).toBe(false)
    expect(
      archived.find('[data-testid="packaged-readonly-note"]').exists()
    ).toBe(true)
  })

  /**
   * T7d point 5, the wording. This card described every batch it rendered as
   * "Beer has been packaged and is carbonating" -- present tense, on 28
   * archived batches whose beer was drunk years ago, and on 2 complete ones.
   * The tense now follows `batch.status`, not the phase being viewed.
   */
  it('describes a finished batch in the past tense', () => {
    const archived = mountPhase(BACKFILLED).find(
      '[data-testid="packaged-headline"]'
    )
    expect(archived.text()).toBe('This beer was packaged and is finished.')
    expect(archived.text()).not.toContain('carbonating')

    const complete = mountPhase({ ...BACKFILLED, status: 'complete' })
    expect(
      complete.find('[data-testid="packaged-headline"]').text()
    ).not.toContain('carbonating')
  })

  it('still says a batch in packaging is carbonating', () => {
    // The present tense is right here, and dropping it would have been the
    // opposite mistake.
    const wrapper = mountPhase({ ...KEGGED, ready_to_drink_date: null })
    expect(
      wrapper.find('[data-testid="packaged-headline"]').text()
    ).toContain('carbonating')
  })

  it('warns softly when the ready-to-drink date is still in the future', () => {
    // Design note 4.3: nothing is required to mark a batch complete. A
    // sentence next to the button, never a block -- the brewer is standing next
    // to a fermenter with wet hands and a refused transition is worse than a
    // record with a gap.
    // Five days on, on the brewer's calendar, as the card counts (#604). This
    // was the UTC day, which is a day short for the first hour after midnight
    // in Berlin: the card then said "4 days away".
    const wrapper = mountPhase({
      ...KEGGED,
      ready_to_drink_date: localDay(5),
    })

    const warning = wrapper.find('[data-testid="not-ready-warning"]')
    expect(warning.exists()).toBe(true)
    expect(warning.text()).toContain('5 days away')
    expect(warning.text()).toContain('still mark it complete')
    // And the button is not disabled by it.
    expect(
      wrapper.find('[data-testid="mark-complete"]').attributes('disabled')
    ).toBeUndefined()
  })

  describe('just after midnight, while UTC is still on the day before', () => {
    beforeEach(() => atBrewerTime())
    afterEach(restoreClock)

    it('counts the days to the ready-to-drink date from the local day', () => {
      // 00:30 on the 12th in Berlin; 23:30 on the 11th in UTC.
      const warning = (ready_to_drink_date: string) =>
        mountPhase({ ...KEGGED, ready_to_drink_date }).find(
          '[data-testid="not-ready-warning"]'
        )

      expect(warning('2026-12-17').text()).toContain('5 days away')
      // Ready today is not "1 day away", which is what counting from the UTC
      // day would say.
      expect(warning('2026-12-12').exists()).toBe(false)
    })
  })

  it('shows no warning when there is no ready-to-drink date', () => {
    // Null, not 0 and not "ready today": `ready_to_drink_date` is empty on all
    // 33 of live's backfilled batches, because 0065 had no honest source.
    const wrapper = mountPhase({ ...KEGGED, ready_to_drink_date: null })
    expect(wrapper.find('[data-testid="not-ready-warning"]').exists()).toBe(
      false
    )
  })
  it('says a batch with no packaging record must be packaged first (#640)', () => {
    const wrapper = mountPhase({ ...KEGGED, packaging_date: null })
    const note = wrapper.find('[data-testid="no-packaging-record"]')
    expect(note.exists()).toBe(true)
    expect(note.text()).toContain('Package Beer')
    expect(mountPhase(KEGGED).find('[data-testid="no-packaging-record"]').exists()).toBe(false)
  })

  /**
   * #664: the dead end. The server refuses `complete` without a packaging
   * record (#640), and Package Beer only works from conditioning, so a batch
   * sitting in packaging without a record could neither finish nor be
   * packaged. "Go to Conditioning" only switched the view, which then said
   * "This batch is packaging, so there is nothing to package". The card now
   * moves the batch back, which the status route allows.
   */
  it('moves a packaging batch with no record back to conditioning (#664)', async () => {
    const wrapper = mountPhase({ ...KEGGED, packaging_date: null })
    const back = wrapper.find('[data-testid="back-to-conditioning"]')
    expect(back.exists()).toBe(true)
    expect(back.text()).toContain('Back to conditioning')
    await back.trigger('click')
    expect(wrapper.emitted('back-to-conditioning')).toHaveLength(1)
    // Viewing a phase is not moving the batch: the old button only did that.
    expect(wrapper.emitted('view-phase')).toBeUndefined()
  })

  it('does not offer Mark Complete to a batch the server would refuse (#664)', () => {
    // Pressing it could only fetch the #640 refusal as a toast.
    const wrapper = mountPhase({ ...KEGGED, packaging_date: null })
    expect(wrapper.find('[data-testid="mark-complete"]').exists()).toBe(false)
    // With a record, finishing is the one action and there is no way back here.
    const recorded = mountPhase(KEGGED)
    expect(recorded.find('[data-testid="mark-complete"]').exists()).toBe(true)
    expect(recorded.find('[data-testid="back-to-conditioning"]').exists()).toBe(false)
  })

  it('does not call a batch with no record packaged (#664)', () => {
    const headline = mountPhase({ ...KEGGED, packaging_date: null })
      .find('[data-testid="packaged-headline"]')
      .text()
    expect(headline).not.toContain('carbonating')
    expect(headline).toContain('no packaging run is recorded')
  })

  it('offers no way back on a finished batch', () => {
    const archived = mountPhase({ ...BACKFILLED, packaging_date: null })
    expect(archived.find('[data-testid="back-to-conditioning"]').exists()).toBe(false)
  })
})

describe('BatchMeasuredResults, packaging section', () => {
  it('writes "not recorded" for every empty historic field', () => {
    const text = mountRecord(BACKFILLED).text()

    // What the import did give: a bottling date and an ABV.
    expect(text).toContain('27 Dec 2021')
    expect(text).toContain('5.6%')
    expect(text).toContain('Priming sugar')

    // What it never gave. Three of these would be "0" or "0.0" if the card
    // formatted a null like a number.
    expect(text).not.toMatch(/\b0\.0\s*L\b/)
    expect(text).not.toMatch(/\b0\.000\b/)
    expect(text).not.toMatch(/\b0\.0\s*g\b/)
    // Four empty fields on this record: package type, volume, OG, FG, sugar
    // type, sugar amount, temperature, target, ready date.
    const notRecorded = text.match(/not recorded/g) ?? []
    expect(notRecorded.length).toBeGreaterThanOrEqual(8)
  })

  it('shows the derived carbonation only where the record supports it', () => {
    // A full forced record: the backend derived 2.40 volumes from the stored
    // pressure and temperature.
    expect(
      mountRecord(KEGGED).find('[data-testid="packaging-achieved-co2"]').exists()
    ).toBe(true)
    expect(mountRecord(KEGGED).text()).toContain('2.40')

    // Batch 4 is primed but has no sugar amount and no temperature, so there
    // is no answer. Inventing one would be worse than leaving it out.
    expect(
      mountRecord(BACKFILLED)
        .find('[data-testid="packaging-achieved-co2"]')
        .exists()
    ).toBe(false)
  })

  it('shows only the carbonation branch that was used', () => {
    const forced = mountRecord(KEGGED).text()
    expect(forced).toContain('Keg pressure')
    expect(forced).toContain('10.8 psi')
    expect(forced).not.toContain('Priming sugar amount')

    const primed = mountRecord(BACKFILLED).text()
    expect(primed).toContain('Priming sugar amount')
    expect(primed).not.toContain('Keg pressure')
  })

  it('says so plainly when nothing was recorded at all', () => {
    const text = mountRecord({ id: 34, status: 'packaging' }).text()

    expect(text).toContain('Nothing has been recorded')
    expect(text).toContain('not recorded')
    expect(text).not.toContain('0')
  })

  it('prefers the batch columns over the import blob for OG, FG and ABV', () => {
    // A batch packaged through the sheet records its own gravities; the blob
    // is where the 2021 imports keep theirs. The columns are the newer truth.
    const wrapper = mount(BatchMeasuredResults, {
      props: {
        batch: asBatch({
          measured_og: 1.06,
          measured_fg: 1.01,
          measured_abv: 6.6,
          brewfather_data: {
            measured: { measuredOg: 1.044, measuredFg: 1.02, measuredAbv: 3.1 },
          },
        }),
      },
      global: { stubs: cardStubs },
    })

    const text = wrapper.text()
    expect(text).toContain('1.060')
    expect(text).toContain('6.6%')
    expect(text).not.toContain('1.044')
    expect(text).not.toContain('3.1%')
  })
})

describe('BatchPackagedPhase: still carbonating', () => {
  it('shows the carbonation guide for a kegged batch in packaging', () => {
    const wrapper = mountPhase({ ...KEGGED })
    expect(wrapper.find('[data-testid="guide-stub"]').exists()).toBe(true)
  })

  it('leaves it out once the beer is finished, or for primed bottles', () => {
    expect(mountPhase({ ...KEGGED, status: 'complete' }).find('[data-testid="guide-stub"]').exists()).toBe(false)
    expect(
      mountPhase({ ...KEGGED, package_type: 'bottles', carbonation_method: 'priming' })
        .find('[data-testid="guide-stub"]')
        .exists()
    ).toBe(false)
  })

  it('shows the whole-batch trend', () => {
    const tracker = mountPhase({ ...KEGGED }).find('[data-testid="tracker-stub"]')
    expect(tracker.attributes('data-phase')).toBe('conditioning')
  })
})
