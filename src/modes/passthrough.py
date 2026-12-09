"""Pass-through directions: keep trains that call at a named station after this one.

"Drogheda towards Connolly" should include the Grand Canal Dock trains that stop at
Connolly on the way, not only trains that end there. Line order cannot tell this
reliably (DART's Howth and Malahide branches, Phoenix Park tunnel trains that skip
Heuston), so we check the trip itself: the same trip_id must appear in the named
station's timetable, later in the day than at the origin.
"""
from __future__ import annotations

from src.common.models import StopTimetable


def trips_calling_after(origin: StopTimetable, dests: list[StopTimetable]) -> set[str]:
    """trip_ids that leave `origin` and later call at any of `dests`."""
    at_origin: dict[str, int] = {}
    for d in origin.departures:
        at_origin.setdefault(d.trip_id, d.seconds)
    out: set[str] = set()
    for stop in dests:
        for d in stop.departures:
            s = at_origin.get(d.trip_id)
            if s is not None and d.seconds > s:
                out.add(d.trip_id)
    return out
