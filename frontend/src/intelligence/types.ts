import type { Page, Row } from "@/business/ui"

export type SalesTotal = {
  revenue: string
  units: number
  lines: number
  costed_lines: number
  costed_revenue: string
  known_gross_profit: string | null
  known_margin_pct: number | null
}
export type Annual = { period: string; revenue: string; yoy_pct: number | null }
export type Monthly = Annual & { units: number; mom_pct: number | null }
export type RankedMedicine = { sku: string; name: string; units: number; revenue: string }
export type SalesReport = {
  start: string
  end: string
  first_full_month: string | null
  totals: SalesTotal
  trend: Monthly[]
  yearly: Annual[]
  categories: (SalesTotal & { category: string })[]
  top: RankedMedicine[]
  slow: RankedMedicine[]
}
export type Quality = {
  lines: number
  missing: Record<string, number>
  duplicate_references: number
  matching_sale_attributes: number
  quantity_outliers: number
  quantity_iqr_lower: number | null
  quantity_iqr_upper: number | null
  price_outliers: number
  price_iqr_lower: number | null
  price_iqr_upper: number | null
  daily_outliers: number
  daily_iqr_lower: number | null
  daily_iqr_upper: number | null
  quantity_summary: Record<string, number>
  price_summary: Record<string, number>
  daily_units_summary: Record<string, number>
  seasonality: { dimension: string; period: number; days: number; mean_units: number }[]
  zero_sales_days: number
  sales_start: string | null
  sales_end: string | null
}
export type Point = { date: string; units: number }
export type Scores = { mae: number; rmse: number; wape_pct: number | null; bias_pct: number | null }
export type ForecastReport = {
  categories: string[]
  days_since_history: number | null
  result: {
    history_end: string
    splits: Record<string, [string, string]>
    history: Point[]
    evaluation: { model: string; horizon: number; validation: Scores; test: Scores }[]
    forecasts: { model: string; horizon: number; total_units: number; points: Point[] }[]
  } | null
}
export type StockRow = Row & {
  sku: string
  name: string
  category: string
  abc: string
  xyz: string | null
  eligible: number
  lead_days: number
  inbound_units: number
  inventory_position: number
  near_expiry: number
  expired: number
  daily_units: number | null
  daily_stddev: number | null
  days_cover: number | null
  demand_cv: number | null
  reorder_point: number | null
  safety_stock: number | null
  order_target: number | null
  purchase_units: number | null
  turnover_90d: number | null
  average_physical_90d: number
  revenue_365d: string
  expired_replacement_value: string
  expired_disposed_units: number
  costed_disposed_units: number
  expired_disposal_cost: string | null
  shortage: boolean
  excess: boolean
  dead_stock: boolean
}
export type StockReport = Page<StockRow> & {
  as_of: string
  counts: Record<string, number>
  expired_replacement_value: string
  expired_disposal_cost: string | null
  expired_disposed_units: number
  costed_disposed_units: number
}
export type Insight = Row & {
  id: string
  sku: string | null
  name: string
  category: string
  kind: string
  priority: string
  reason: string
  calculation: string
  limitations: string
  purchase_units: number | null
}
export type InsightsReport = Page<Insight> & {
  as_of: string
  counts: Record<string, number>
  current_forecast: boolean
}
