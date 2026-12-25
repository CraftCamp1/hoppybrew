/**
 * The control-room dashboard's data: one request, `GET /dashboard/summary`.
 *
 * The page used to fire five requests and decide "active" in the browser; the
 * rules now live in the backend (`modules/dashboard_summary.py`), where they
 * are tested without a browser. This composable only fetches and types the
 * result, so the tiles under `components/dashboard/` stay presentational and
 * can later be fed a public-safe variant by a guest page.
 *
 * `today` is the brewer's local date: "due today" and "overdue" are about the
 * brewer's day, not the server's UTC one.
 */

export type Severity = 'critical' | 'warning' | 'info'

export interface AttentionItem {
  kind: string
  severity: Severity
  title: string
  detail: string
  link: string
  batch_id?: number | null
  device_id?: number | null
  task_id?: number | null
  date?: string | null
  since?: string | null
}

export interface VesselPoint {
  time: string
  gravity: number | null
  temperature: number | null
  target_temperature_c: number | null
}

export interface DashboardVessel {
  device_id: number
  device_name: string
  device_type: string
  batch_id: number
  batch_name: string
  batch_status: string
  plan_status: 'no_profile' | 'not_started' | 'in_progress' | 'complete' | string
  step: {
    index: number
    count: number
    name: string | null
    phase: string | null
    day: number | null
    days: number | null
    target_temperature_c: number | null
    target_pressure_bar: number | null
    ends_at: string | null
  } | null
  next_step: {
    name: string | null
    starts_at: string | null
    target_temperature_c: number | null
  } | null
  gravity: number | null
  gravity_at: string | null
  temperature_c: number | null
  temperature_at: string | null
  pressure_bar: number | null
  target_temperature_c: number | null
  temperature_delta_c: number | null
  og: number | null
  og_source: 'measured' | 'recipe' | null
  attenuation_pct: number | null
  abv_pct: number | null
  /**
   * When a cider was back-sweetened, if it was: the ABV above then counts the
   * alcohol made before it, and the gravity's jump there raises no alert.
   */
  back_sweetened_at?: string | null
  battery_v: number | null
  battery_low: boolean
  last_seen_at: string | null
  interval_s: number | null
  quiet: boolean
  series: VesselPoint[]
}

export interface UpcomingItem {
  task_id: number
  batch_id: number
  batch_name: string
  title: string
  date: string
  days_until: number
  is_milestone: boolean
  milestone_type: string | null
}

export interface PipelineLane {
  status: string
  label: string
  litres: number
  batches: {
    id: number
    name: string
    batch_number: number | null
    litres: number | null
    brew_date: string | null
    /** The recipe's colour in SRM, for the glass. */
    est_color?: number | null
    /** What the batch makes; an answer from before the field is a beer's. */
    beverage_type?: string | null
  }[]
}

export interface Comparison {
  sample_size: number
  mean_delta: number | null
  last_planned: number | null
  last_actual: number | null
}

/**
 * The key figures of one beverage type, in the shapes of the totals: sent
 * once batches of more than one type have been brewed (`figures.by_type`).
 * No efficiency: that is a brewhouse's, and stays a beer's.
 */
export interface FiguresOfType {
  beverage_type: string
  /** "Beer", "Cider". */
  label: string
  litres_ytd: number
  batches_ytd: number
  og: Comparison
  fg: Comparison
  volume: Comparison
  attenuation: { sample_size: number; mean_pct: number | null }
}

export interface DashboardFigures {
  year: number
  litres_ytd: number
  batches_ytd: number
  litres_by_month: number[]
  next_ready: {
    batch_id: number
    batch_name: string
    date: string
    days_until: number
    /** What the batch makes, for the card's title; absent from an older server. */
    beverage_type?: string | null
  } | null
  /** Per type, when more than one has been brewed; else empty (or absent, from an older server). */
  by_type?: FiguresOfType[]
  og: Comparison
  fg: Comparison
  volume: Comparison
  attenuation: { sample_size: number; mean_pct: number | null }
  /**
   * Brewhouse efficiency (grain to fermenter): the mean over the newest brews
   * that measured it (`brew_losses`, derived on read, #457). `source` is
   * "none" while no brew has: there is then no figure, because the recipes'
   * planned value is not a measurement.
   */
  efficiency: { sample_size: number; mean_pct: number | null; source?: 'measured' | 'none' }
  stock: {
    total_items: number | null
    total_value: number | null
    low_stock_count: number | null
    expiring_soon_count: number | null
    shopping_count: number | null
    shopping_estimated_cost: number | null
  }
}

export interface SystemHealth {
  devices_assigned: number
  devices_reporting: number
  ntfy: {
    configured: boolean
    enabled: boolean
    last_status: string | null
    last_sent_at: string | null
  }
  app_version: string
}

export interface DashboardSummary {
  generated_at: string
  today: string
  attention: AttentionItem[]
  vessels: DashboardVessel[]
  upcoming: UpcomingItem[]
  pipeline: PipelineLane[]
  figures: DashboardFigures
  system: SystemHealth
  counts: { recipes: number; batches: number }
}

/** The browser's local date as YYYY-MM-DD (not `toISOString`, which is UTC). */
export function localIsoDate(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

export function useDashboardSummary() {
  const { buildUrl } = useApiConfig()

  /** Throws on failure, so the page can tell a fault from an empty brewery. */
  async function fetchSummary(today: string = localIsoDate()): Promise<DashboardSummary> {
    const response = await fetch(
      `${buildUrl('/dashboard/summary')}?today=${encodeURIComponent(today)}`
    )
    if (!response.ok) {
      throw new Error(`Dashboard summary failed: HTTP ${response.status}`)
    }
    return (await response.json()) as DashboardSummary
  }

  return { fetchSummary }
}
