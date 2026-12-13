"""Dashboard date ranges (DASH-02, FRD D1; LLD 3.8.13, D3-25), in the user's time zone."""

from datetime import date, datetime, timedelta
from typing import Final

from g1crm.modules.reporting.service.dtos import RangeName
from g1crm.shared.context import RequestContext
from g1crm.shared.errors import ErrorDetail, ValidationFailed
from g1crm.shared.records import DateRange, local_date

MAX_CUSTOM_DAYS: Final = 366


def _invalid(field: str, message: str) -> ValidationFailed:
    return ValidationFailed(message, details=[ErrorDetail(field, "invalid_range", message)])


def _month_start(day: date) -> date:
    return day.replace(day=1)


def _month_end(day: date) -> date:
    next_month = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    return next_month - timedelta(days=1)


def resolve_range(
    ctx: RequestContext,
    name: RangeName,
    start: date | None,
    end: date | None,
    now: datetime,
) -> DateRange:
    today = local_date(now, ctx.timezone)
    match name:
        case RangeName.THIS_MONTH:
            first, last = _month_start(today), _month_end(today)
        case RangeName.LAST_MONTH:
            last = _month_start(today) - timedelta(days=1)
            first = _month_start(last)
        case RangeName.THIS_QUARTER:
            first = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
            last = _month_end(date(first.year, first.month + 2, 1))
        case RangeName.THIS_YEAR:
            first, last = date(today.year, 1, 1), date(today.year, 12, 31)
        case RangeName.CUSTOM:
            if start is None or end is None:
                raise _invalid("query.from", "A custom range needs both dates.")
            if end < start:
                raise _invalid("query.to", "The end date is before the start date.")
            if (end - start).days + 1 > MAX_CUSTOM_DAYS:
                raise _invalid("query.to", "A custom range is at most 366 days.")
            first, last = start, end
    return DateRange(first, last, ctx.timezone)
