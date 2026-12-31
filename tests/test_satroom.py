"""Runs without the internet: python -m pytest, or python tests/test_satroom.py"""
import gzip
import io
import re
import tempfile
from pathlib import Path

import satroom.places as places
from satroom.catalog import Pass, _gather, predict, sun_height
from satroom.cli import entry
from satroom.catalog import Row
from satroom.common import DAY, HOUR, Problem, parse_time
from satroom.earth import Globe, is_land, plain, title
from satroom.missions import MISSIONS
from satroom.cli import Everything, layout
from satroom import common, earth
from satroom.keys import is_light, parse
from satroom.oval import ARROWS, FADE, Oval, _back, _forward
from satroom.orbits import CARRIES, Orbit, everything, find
from satroom.station import covers
from satroom.times import Clock

# Landsat 8, and where satellite.js puts it: time, lat, lng, km
REFERENCE = {"lines":["1 39084U 13008A   26364.14556140  .00000172  00000+0  48293-4 0  9992","2 39084  98.2093  71.7153 0001184  96.4069 263.7264 14.57115692726432"],"points":[[1798650000,68.9557,56.2231,713.65],[1798650600,71.3547,-79.2115,713.98],[1798651500,18.2963,-105.4097,704.61],[1798652400,-35.9476,-117.8518,716.57],[1798653300,-81.804,149.433,731.63],[1798563600,-47.5781,-110.9133,721.46],[1798850000,-33.9508,-29.6691,715.75]]}
BY_ID = {m.id: m for m in MISSIONS}


def test_positions_match_another_library():
    orbit = Orbit("\n".join(REFERENCE["lines"]), 39084)
    for t, lat, lng, km in REFERENCE["points"]:
        a, b, c = orbit.position(t)
        assert abs(a - lat) < 0.01 and abs((b - lng + 180) % 360 - 180) < 0.03 and abs(c - km) < 0.5, (t, a, b, c)


def test_next_is_one_cycle_after_the_last_visit():
    now = parse_time("2026-12-30T12:00:00Z")
    passes = [Pass("Sentinel-1C", now - 3 * DAY), Pass("Sentinel-1D", now - 10 * DAY)]
    soonest, pending = predict(passes, BY_ID["s1"], now, 0, 0)
    assert (soonest.sat, soonest.time, pending) == ("Sentinel-1D", now + 2 * DAY, None)


def test_a_visit_missing_from_the_catalog_is_pending():
    now = parse_time("2026-06-30T12:00:00Z")
    soonest, pending = predict([Pass("Landsat 8", now - 18 * DAY)], BY_ID["ls"], now, 10, 0)
    assert pending.time == now - 2 * DAY and soonest.time == now + 14 * DAY


def test_polar_winter_waits_for_the_sun():
    now = parse_time("2026-12-30T11:00:00Z")
    soonest, _ = predict([Pass("Sentinel-2A", parse_time("2026-10-31T11:00:00Z"))], BY_ID["s2"], now, 69.65, 18.95)
    assert soonest.dark and parse_time("2027-01-20T00:00:00Z") < soonest.time < parse_time("2027-03-01T00:00:00Z")


def test_sun_height():
    assert abs(sun_height(parse_time("2026-03-20T12:07:00Z"), 0, 0) - 90) < 1
    assert sun_height(parse_time("2026-12-21T12:00:00Z"), 80, 0) < 0


def test_neighboring_scenes_are_one_pass():
    passes = _gather([("A", 0, 10), ("A", 60, 30), ("B", 60, None), ("A", 5 * HOUR, 0)])
    assert [(p.sat, len(p.clouds)) for p in passes] == [("A", 1), ("A", 2), ("B", 0)]


def test_planned_scene_across_the_date_line():
    ring = [179, -1, -179, -1, -179, 1, 179, 1]
    assert covers(ring, 0, 179.9) and covers(ring, 0, -179.9) and not covers(ring, 0, 0)


def test_satellite_names():
    assert [n for n, _, _ in find("landsat")] == ["Landsat 8", "Landsat 9"] == [n for n, _, _ in find("Landsat 8/9")]
    assert [n for n, _, _ in find("S2")] == ["Sentinel-2A", "Sentinel-2B", "Sentinel-2C"]
    assert find("sentinel-1c")[0][1] == 62261 and find("emit")[0][2] == "EMIT"
    assert not find("Hubble") and not find("Sentinel")


