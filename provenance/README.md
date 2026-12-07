# Source locators

The [source locator register](source-locators.csv) connects the archived study evidence to the manuscript's display items. A row is a recorded use of an item, so the same publication or web page may appear multiple times. Blank fields indicate that the archived register did not supply the information. Dates describe the recorded source use or publication, and source observation periods follow each provider.

- `record_id` is the stable study evidence-use identifier. `original_source_id` is the identifier in the contributing inventory, when available.
- `figure_or_section`, `evidence_role` and `geography` describe the analysis context. Some rows document rationale, context or the exclusion of a record.
- `url`, `doi` and `source_locator` give the provider address, publication identifier and page, table or row locator where supplied. Consult the relevant provider for access and reuse terms.

The register covers government documents, utility records, market reports and press sources. The research data contain the derived observations used in the study.

## Government portals and geospatial inputs

The Bintan and Karimun fiscal attachments are indexed by their government transparency portals. Availability of the individual documents follows those portals. [Bintan public information](https://ppid.bintankab.go.id/dokumen/informasi-publik) · [Karimun FY2022](https://ipkd.karimunkab.go.id/tahun-2022/) · [Karimun FY2023](https://ipkd.karimunkab.go.id/)

- The regional basemap includes Natural Earth public-domain vector data. [Natural Earth terms](https://www.naturalearthdata.com/about/terms-of-use/)
- The OSM-derived hydrography and administrative boundaries include data © OpenStreetMap contributors. The corresponding database extracts in the archived inputs are distributed under the Open Database License 1.0. The Japan and Thailand ADM1 layers came from the geoBoundaries gbOpen snapshot at commit `9469f09`, which credits OpenStreetMap and Wambacher. [OpenStreetMap licence](https://www.openstreetmap.org/copyright) · [Japan input](https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/JPN/ADM1/geoBoundaries-JPN-ADM1_simplified.geojson) · [Thailand input](https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/THA/ADM1/geoBoundaries-THA-ADM1_simplified.geojson)
- The derived land-cover tables use the Esri, Impact Observatory and Microsoft annual land-cover classifications. [Provider data and attribution](https://livingatlas.arcgis.com/landcover/)
- Singapore coastal outlines use the Singapore Land Authority's National Map Polygon, with June 2025 coverage under the Singapore Open Data Licence. The 2020 Malaysia ADM2 layer is credited to geoBoundaries and City Population. It was obtained from the same gbOpen snapshot under CC BY 3.0. [Singapore Land Authority dataset](https://data.gov.sg/datasets/d_29f066d67df3eae91df8a42f443863c8/view) · [Malaysia input](https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/MYS/ADM2/geoBoundaries-MYS-ADM2_simplified.geojson) · [City Population](https://www.citypopulation.de/en/malaysia/admin/) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)
