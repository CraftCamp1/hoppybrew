/**
 * Carbonation estimates as `GET /batches/{id}/conditioning/carbonation`
 * answers, for the conditioning page's specs: a keg a week in, bottles two
 * weeks in, and a batch with no packaging record.
 */
import type { CarbonationEstimate } from '@/composables/fermentationSeries/conditioning'

/** Kegged on 14 Dec at 14:00 UTC, asked on 21 Dec at 12:00 UTC. */
export const KEG_ESTIMATE: CarbonationEstimate = {
  batch_id: 41,
  available: true,
  reason: null,
  method: 'keg',
  target: {
    volumes: 2.5,
    source: 'batch',
    temperature_c: 3,
    temperature_range_c: null,
    pressure_psi: 10.94,
    pressure_bar: 0.754,
  },
  started_at: '2026-12-14T14:00:00Z',
  as_of: '2026-12-21T12:00:00Z',
  start: {
    volumes: 1.27,
    source: 'estimate',
    estimated_volumes: 1.27,
    temperature_c: 22.7,
    pressure_psi: 10,
    pressure_bar: 0.689,
    temperature_source: 'readings',
    pressure_source: 'plan',
  },
  current_volumes: 2.386,
  percent: 95.4,
  settles_at_volumes: 2.506,
  conditions: { temperature_c: 3, pressure_psi: 11, pressure_bar: 0.758, source: 'reading' },
  outcome: 'carbonating',
  ready_at: '2026-12-22T01:00:00Z',
  time_constant_days: 3,
  curve: [
    { time: '2026-12-14T14:00:00Z', volumes: 1.27 },
    { time: '2026-12-16T14:00:00Z', volumes: 1.87 },
    { time: '2026-12-18T14:00:00Z', volumes: 2.18 },
    { time: '2026-12-20T14:00:00Z', volumes: 2.34 },
    { time: '2026-12-22T01:00:00Z', volumes: 2.4 },
  ],
}

/** The regulator set too low: the keg settles short of the target. */
export const SHORT_ESTIMATE: CarbonationEstimate = {
  ...KEG_ESTIMATE,
  current_volumes: 1.9,
  percent: 76,
  settles_at_volumes: 2.0,
  conditions: { temperature_c: 3, pressure_psi: 7.25, pressure_bar: 0.5, source: 'reading' },
  outcome: 'short',
  ready_at: null,
}

/** Bottled on 1 Dec, primed for 2.4 volumes, kept at 20 °C. */
export const BOTTLE_ESTIMATE: CarbonationEstimate = {
  batch_id: 42,
  available: true,
  reason: null,
  method: 'bottles',
  target: {
    volumes: 2.4,
    source: 'batch',
    temperature_c: null,
    temperature_range_c: [18, 22],
    pressure_psi: null,
    pressure_bar: null,
  },
  started_at: '2026-12-01T00:00:00Z',
  as_of: '2026-12-21T12:00:00Z',
  start: {
    volumes: 0.85,
    source: 'estimate',
    estimated_volumes: 0.85,
    temperature_c: 20,
    pressure_psi: 0,
    pressure_bar: 0,
    temperature_source: 'bottling',
    pressure_source: 'none',
  },
  current_volumes: 2.37,
  percent: 98.8,
  settles_at_volumes: 2.4,
  conditions: { temperature_c: 20, pressure_psi: null, pressure_bar: null, source: 'reading' },
  outcome: 'ready',
  ready_at: '2026-12-14T16:00:00Z',
  time_constant_days: 5,
  curve: [
    { time: '2026-12-01T00:00:00Z', volumes: 0.85 },
    { time: '2026-12-08T00:00:00Z', volumes: 2.02 },
    { time: '2026-12-14T16:00:00Z', volumes: 2.3 },
    { time: '2026-12-21T12:00:00Z', volumes: 2.37 },
  ],
}

/** Moved to conditioning with the status button: nothing to estimate from. */
export const NO_RECORD_ESTIMATE: CarbonationEstimate = {
  batch_id: 34,
  available: false,
  reason: 'no_packaging_record',
  method: null,
  target: {
    volumes: 2.5,
    source: 'request',
    temperature_c: 3,
    temperature_range_c: null,
    pressure_psi: 10.94,
    pressure_bar: 0.754,
  },
  curve: [],
}
