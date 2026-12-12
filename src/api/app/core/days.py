"""Which calendar day a moment belongs to for the player (#131).

The database keeps every time in UTC; only the conversion to a day uses the player's time zone.
The streak, the reminder and the progress chart all go through local_day(), so they agree on
where one day ends and the next begins.
"""

from datetime import date, datetime, timezone, tzinfo
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

# The browser sends its IANA time zone name, e.g. Europe/Istanbul (js/api.js)
TIME_ZONE_HEADER = "X-Time-Zone"
UTC = timezone.utc


@lru_cache(maxsize=1)
def _known_time_zones() -> frozenset[str]:
    return frozenset(available_timezones())


def parse_time_zone(name: str | None) -> tzinfo:
    """The time zone of that name; UTC when it is missing or not a known IANA name."""
    # Only listed names reach ZoneInfo, which would otherwise read the value as a file path
    if name not in _known_time_zones():
        return UTC
    return ZoneInfo(name)


def local_day(moment: datetime, zone: tzinfo = UTC) -> date:
    """The calendar day of the moment in that zone. A time without a zone is UTC: SQLite returns
    the stored UTC times without one."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(zone).date()


def today_in(zone: tzinfo = UTC) -> date:
    return local_day(datetime.now(UTC), zone)
