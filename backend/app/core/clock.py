"""Times are stored in UTC. The company lives in San Diego, so days and hours are counted there."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("America/Los_Angeles")


def utc_now() -> datetime:
    return datetime.now(UTC)


def local(moment: datetime) -> datetime:
    return moment.astimezone(LOCAL)


def local_day(moment: datetime) -> date:
    return local(moment).date()


def seconds_to(day: date) -> int:
    """How far the clock has to move to show the time of now on another day. Between winter and summer that is an hour more or less."""
    now = utc_now().replace(microsecond=0)
    wall = datetime.combine(day, local(now).time()).replace(tzinfo=LOCAL)
    # Python compares two times of the same zone without the change of the clocks, so both have to be in UTC.
    return round((wall.astimezone(UTC) - now).total_seconds())


def at_local(day: date, minute: int) -> datetime:
    """The moment so many minutes after midnight on the wall clock. Correct on the two days when the clocks change too."""
    wall = datetime.combine(day, time(minute // 60 % 24, minute % 60)) + timedelta(days=minute // 1440)
    return wall.replace(tzinfo=LOCAL).astimezone(UTC)


def first_saturday(today: date) -> date:
    """The day that is already filled in on the first page: a Saturday about six months ahead."""
    later = today + timedelta(days=182)
    return later + timedelta(days=(5 - later.weekday()) % 7)


def clock_text(minute: int) -> str:
    """450 is "7:30 am"."""
    hour, rest = divmod(minute % 1440, 60)
    return f"{hour % 12 or 12}{f':{rest:02d}' if rest else ''} {'am' if hour < 12 else 'pm'}"


def moment_text(moment: datetime) -> str:
    """The time of the day in San Diego, for example "8 am"."""
    there = local(moment)
    return clock_text(there.hour * 60 + there.minute)


def day_text(day: date, year: bool = False) -> str:
    """Sat, June 12. The names never depend on the language of the server."""
    text = f"{DAYS[day.weekday()][:3]}, {MONTHS[day.month - 1]} {day.day}"
    return f"{text}, {day.year}" if year else text


DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
