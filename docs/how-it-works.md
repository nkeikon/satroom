# How satroom works

One command, three routes, each ending in a picture or plain text in the terminal. Green boxes are online services,
yellow cylinders are files saved on your computer, and light boxes are results. For the short version, see the
[README](../README.md#how-it-works).

## From command to picture

![A place goes through place search, the catalogs and the recording plans. Satellites go through saved or downloaded orbits. Each route ends in its own picture.](workflow.png)

- The routes share one orbit loader, `get_orbit()`.
- Coordinates skip the online place search.
- A mission whose catalog fails shows an error in its own row, and the others still appear.
- `--details` follows the place route and prints text.

## Where a next date comes from

![Satellites with a repeat cycle add whole cycles to past passes. Instruments on the ISS use their published plans.](next-date.png)

Dashed arrows lead to what you see when there is no date. Two rules are not in the picture:

- If a place has no recent captures, satroom looks further back in the catalog.
- A track that missed visits only because the winter sun was low is kept. Its next date is the first visit with enough
  sun.

## Where an orbit comes from

![Saved copy, CelesTrak, backup service, old saved copy: the first usable orbit wins.](orbit.png)

Sources are tried from left to right until one is usable. If CelesTrak fails, satroom skips it for 6 hours. A download
is saved for next time.
