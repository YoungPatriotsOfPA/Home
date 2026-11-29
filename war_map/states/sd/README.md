# South Dakota 2024 map evidence

Checked November 28, 2026. The [South Dakota Board of Canvassers' certified
2024 general election returns](https://sdsos.gov/elections-voting/assets/Archive/2024%20Assets/Recount-Canvass-and-Canvass-Docs-General/2024GeneralElectionCanvassWithCert.pdf)
provide presidential totals for all 66 counties. The original [New York Times
precinct map](https://int.nyt.com/newsgraphics/elections/map-data/2024/national/SD-precincts-with-results.geojson.gz)
contained matched results in 56 counties; its county totals agree with the
certified canvass, but it omitted ten county areas. Those ten now appear as
**one countywide result each**, using the [Census Bureau's 2024 county
boundaries](https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip).
They are labeled county results in the data and must not be presented as
precinct results. The map is therefore geographically complete at county
level, with 56 counties retaining finer mapped units.

This choice matters in Brookings, Brown, Haakon, Hughes, Hyde, Potter, Sully,
and Yankton: [Redistricting Data Hub's 2024 metadata](https://redistrictingdatahub.org/wp-content/uploads/2026/08/readme_sd_2024_gen_prec.txt)
says their result rows are countywide vote-center reports, where voters could
cast ballots at a location outside their home precinct. It likewise records
allocated absentee votes in Douglas and Lawrence. A precinct choropleth for
these ten would require justified geographic allocation; this map does not
make one.

Rebuild or verify the overlay with the exact source editions listed above:

```bash
python3 -I war_map/tools/add-south-dakota-county-results.py /path/to/2024GeneralElectionCanvassWithCert.pdf /path/to/cb_2024_us_county_500k.zip
python3 -I war_map/tools/add-south-dakota-county-results.py /path/to/2024GeneralElectionCanvassWithCert.pdf /path/to/cb_2024_us_county_500k.zip --check
```

The script pins both source hashes, checks all 66 county vote totals against
the certified canvass, and checks the statewide sums. Recheck new source
editions before changing a pin. Run it after rebuilding the NYT base state,
which overwrites the added county files and index entries.