def test_land_and_regions():
    assert is_land(40, -100) and is_land(-85, 0) and not is_land(0, -150)
    assert places.region(-3.1, -60) == "Brazil" and places.region(0, -150) == "South Pacific Ocean"
    assert places.region(-73.6, -131) == "Southern Ocean" and places.region(-90, 180) == "Antarctica"


def test_coordinates_get_a_name():
    assert places.find_place("37.8 -122.27").short == "Oakland"
    assert places.find_place("-33.87, 151.2").short == "Sydney"
    assert places.coordinates("37.8N 122.27W") == places.coordinates("37.8° N, 122.27° W") == (37.8, -122.27)
    assert places.coordinates("33.87s 151.2e") == (-33.87, 151.2) and places.coordinates("37.8N 122.27") is None
    assert places.find_place("0 -150").line(52) == "South Pacific Ocean  0.000, -150.000"
    try:
        places.find_place("95 10")
    except Problem:
        return
    raise AssertionError("95 north was accepted")


def test_country_names_agree():
    """"Over Russia, 34 km from Kirs", not "Over Russian Federation, 34 km from Kirs, Russia\""""
    for spot in ((59.6, 52.3), (38, -98), (37, 127.5), (-3, 23), (50, 15), (18, 103)):
        assert places.region(*spot) == places.nearest(*spot).country


def test_strange_answers_cost_one_row():
    import satroom.common as common
    from satroom.catalog import check
    real = common.fetch
    try:
        for answer in ("", "null", "[]", "{}", "<html>", '{"features": [{}], "feed": {"entry": [{}]}}', '{"features": 5, "feed": null}'):
            common.fetch = lambda *a, **k: answer
            for m in MISSIONS[:5]:
                error = check(m, 10, 10, 1.8e9).error
                assert error == "Catalog unreadable" or (answer.startswith('{"features": [') and not error), (answer, m.id, error)
                assert len(f"Couldn't check ({error})") <= 40
    finally:
        common.fetch = real


def test_places_with_the_same_name(monkeypatch=None):
    def town(state, people, code="US", country="United States"):
        return dict(name="Springfield", admin1=state, country=country, country_code=code, population=people,
                    latitude=1, longitude=2, timezone="America/Chicago")
    real = places.fetch_json
    places.fetch_json = lambda *a, **k: {"results": [town("Missouri", 170000), town("Ohio", 59000), town("Illinois", 114000),
                                                     town("Kentucky", 3000), town("Otago", 20000, "NZ", "New Zealand")]}
    try:
        spot = places.find_place("Springfield")
    finally:
        places.fetch_json = real
    assert spot.line(45) == "Springfield, Missouri  1.000, 2.000"
    assert spot.also(80) == "Also: Springfield, Illinois / Ohio / New Zealand"


def test_local_names():
    """Wien is Vienna, not the hamlet in Missouri. The search only knows that when asked in German."""
    def town(name, people, state, country, number):
        return dict(id=number, name=name, population=people, admin1=state, country=country, latitude=1, longitude=2)
    missouri, vienna = town("Wien", 0, "Missouri", "United States", 1), town("Vienna", 1700000, "Vienna", "Austria", 2)

    def answer(url, **_):
        if "get?id=2" in url:
            return vienna
        if "language=de" in url:
            return {"results": [{**vienna, "name": "Wien"}]}
        return {"results": [missouri]}
    real = places.fetch_json
    places.fetch_json = answer
    try:
        assert places.find_place("Wien").names[0] == "Vienna, Austria"
        assert places.find_place("Wien, Austria").short == "Vienna"
        assert places.find_place("Wien, Missouri").names[0] == "Wien, Missouri, United States"
    finally:
        places.fetch_json = real


def test_time_zone_is_always_named():
    assert Clock("Asia/Tokyo").note(52) == "Dates in local time (Asia/Tokyo, UTC+9)"
    assert re.fullmatch(r"Dates in local time \(Europe/London, now UTC\+[01]\)", Clock("Europe/London").note(52))
    assert Clock("America/Argentina/Buenos_Aires").note(52) == "Dates in local time (Buenos Aires, UTC-3)"
    assert Clock().note(90).startswith("Dates in your time (")


