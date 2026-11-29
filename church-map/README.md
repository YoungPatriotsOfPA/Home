# Pennsylvania church directory

`church-map.html` is a statewide locator that lets a reader choose a county on
the Pennsylvania map, narrow to a township, borough or city, and open a
congregation's own website in a new tab.

## Data

- `data/index.json` lists all 67 counties, their municipalities, record counts,
  the compile date and the map projection coefficients.
- `data/<county-slug>.json` holds the congregations for one county. Each record
  has a name, municipality, county, religion and denomination when tagged,
  street address, phone, website, service times, coordinates, a position on the
  state map and an OpenStreetMap link.
- `data/verified-details.json` contains hand-checked additions keyed by OSM ID.
  Founding years require a congregation source URL and checked date. The page
  shows missing years as unverified. Congregation photo galleries are linked
  when verified; other cards offer an explicitly labeled Wikimedia Commons
  photo search, whose results may be unrelated.

The records are derived from an [OpenStreetMap](https://www.openstreetmap.org/copyright)
extract and are made available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
OpenStreetMap is a volunteer map, not a church register: coverage is uneven and
fields such as service times can be out of date. The page says so next to the
directory.
The builder includes records tagged `religion=christian`, plus untagged records
whose name or denomination clearly identifies a church. It excludes other and
ambiguous places of worship.

County outlines in `county-map.svg` come from the PA DCNR county GIS layer.
Township outlines are fetched from the PennDOT municipal boundary layer already
stored in `war_map/municipalities/` and are used for navigation only.

## Rebuilding

```sh
# Either query Overpass one county at a time:
python3 church-map/tools/build-churches.py

# or read a Geofabrik Pennsylvania extract (requires pyosmium):
python3 church-map/tools/build-churches.py --pbf /path/to/pennsylvania-latest.osm.pbf
```

The script caches each county's Overpass response in
`church-map/tools/.cache/` (git-ignored), assigns every place of worship to a
county and municipality by point-in-polygon, removes duplicates, fits a
longitude/latitude to `county-map.svg` affine transform, and rewrites
`church-map/data/`. Delete the cache to refetch from OpenStreetMap.

Overpass is a shared volunteer service. Keep requests modest and honor its
usage policy when rebuilding.
