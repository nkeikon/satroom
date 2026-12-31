"""One entry per mission. Add an entry to add a row.

cycle    days until the same satellite flies exactly the same path again
lag      days the catalog can take to list a capture
min_sun  lowest sun height, in degrees, that still gives a listed capture (measured over winter 2025-26)
product  name in NASA's catalog (CMR), for missions that are looked up there
confirm  a second product with exact outlines, for one that is listed by bounding box

Instruments on the International Space Station (ISS) have no repeat cycle, so they work differently (see station.py):
reach    how far to the side of the ISS track the instrument can record, in km
plan     what to call the team's own recording plan (see plans.py)
"""
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class Mission:
    id: str
    name: str
    sensor: str
    resolution: str
    collection: Optional[str] = None
    platforms: str = ""
    product: Optional[str] = None
    confirm: Optional[str] = None
    cycle: float = 0
    lag: float = 0
    min_sun: Optional[float] = None
    low_sun: str = ""
    optical: bool = False
    empty: str = "No acquisitions on record"
    station: bool = False
    reach: float = 0
    plan: Optional[str] = None
    plan_word: str = ""
    boxes: bool = False  # listed by bounding box, which is larger than the area really scanned
    quarters: bool = False  # listed by quarter orbit, so the time over a spot has to be worked out
    no_next: Optional[Tuple[str, str]] = None


MISSIONS = [
    Mission("s1", "Sentinel-1", "C-band Synthetic Aperture Radar (SAR)", "Pixel spacing 10 m (IW), 40 m (EW)",
            collection="sentinel-1-grd", platforms=r"sentinel-1[a-z]", cycle=12, lag=2),
    Mission("s2", "Sentinel-2", "Optical multispectral (VNIR, SWIR)", "10, 20, 60 m by band",
            collection="sentinel-2-c1-l2a", platforms=r"sentinel-2[a-z]", cycle=10, lag=2, min_sun=5.5,
            low_sun="Low sun elevation: no acquisitions until then", optical=True),
    # Landsat 8 has taken up to 13 days to appear. Dimmer scenes are taken but never reach this catalog.
    Mission("ls", "Landsat 8/9", "Optical (VNIR, SWIR) and thermal infrared", "Optical 30 m, pan 15 m, thermal 100 m",
            collection="landsat-c2-l2", platforms=r"landsat-[89]", cycle=16, lag=14, min_sun=14.5,
            low_sun="Low sun elevation: no Level-2 products until then", optical=True),
    Mission("nisar", "NISAR", "L-band Synthetic Aperture Radar (SAR)", "Range 3–48 m by mode, azimuth 7 m",
            product="NISAR_L2_GCOV_V1", cycle=12, lag=7),
    Mission("swot", "SWOT", "Ka-band radar interferometer (KaRIn)", "Water surface elevation, gridded 100, 250 m",
            product="SWOT_L2_HR_PIXC_D", confirm="SWOT_L2_HR_Raster_100m_D", cycle=20.86455, lag=7,
            empty="No high-rate (land and coast) data. Open-ocean passes are not listed by location."),
    Mission("eco", "ECOSTRESS", "Multispectral thermal infrared radiometer", "Gridded 70 m (native 38 × 69 m)",
            product="ECO_L1B_GEO", station=True, reach=200, plan="Schedule", plan_word="Scheduled", boxes=True),
    Mission("emit", "EMIT", "Imaging spectrometer (VSWIR, 381–2493 nm)", "60 m, 285 bands",
            product="EMITL2ARFL", station=True, reach=38, plan="Forecast", plan_word="In forecast", optical=True),
    # A sampling mission: it fills gaps between tracks instead of returning to the same place.
    # Funding: geog.umd.edu, checked December 2026.
    Mission("gedi", "GEDI", "Full-waveform lidar (1064 nm)", "25 m footprints, 60 m along track, 600 m across",
            product="GEDI02_A", station=True, quarters=True, no_next=("Sampling mission", "Funded until Oct 2029")),
]