def test_every_line_fits():
    clock = Clock("Asia/Tokyo")
    for m in MISSIONS:
        for row in (Row(m), Row(m, error="Catalog could not be reached for a very long reason indeed"),
                    Row(m, last=Pass("x", 1e9), none="Forecast unavailable")):
            lines = entry(row, clock)
            assert len(lines) == 2 and max(map(len, lines)) <= 52, plain(lines)


def test_drawing():
    for width in (24, 26, 46):
        globe = Globe(width)
        globe.face(35.69, 139.69)
        picture = globe.draw(at=(35.69, 139.69), label="Tokyo")
        assert len(picture) == width // 2 and {len(line) for line in picture} == {width}
        assert "Tokyo" in plain(picture) and "◆" in plain(picture) and "⣿" in plain(picture)
        assert not set(globe.rim) & globe.disc and all(0 <= c < width and 0 <= r < width // 2 for c, r in globe.rim)
    assert "".join(c for c, _ in title("São Paulo", 52)[0]).startswith("█▀")
    assert plain(title("東京", 52)).strip() == "東京"


def test_layout_fits_every_window():
    names = [n for n, _ in everything()]
    assert len(names) == 10 and names[-1] == "ISS" and all(CARRIES[n] and len(CARRIES[n]) <= 19 for n in names)
    assert layout(77, 50) is None and layout(100, 22) is None
    assert layout(80, 24)[1] == "short" and layout(101, 40)[1] == "one" and layout(141, 46)[1] == "two"
    for cols in range(78, 260, 7):
        for rows in range(24, 90, 5):
            width, kind = layout(cols, rows)
            assert width < cols and width % 4 == 0 and width // 4 + 3 + (10 if kind == "one" else 5) <= rows - 1


def test_oval():
    for lat, lng in ((0, 11), (51.5, 0), (-33.9, 151.2), (81.8, -170), (-81.8, 100), (0, -168)):
        a, b = _back(*_forward(lat, lng))
        assert abs(a - lat) < 0.1 and abs((b - lng + 180) % 360 - 180) < 0.2, (lat, lng, a, b)
    world = Oval(100)
    assert ARROWS[world.heading((0, 0), (1, 0))] == "↑" and ARROWS[world.heading((0, 0), (0, 1))] == "→"
    assert ARROWS[world.heading((0, -169.5), (0, -168.5))] == "→"  # over the edge of the map
    here = [("NISAR", (80 + i / 5, 10 * i), i % 8) for i in range(10)]  # a crowd near the pole
    for tail in ((), [(80 - i / 5, 0) for i in range(60)]):
        picture = world.draw(here, "NISAR" if tail else None, [tail])
        assert len(picture) == 25 and {len(line) for line in picture} == {100}
    # Another satellite right behind the chosen one doesn't hide the tail
    both = [("SWOT", (10, -30), 0), ("L9", (10, -42), 0)]
    tail = [(10, -30 - i / 5) for i in range(200)]
    before, after = (sum(color in FADE for line in world.draw(s, "SWOT", [tail]) for _, color in line) for s in (both[:1], both))
    assert before >= 7 and after >= before - 1 and "◆→" in plain(world.draw(both, "SWOT", [tail]))


def test_dust_settles():
    world = Oval(100)
    two = [("SWOT", (10, -30), 0), ("L9", (-40, 90), 0)]
    tails = [[(lat, lng - i / 5) for i in range(200)] for _, (lat, lng), _ in two]
    dusty = [sum(color in FADE for line in world.draw(two, None, tails, n) for _, color in line) for n in (18, 9, 3, 0)]
    assert dusty == sorted(dusty, reverse=True) and dusty[0] >= 14 and dusty[-1] == 0


def test_list_starts_as_matrix_letters():
    view = Everything()
    view.jobs = []
    view.fit(101, 40)
    view.orbits = [Orbit("\n".join(REFERENCE["lines"]), 39084)] * 10
    first, middle, last = (plain(view.picture(1798650000, since=s)[view.map.h:]) for s in (0, 1.5, 3))
    assert "S1C" not in first and "NISAR" not in first
    assert "S1C   C-band SAR" in middle and "ISS   ECOSTRESS" not in middle
    assert last == plain(view.picture(1798650000)[view.map.h:]) and "ISS   ECOSTRESS EMIT GEDI" in last


def test_light_background():
    assert is_light(b"\x1b]11;rgb:ffff/ffff/ffff\x1b\\\x1b[?62;4c") is True
    assert is_light(b"\x1b]11;rgb:1e/1e/2e\x07") is False and is_light(b"\x1b[?1;2c") is None
    line = [("a", ""), ("b", earth.BOLD), ("c", earth.AMBER)]
    assert "48;" not in earth.paint(line)
    try:
        earth.use_panel(True)
        painted = earth.paint(line)
        assert painted.count(earth.BEHIND) == 4 and painted.count(earth.WHITE) == 2 and painted.endswith("\x1b[K\x1b[0m")
    finally:
        earth.use_panel(False)


def test_second_try():
    calls, real, pause = [], common.urllib.request.urlopen, common.time.sleep

    class Answer:
        headers = {}
        read = staticmethod(lambda size: b'{"fine": 1}')
        __enter__ = lambda self: self
        __exit__ = lambda *_: None

    def broken(times, error):
        def urlopen(request, **_):
            calls.append(request.data)
            if len(calls) <= times:
                raise error
            return Answer()
        calls.clear()
        common.urllib.request.urlopen = urlopen

    def message():
        try:
            common.fetch_json("https://example.com", body={"a": 1}, service="It")
        except common.Problem as e:
            return str(e)

    try:
        common.time.sleep = lambda _: None
        broken(1, OSError("no route"))
        assert common.fetch_json("https://example.com", body={"a": 1}) == {"fine": 1} and calls == [b'{"a": 1}'] * 2
        broken(9, OSError("no route"))
        assert message() == "It unreachable" and len(calls) == 2
        broken(9, TimeoutError("timed out"))
        assert message() == "It took too long" and len(calls) == 1
    finally:
        common.urllib.request.urlopen, common.time.sleep = real, pause


def test_answers_have_a_size_limit():
    real, pause, most = common.urllib.request.urlopen, common.time.sleep, common.BIGGEST

    def message(body, **headers):
        class Answer(io.BytesIO):
            pass
        Answer.headers = {k.replace("_", "-"): v for k, v in headers.items()}
        common.urllib.request.urlopen = lambda *a, **k: Answer(body)
        try:
            return common.fetch("https://example.com", service="It")
        except common.Problem as e:
            return str(e)

    try:
        common.time.sleep, common.BIGGEST = lambda _: None, 1000
        assert message(b"a" * 1000) == message(gzip.compress(b"a" * 1000), Content_Encoding="gzip") == "a" * 1000
        assert message(b"a" * 1001) == message(b"a" * 1001, Content_Length="5000") == "It sent too much"
        assert message(gzip.compress(b"a" * 100000), Content_Encoding="gzip") == "It sent too much"
        assert message(b"a" * 10, Content_Length="20") == "It unreachable"
    finally:
        common.urllib.request.urlopen, common.time.sleep, common.BIGGEST = real, pause, most


def test_place_names_cannot_command_the_terminal():
    bad = "\x1b]52;c;aGk=\x07\x9b2J"
    town = dict(name="Springfield" + bad, admin1="Ohio" + bad, country="United\u00a0States" + bad, country_code="US",
                population=90000, latitude=1, longitude=2, timezone="America/New_York" + bad)
    real = places.fetch_json
    places.fetch_json = lambda *a, **k: {"results": [town, {**town, "admin1": "Iowa" + bad}]}
    try:
        spot = places.find_place("Springfield" + bad)
    finally:
        places.fetch_json = real
    assert all(text.isprintable() for text in (*spot.names, spot.short, spot.also(200))) and "Iowa" in spot.also(200)
    assert common.printable("京都 São\u00a0Paulo") == "京都 São Paulo"


def test_strange_saved_files_are_ignored():
    real = common.cache_folder
    with tempfile.TemporaryDirectory() as folder:
        common.cache_folder = lambda: Path(folder)
        try:
            for text in ("[]", "null", "5", '"text"', "{", ""):
                (Path(folder) / "orbit-1.json").write_text(text, "utf-8")
                assert common.load("orbit-1.json") == {}, text
            common.save("orbit-1.json", {"got": 1})
            assert common.load("orbit-1.json") == {"got": 1}
        finally:
            common.cache_folder = real


def test_keys():
    assert parse(b"\x1b[B\x1b[A\x1bOC") == ["on", "back", "on"]
    assert parse(b"q") == parse(b"\r") == parse(b"\x1b") == ["quit"] and parse(b"xyz\x1b[5~") == []


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok ", name)
