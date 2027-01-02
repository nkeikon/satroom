# satroom

[![PyPI version](https://img.shields.io/pypi/v/satroom)](https://pypi.org/project/satroom/)
[![Python versions](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fnkeikon%2Fsatroom%2Fmain%2Fpyproject.toml)](https://pypi.org/project/satroom/)
[![Downloads](https://static.pepy.tech/badge/satroom)](https://pepy.tech/project/satroom)
[![License](https://img.shields.io/pypi/l/satroom)](https://github.com/nkeikon/satroom/blob/main/LICENSE)

**Where are the satellites right now, and when do they capture your place?**
A small satellite control room in the terminal, with a nod to The Matrix. Watch nine Earth-observing satellites and the
ISS on a map, or type a place name to see its last and next capture.

A hobby project, made for fun.

<p align="center">
  <img src="https://raw.githubusercontent.com/nkeikon/satroom/main/satroom_all.gif" width="98%">
</p>

Landsat 8/9, Sentinel-1, Sentinel-2, NISAR, SWOT, ECOSTRESS, EMIT and GEDI. No account or API key needed.

## Installation
Requires Python 3.9 or later.

```bash
pip install satroom
```

Or try it without installing, if you have [uv](https://docs.astral.sh/uv/):

```bash
uvx satroom Tokyo
```

## Usage

```bash
satroom                        # all satellites on the map; choose one with the arrow keys, q to leave
satroom Tokyo                  # last and next capture
satroom Portland, Maine        # add a state or country when several places share a name
satroom 京都                   # local names work too, such as Wien or Москва
satroom 37.8 -122.27           # latitude and longitude, also 37.8N 122.27W
satroom Tokyo --details        # sensors, resolution, cloud cover and exact satellites, as text

satroom --sat Landsat          # where the satellites are now, up close
satroom --sat "Landsat 9"      # only one
satroom --sat ECOSTRESS        # instruments on the International Space Station work too

satroom Tokyo --still          # no animation
```

<p align="center">
  <img src="https://raw.githubusercontent.com/nkeikon/satroom/main/satroom_place.gif" width="98%">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/nkeikon/satroom/main/satroom_sat.gif" width="98%">
</p>

**On the map,** ◆ is where a satellite is now, and the arrow shows where it's heading. The map opens with the last 10
minutes, replayed in 3 seconds, with fading dust behind each satellite.

S1C and S1D are Sentinel-1, S2A to S2C are Sentinel-2, and L8 and L9 are Landsat 8 and 9. The ISS carries ECOSTRESS,
EMIT and GEDI.

The place search knows cities, towns and villages. For mountains, parks or lakes, use coordinates.

Each place is checked as a single point, not as a whole area. For a name, that is the point
[Open-Meteo](https://open-meteo.com) gives, from [GeoNames](https://www.geonames.org) data, usually somewhere central.
A capture that covers only another part of a large city may not be counted. To check a specific spot, use its
coordinates.

The Earth needs a window of at least 80 x 24 characters, and is larger from 100 columns. In smaller windows, when the
output goes to a file or another program, or with `NO_COLOR` set, you get plain text. It works over SSH.

It works on macOS and Linux. On Windows it is tested automatically, but not yet by a person.

Dates are in the local time of the place when you type a name, and in your own time zone when you type coordinates. The
time zone is always shown.

## Where the dates come from

**Last** is the newest capture in the public catalogs. New data takes time to appear there: usually hours to days, up
to 2 weeks for some Landsat scenes and EMIT, and months for GEDI.

**Next** depends on the mission:

| Mission | Next date |
|---|---|
| Sentinel-1, Sentinel-2, Landsat 8/9, NISAR, SWOT | The same satellite's past capture plus its repeat cycle (12, 10, 16, 12 and 20.9 days) |
| ECOSTRESS, EMIT | The mission's own published schedule or forecast, about 2 weeks ahead. Otherwise "No official date" |
| GEDI | Not available |

Next dates are estimates, not promises: satellites skip captures for maintenance, calibration or changed plans. When
tested on past data at five places in December 2026, these predicted visits really happened: Sentinel-1 42 of 42,
Sentinel-2 26 of 28, Landsat 16 of 16, NISAR 26 of 26, SWOT 22 of 24.

**`--sat`** works out the position from the satellite's published orbit. It shows where the satellite is, not whether it
is recording.

Found a problem or have an idea? [Open an issue](https://github.com/nkeikon/satroom/issues).

## How it works

<p align="center">
  <img src="https://raw.githubusercontent.com/nkeikon/satroom/main/docs/overview.png" width="98%" alt="A place name goes to Open-Meteo, then to the public catalogs and recording plans, and becomes the last and next capture. For satellites, orbits from CelesTrak give their positions, shown on a globe or a world map.">
</p>

Green boxes are online services. The [detailed diagrams](https://github.com/nkeikon/satroom/blob/main/docs/how-it-works.md)
show every step, how the next dates are worked out, and what happens when a service doesn't answer.

## Similar tools

To plan captures of an area:

- [SwathCast](https://egagli.github.io/maps/swathcast.html): web map of the agencies' own acquisition plans
- [next-pass](https://github.com/OPERA-Cal-Val/next_pass): command line and web map, for points and areas
- [Overpass](https://overpass.hyperalislabs.com): web planner, command line and Python
- [orbitui](https://github.com/sacridini/orbitui): terminal planner with a live globe and swaths

To follow any satellite in the terminal:

- [TermTrack](https://github.com/trehn/termtrack)
- [tracker](https://github.com/ShenMian/tracker)

## What is sent where

Place names go to Open-Meteo to find their coordinates. Coordinates go to the catalogs below to search for captures.
Nothing else is sent. To avoid asking these free services for the same thing on every run, satroom saves two downloads
on your computer and reuses them: the ECOSTRESS and EMIT schedules for 24 hours, and the satellites' orbits for 6 hours.

## Credits

satroom only puts together what others make and share for free. Thank you to:

**Captures**
- The missions and the agencies behind them: Sentinel (European Union, ESA), Landsat (NASA, USGS), NISAR (NASA, ISRO),
  SWOT (NASA, CNES), ECOSTRESS and EMIT (NASA/JPL), GEDI (NASA, University of Maryland)
- [Earth Search](https://earth-search.aws.element84.com/v1) by [Element 84](https://element84.com): the catalog for
  Sentinel-1, Sentinel-2 and Landsat
- [NASA CMR](https://cmr.earthdata.nasa.gov/search/): the catalog for NISAR, SWOT, ECOSTRESS, EMIT and GEDI, whose data
  are kept by ASF DAAC, PO.DAAC and LP DAAC
- NASA/JPL's published plans for [ECOSTRESS](https://ecostress.jpl.nasa.gov/schacquis) and
  [EMIT](https://earth.jpl.nasa.gov/emit/data/data-portal/coverage-and-forecasts/)

Contains modified Copernicus Sentinel data 2026. Landsat data courtesy of the U.S. Geological Survey.

**Positions**
- [CelesTrak](https://celestrak.org): the orbits. When it doesn't answer, [TLE API](https://tle.ivanstanojevic.me) and
  [Where the ISS at?](https://wheretheiss.at)
- [sgp4](https://pypi.org/project/sgp4/) by Brandon Rhodes: works out positions from them

**Places and map**
- [Open-Meteo](https://open-meteo.com): place search, with data from [GeoNames](https://www.geonames.org), both
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- [Natural Earth](https://www.naturalearthdata.com): land, countries, seas and cities, simplified for this tool

**Look**
- [cosmo-tui](https://github.com/irahulstomar/cosmo-tui) inspired the dotted map

Designed by Keiko Nomura, who chose the missions (9 satellites and 3 sensors on the ISS) and what the tool does, and
coded by [Claude Code](https://claude.com/claude-code).

This is a personal project, not an official product of any space agency or other organization.

## License

Apache-2.0
