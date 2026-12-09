"""Pass-through directions: "Drogheda towards Connolly" includes trains that call at Connolly."""
from datetime import datetime
from types import SimpleNamespace

import pytest

from src.common.gtfs_time import DUBLIN, parse_gtfs_time
from src.common.models import Departure, StopTimetable
from src.modes import passthrough
from src.modes.dart import service as dart_svc_mod
from src.modes.dart.service import DartService
from src.modes.dart.stations import build_station as dart_build, split_raw_platforms as dart_split
from src.modes.train import service as train_svc_mod
from src.modes.train.service import LocalTrainService
from src.modes.train.stations import build_station as train_build, split_raw_platforms as train_split

NOW = datetime(2026, 10, 6, 18, 0, tzinfo=DUBLIN)
DRO, CON, GCD = "8240IR0045", "8220IR0001", "8220IR0130"
SANDY, TARA, SUTTON = "8220IR0028", "8220IR0132", "8220IR0012"


def dep(trip, head, hhmm, seq=1):
    return Departure(trip, "rail", head, parse_gtfs_time(hhmm + ":00"), "S1", seq)


class FakeStore:
    def __init__(self, stations, stops):
        self.stations, self.stops = stations, stops
        self.favourites = {}

    def get_stations(self, mode):
        return self.stations[mode]

    def get_calendar(self):
        return {"20261005": {"S1"}, "20261006": {"S1"}}

    def get_stop(self, stop_id, mode=None):
        return self.stops.get((mode, stop_id))

    def get_favourite(self, uid, mode=None):
        return self.favourites.get((uid, mode))

    def set_favourite(self, uid, stop_id, code, name, mode=None, heads=None, label="", via=None, via_name=""):
        self.favourites[(uid, mode)] = {"stop_id": stop_id, "stop_code": code, "stop_name": name,
                                        "heads": heads or [], "label": label, "via": via or [],
                                        "via_name": via_name}


NO_REALTIME = SimpleNamespace(get=lambda now=None: SimpleNamespace(feed=None, status="none", age_seconds=0))


@pytest.fixture
def train(monkeypatch):
    monkeypatch.setattr(train_svc_mod, "now_dublin", lambda: NOW)
    stations = {"train": [
        train_build("Drogheda (MacBride)", train_split(
            DRO, "1", "Drogheda (MacBride)", ["Dublin Connolly", "Grand Canal Dock", "Dundalk (Clarke)"])).as_dict(),
        train_build("Connolly", train_split(
            CON, "2", "Connolly", ["Drogheda (MacBride)", "Dundalk (Clarke)", "Grand Canal Dock"])).as_dict(),
    ]}
    stops = {
        ("train", DRO): StopTimetable(DRO, "1", "Drogheda (MacBride)", [
            dep("g1", "Grand Canal Dock", "18:10"),    # calls at Connolly 18:55
            dep("n1", "Dundalk (Clarke)", "18:15"),    # northbound; was at Connolly earlier
            dep("c1", "Dublin Connolly", "18:20"),     # ends at Connolly (not in its pickup list)
        ]),
        ("train", CON): StopTimetable(CON, "2", "Connolly", [
            dep("n1", "Dundalk (Clarke)", "17:30"),
            dep("g1", "Grand Canal Dock", "18:55"),
        ]),
    }
    return LocalTrainService(FakeStore(stations, stops), NO_REALTIME)


@pytest.fixture
def dart(monkeypatch):
    monkeypatch.setattr(dart_svc_mod, "now_dublin", lambda: NOW)
    heads = ["Howth", "Malahide", "Bray (Daly)"]
    stations = {"dart": [
        dart_build("Sandymount", dart_split(SANDY, "1", "Sandymount", heads)).as_dict(),
        dart_build("Tara Street", dart_split(TARA, "2", "Tara Street", heads)).as_dict(),
        dart_build("Sutton", dart_split(SUTTON, "3", "Sutton", ["Howth", "Bray (Daly)"])).as_dict(),
    ]}
    stops = {
        ("dart", SANDY): StopTimetable(SANDY, "1", "Sandymount", [
            dep("m1", "Malahide", "18:05"), dep("b1", "Bray (Daly)", "18:07"), dep("h1", "Howth", "18:09"),
        ]),
        ("dart", TARA): StopTimetable(TARA, "2", "Tara Street", [
            dep("b1", "Bray (Daly)", "17:55"), dep("m1", "Malahide", "18:15"), dep("h1", "Howth", "18:19"),
        ]),
        ("dart", SUTTON): StopTimetable(SUTTON, "3", "Sutton", [dep("h1", "Howth", "18:40")]),
    }
    return DartService(FakeStore(stations, stops), NO_REALTIME)


def trips(service, station, direction):
    res = service.resolve(station, direction)
    assert res.status == "ok", res.prompt
    return {p.trip_id for p in service.next_departures(res.ref).predictions}


def test_trips_calling_after_needs_a_later_call():
    origin = StopTimetable("A", "", "", [dep("x", "", "10:00"), dep("y", "", "10:05")])
    dest = StopTimetable("B", "", "", [dep("x", "", "10:30"), dep("y", "", "09:50")])
    assert passthrough.trips_calling_after(origin, [dest]) == {"x"}


@pytest.mark.parametrize("said", ["Connolly", "Dublin Connolly", "towards Connolly"])
def test_train_towards_connolly_includes_trains_passing_through(train, said):
    assert trips(train, "Drogheda", said) == {"g1", "c1"}


def test_train_cardinal_directions_unchanged(train):
    assert trips(train, "Drogheda", "northbound") == {"n1"}


def test_dart_towards_tara_street_keeps_only_northbound_trains(dart):
    assert trips(dart, "Sandymount", "Tara Street") == {"m1", "h1"}


def test_dart_branch_station_excludes_the_other_branch(dart):
    assert trips(dart, "Sandymount", "Sutton") == {"h1"}


def test_pass_through_favourite_round_trips(train):
    ref = train.resolve("Drogheda", "Connolly").ref
    train.set_favourite("u", ref)
    again = train.get_favourite("u")
    assert again.via == ref.via and again.via_name == "Connolly"
    assert {p.trip_id for p in train.next_departures(again).predictions} == {"g1", "c1"}


def test_no_trains_towards_named_station_says_where(train):
    ref = train.resolve("Connolly", "Drogheda").ref     # only n1 calls at Drogheda, and it already left
    speech = train.next_departures(ref).speech
    assert speech == "I can't find any commuter trains towards Drogheda due at Connolly in the next two hours."
