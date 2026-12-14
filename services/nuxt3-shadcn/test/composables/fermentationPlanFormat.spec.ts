import { describe, expect, it } from 'vitest'
import {
  currentStep,
  nextStep,
  relativeTo,
  stepDays,
  targetTemperatureText,
} from '@/composables/fermentationPlanFormat'
import { batch34Plan } from '../components/fermentationPlanFixture'

describe('fermentation plan wording (strip and Plan view)', () => {
  it('names the current and next step', () => {
    const plan = batch34Plan()
    expect(currentStep(plan)?.name).toBe('Primary')
    expect(nextStep(plan)?.name).toBe('Free rise / clean-up')
    expect(currentStep(null)).toBeNull()
    expect(nextStep(batch34Plan({ next_index: null }))).toBeNull()
  })

  it('says the target, or the ramp towards it', () => {
    expect(targetTemperatureText(batch34Plan())).toBe('18 °C')
    expect(
      targetTemperatureText(batch34Plan({ current_index: 1, current_phase: 'ramp' }))
    ).toBe('Ramping 18 °C → 20 °C')
    expect(targetTemperatureText(batch34Plan({ current_index: null }))).toBe('—')
  })

  it('counts days and time to go', () => {
    expect(stepDays(batch34Plan().steps[1])).toBe(3)
    const now = '2026-12-07T20:00:00Z'
    expect(relativeTo('2026-12-11T17:45:00Z', now)).toBe('in 4 days')
    expect(relativeTo('2026-12-08T01:00:00Z', now)).toBe('in 5 hours')
    expect(relativeTo('2026-12-07T19:00:00Z', now)).toBe('now')
    expect(relativeTo(null, now)).toBe('')
  })
})
