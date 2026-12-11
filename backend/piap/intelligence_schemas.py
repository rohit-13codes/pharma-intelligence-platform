"""Public read contracts for Day 3 endpoints."""

from datetime import date

from pydantic import BaseModel


class SalesTotal(BaseModel):
    revenue: str
    units: int
    lines: int
    costed_lines: int
    costed_revenue: str
    known_gross_profit: str | None
    known_margin_pct: float | None


class SalesCategory(SalesTotal):
    category: str


class AnnualTrend(BaseModel):
    period: str
    revenue: str
    yoy_pct: float | None


class MonthlyTrend(AnnualTrend):
    units: int
    mom_pct: float | None


class RankedMedicine(BaseModel):
    sku: str
    name: str
    units: int
    revenue: str


class RetailReport(BaseModel):
    start: str
    end: str
    first_full_month: str | None
    totals: SalesTotal
    trend: list[MonthlyTrend]
    yearly: list[AnnualTrend]
    categories: list[SalesCategory]
    top: list[RankedMedicine]
    slow: list[RankedMedicine]


class SeasonalPattern(BaseModel):
    dimension: str
    period: int
    days: int
    mean_units: float


class DataQuality(BaseModel):
    lines: int
    missing: dict[str, int]
    duplicate_references: int
    matching_sale_attributes: int
    quantity_outliers: int
    quantity_iqr_lower: float | None
    quantity_iqr_upper: float | None
    price_outliers: int
    price_iqr_lower: float | None
    price_iqr_upper: float | None
    daily_outliers: int
    daily_iqr_lower: float | None
    daily_iqr_upper: float | None
    quantity_summary: dict[str, float]
    price_summary: dict[str, float]
    daily_units_summary: dict[str, float]
    seasonality: list[SeasonalPattern]
    zero_sales_days: int
    sales_start: date | None
    sales_end: date | None


class InventoryItem(BaseModel):
    sku: str
    name: str
    category: str
    abc: str
    xyz: str | None
    revenue_365d: str
    eligible: int
    lead_days: int
    inbound_units: int
    inventory_position: int
    expired: int
    near_expiry: int
    expired_replacement_value: str
    expired_disposed_units: int
    costed_disposed_units: int
    expired_disposal_cost: str | None
    turnover_90d: float | None
    average_physical_90d: float
    shortage: bool
    excess: bool
    dead_stock: bool
    daily_units: float | None
    daily_stddev: float | None
    demand_cv: float | None
    safety_stock: int | None
    reorder_point: int | None
    order_target: int | None
    purchase_units: int | None
    days_cover: float | None


class InventoryReport(BaseModel):
    as_of: date
    items: list[InventoryItem]
    total: int
    page: int
    size: int
    counts: dict[str, int]
    expired_replacement_value: str
    expired_disposal_cost: str | None
    expired_disposed_units: int
    costed_disposed_units: int


class Recommendation(BaseModel):
    id: str
    sku: str | None
    name: str
    category: str
    kind: str
    priority: str
    reason: str
    calculation: str
    limitations: str
    purchase_units: int | None


class InsightsReport(BaseModel):
    as_of: date
    items: list[Recommendation]
    total: int
    page: int
    size: int
    counts: dict[str, int]
    current_forecast: bool


class ForecastPoint(BaseModel):
    date: date
    units: float


class ForecastMetrics(BaseModel):
    mae: float
    rmse: float
    wape_pct: float | None
    bias_pct: float | None


class ModelEvaluation(BaseModel):
    model: str
    horizon: int
    validation: ForecastMetrics
    test: ForecastMetrics


class HorizonForecast(BaseModel):
    horizon: int
    model: str
    total_units: float
    points: list[ForecastPoint]


class ForecastResult(BaseModel):
    history_end: date
    splits: dict[str, tuple[date, date]]
    history: list[ForecastPoint]
    evaluation: list[ModelEvaluation]
    forecasts: list[HorizonForecast]


class ForecastReport(BaseModel):
    category: str | None
    categories: list[str]
    days_since_history: int | None
    result: ForecastResult | None
