"""Blank trip_headsign fallback in the GTFS loader (TFI Irish Rail feed, Dec 2026)."""
from pathlib import Path

from ingest.gtfs_static import GtfsStatic

FILES = {
    "agency.txt": "agency_id,agency_name\nIR,Irish Rail\n",
    "routes.txt": "route_id,agency_id,route_short_name,route_long_name,route_type\nD,IR,DART,,2\n",
    "stops.txt": (
        "stop_id,stop_code,stop_name\n"
        "S1,1,Sandymount\nC,2,Connolly\nM,3,Malahide\nB,4,Bray (Daly)\n"
    ),
    "trips.txt": (
        "route_id,service_id,trip_id,trip_headsign\n"
        "D,WK,T1,Dublin Connolly\n"   # labelled trip ending at Connolly
        "D,WK,T2,\n"                  # blank, ends at Connolly -> borrow "Dublin Connolly"
        "D,WK,T3,\n"                  # blank, ends at Malahide (no labelled trip) -> stop name
        "D,WK,T4,Bray (Daly)\n"       # labelled trip keeps its own headsign
    ),
    "calendar.txt": (
        "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
        "WK,1,1,1,1,1,0,0,20260101,20271231\n"
    ),
    "calendar_dates.txt": "service_id,date,exception_type\n",
    "stop_times.txt": (
        "trip_id,arrival_time,departure_time,stop_id,stop_sequence,stop_headsign,pickup_type\n"
        "T1,10:00:00,10:00:00,S1,1,,0\nT1,10:10:00,10:10:00,C,2,,0\n"
        "T2,10:05:00,10:05:00,S1,1,,0\nT2,10:15:00,10:15:00,C,2,,0\n"
        "T3,10:07:00,10:07:00,S1,1,,0\nT3,10:20:00,10:20:00,C,2,,0\nT3,10:40:00,10:40:00,M,3,,0\n"
        "T4,10:09:00,10:09:00,S1,1,,0\nT4,10:30:00,10:30:00,B,2,,0\n"
    ),
}


def _feed(tmp_path: Path) -> GtfsStatic:
    for name, text in FILES.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return GtfsStatic(tmp_path)


def test_blank_headsigns_fall_back_to_final_stop(tmp_path):
    gtfs = _feed(tmp_path)
    stops = {s.stop_id: s for s in gtfs.all_dart_stop_timetables()}
    heads = {d.trip_id: d.headsign for d in stops["S1"].departures}
    assert heads == {
        "T1": "Dublin Connolly",
        "T2": "Dublin Connolly",
        "T3": "Malahide",
        "T4": "Bray (Daly)",
    }


def test_single_stop_lookup_uses_same_fallback(tmp_path):
    gtfs = _feed(tmp_path)
    heads = {d.trip_id: d.headsign for d in gtfs.stop_timetable("S1").departures}
    assert heads["T2"] == "Dublin Connolly" and heads["T3"] == "Malahide"
