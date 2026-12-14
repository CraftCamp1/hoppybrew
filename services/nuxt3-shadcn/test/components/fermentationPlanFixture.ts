/**
 * Batch 34's plan as `GET /batches/34/fermentation/plan` returns it on the
 * evening of the pitch (7 Dec 2026, pitched 17:45 UTC; "now" 20:00 UTC).
 */
import type { FermentationPlan } from '@/composables/useFermentationSeries'

const PITCH = Date.parse('2026-12-07T17:45:00Z')
const DAY = 86_400_000
const at = (days: number) => new Date(PITCH + days * DAY).toISOString()

const STEPS = [
  { name: 'Primary', temperature_c: 18, ramp_days: 0, hold_days: 4, pressure_psi: 10, notes: 'Yeast eats most of the sugar.' },
  { name: 'Free rise / clean-up', temperature_c: 20, ramp_days: 1, hold_days: 2, pressure_psi: 12, notes: 'Warmth helps the yeast clean up.' },
  { name: 'Dry hop', temperature_c: 20, ramp_days: 0, hold_days: 4, pressure_psi: 10, notes: null },
  { name: 'Cold crash', temperature_c: 2, ramp_days: 1, hold_days: 2, pressure_psi: 15, notes: null },
  { name: 'Keg & carbonate', temperature_c: 3, ramp_days: 0, hold_days: 7, pressure_psi: 13, notes: null },
]

export function batch34Plan(overrides: Partial<FermentationPlan> = {}): FermentationPlan {
  let cursor = 0
  const steps = STEPS.map((s, index) => {
    const start = cursor
    const holdStart = start + s.ramp_days
    const end = holdStart + s.hold_days
    cursor = end
    return {
      index,
      step_order: index + 1,
      name: s.name,
      step_type: null as string | null,
      temperature_c: s.temperature_c,
      pressure_psi: s.pressure_psi,
      pressure_bar: Math.round(s.pressure_psi * 0.0689476 * 100) / 100,
      ramp_days: s.ramp_days,
      hold_days: s.hold_days,
      total_days: s.ramp_days + s.hold_days,
      notes: s.notes,
      start: at(start),
      hold_start: at(holdStart),
      end: at(end),
    }
  })
  const target = steps.flatMap((s, i) => {
    const prev = i > 0 ? steps[i - 1].temperature_c : null
    const points = [
      {
        time: s.start!,
        temperature_c: s.ramp_days > 0 && prev != null ? prev : s.temperature_c,
        pressure_psi: s.pressure_psi,
        pressure_bar: s.pressure_bar,
        step_index: i,
      },
    ]
    if (s.hold_start !== s.start) {
      points.push({ time: s.hold_start!, temperature_c: s.temperature_c, pressure_psi: s.pressure_psi, pressure_bar: s.pressure_bar, step_index: i })
    }
    points.push({ time: s.end!, temperature_c: s.temperature_c, pressure_psi: s.pressure_psi, pressure_bar: s.pressure_bar, step_index: i })
    return points
  })
  return {
    batch_id: 34,
    profile: { id: 103, name: "Autumn's Amber - US-05 amber IPA", is_pressurized: true },
    started_at: at(0),
    now: '2026-12-07T20:00:00Z',
    status: 'in_progress',
    ends_at: at(21),
    steps,
    current_index: 0,
    current_phase: 'hold',
    day_of_step: 1,
    next_index: 1,
    next_starts_at: at(4),
    target,
    ...overrides,
  }
}

export const NOW_ON_PITCH_EVENING = Date.parse('2026-12-07T20:00:00Z')
