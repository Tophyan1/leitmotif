"""The chosen period, as every page receives it."""

from leitmotif.periods import DAY, Calendar, Period
from leitmotif.web.models import PeriodInfo


def period_info(calendar: Calendar, period: Period) -> PeriodInfo:
    before, after = calendar.neighbours(period)
    return PeriodInfo(
        id=period.id,
        label=period.label,
        kind=period.kind,
        first=period.start.isoformat(),
        last=(period.end - DAY).isoformat(),
        description=period.description,
        previous=before.id if before else None,
        next=after.id if after else None,
    )
