# How satroom works

One command, three routes, each ending in a picture or plain text in the terminal. Green boxes are online services,
yellow cylinders are files saved on your computer, and light boxes are results. For the short version, see the
[README](../README.md#how-it-works).

## From command to picture

![A place goes through place search, the catalogs and the recording plans. Satellites go through saved or downloaded orbits. Each route ends in its own picture.](workflow.png)

- The routes share one orbit loader, `get_orbit()`.
- Coordinates skip the online place search.
- For ECOSTRESS, the orbit is also used to check that the last capture really covered the place.
- A mission whose catalog fails shows an error in its own row, and the others still appear.
- `--details` follows the place route and prints text.

## Where a next date comes from

![Satellites with a repeat cycle: add the cycle to past captures. Instruments on the ISS: use their published plans.](next-date.png)

Each mission takes one of two routes. If the answer to a question is no, there is no next date.

The upper route is for satellites that fly exactly the same path again after a fixed number of days, their repeat cycle.
For Landsat 9 it is 16 days. A made-up example, if today is January 1:

| Step | Landsat 9 |
|---|---|
| Find past captures | Dec 3, Dec 10, Dec 19, Dec 26 |
| Group by path | Path A: Dec 3, Dec 19. Path B: Dec 10, Dec 26 |
| Add the repeat cycle | Path A: Jan 4. Path B: Jan 11 |
| Skip unused paths | Both are in use, so both stay |
| Earliest date | Jan 4 |

An unused path is one that the satellite still flies, but no longer records the place from. Each satellite is worked out
separately, and the earliest date of the mission is shown. Two rules are not in the picture:

- If a place has no recent captures, satroom looks further back in the catalog.
- A path that missed visits only because the winter sun was low is kept. Its next date is the first visit with enough
  sun.

## Where an orbit comes from

![Saved copy, CelesTrak, backup service, old saved copy: the first usable orbit wins.](orbit.png)

Sources are tried from left to right until one is usable. If CelesTrak fails, satroom skips it for 6 hours. A download
is saved for next time.
