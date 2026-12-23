# Data sources and licences

Everything this study uses, where it came from, under what terms, and what was taken from it. Retrieval dates are Singapore time. SHA-256 hashes of the raw downloads are in `data/raw/manifest.csv` (not committed, rebuilt by `scripts/fetch_data.py`) and are copied into `data/inputs/manifest.csv` (committed) next to the hashes of every committed input.

**Nothing in this repository is surveyed traffic data.** The background turning volumes in `config/baseline_synthetic.json` are synthetic and are listed at the end.

## 1. Guidance documents (cited, not redistributed)

| Document | URL | Retrieved | SHA-256 of the copy read | Used for |
|---|---|---|---|---|
| LTA, *Transport Impact Assessment Guidelines for Developments*, 2019 Edition (PDF metadata: created 2018-12-06) | https://www.lta.gov.sg/content/dam/ltagov/industry_innovations/industry_matters/development_construction_resources/Street_Work_Proposals/Guidelines/TIA_Guidelines_WCP_Final_07Dec2018.pdf | 2026-11-09 | `83ef291d0c38b01410b76ea2efb0538b22e6a4302c7b4eae0026ebb5913f2fe1` | Annex A thresholds (TIA at 700+ condominium units); Table 2.1 assessment years; s2.6 study area; s2.7 survey practice; s5.2 growth 0-0.5% a year; s5.3 trip generation, distribution, modal split, assignment; s5.4 junction criteria (clear within 3 cycles; delay increase under 1 cycle), guide values (cycle 90-150 s, peak flow factor 0.95, 2,000 pcu/h/lane), Table 5.1 pcu factors; s7.4 construction traffic; Annex H PTAL method and bands |
| LTA, *Transport Impact Assessment Guidelines for Developers - Addendum, January 2020* (revision of August 2024) | https://lta.gov.sg/content/dam/ltagov/industry_innovations/industry_matters/development_construction_resources/Street_Work_Proposals/Guidelines/Addendum_to_2017_TIA_Guidelines_for_Developers-Jan2020.pdf | 2026-11-09 | `93e49a7b7e5ee7ecaeb310b056c3e053dcfea5166ca8fb782ad014576595470c` | Table 1.1 TIA classification (Type 1: 5 junctions or fewer, SIDRA); s2.2 PTAL comparison and non-PT improvements; s2.4 PUDO analysis; s2.5 report contents (used for the structure of REPORT.md) |
| LTA, *Code of Practice for Traffic Control at Work Zone*, July 2019 Edition | https://www.lta.gov.sg/content/dam/ltagov/industry_innovations/industry_matters/development_construction_resources/Street_Work_Proposals/codes_of_practice/COP_Traffic_Control_at_Work_Zone_July_2019_Edition.pdf | 2026-11-09 | `95571450955c8d93d5c0ee8946eda15090f5762cfb1a04a85d54a4627254dc86` | Definition of peak hours; 2-7, 2-8, 2-9; 3-5 zones; Tables 3-1, 3-2, 3-3, 3-4, 3-5, 3-6, 3-7, 3-8; 3-8 and 3-9 implementation and operation; 4-8, 4-19, 4-20 devices; Appendix II Table 18; Appendix III (TMA at 70 km/h or more) |
| Hong Kong Transport Department, *Transport Planning & Design Manual*, Volume 1, August 2026 Edition | https://www.td.gov.hk/filemanager/en/content_5055/V1_08_2026.pdf (linked from https://www.td.gov.hk/en/publications_and_press_releases/publications/tpdm/index.html) | 2026-11-09 | `9fd28813bd469a1991a77bf5798319e26dbb11e286afd657aec3bc2fa095a3b6` | Chapter 3 Annex D, Table 1 "Traffic Rates for Residential Developments at 95% Confidence Level": Private Housing High-Density R(A) 80 m2 and Medium-Density R(B) 100 m2, accessibility level A (mean and upper limit). These are Hong Kong rates, used only as published benchmarks; the ratio of attraction to generation in the R(B) row sets the counter-peak direction |
| Transportation Research Board, *Highway Capacity Manual 2000*, Chapter 16 | not online; cited from the published equations | - | - | turn factors (Exhibit 16-7), X_c (Eq. 16-8), pedestrian minimum green (Eq. 16-2), uniform and incremental delay (Eqs. 16-11, 16-12), LOS bounds (Exhibit 16-2) |
| Webster, F.V. (1958), *Traffic Signal Settings*, Road Research Technical Paper 39 | - | - | - | optimum cycle and delay formula |
| Akcelik, R. (1981), *Traffic Signals: Capacity and Timing Analysis*, ARRB Research Report 123 | - | - | - | overflow queue formula, in the form commonly reproduced; not checked against the original report |

## 2. Site

| Source | URL | Retrieved | Licence / terms | Used |
|---|---|---|---|---|
| URA press release pr26-75, *URA releases two sale sites at Chuan Grove and Plymouth Avenue/Dunearn Road* (27 Oct 2026) | https://www.ura.gov.sg/news/media/pr26-75/ | 2026-11-09 | Government website terms of use | Reserve List status, about 930 units |
| Annex A to pr26-75 (PDF) | https://isomer-user-content.by.gov.sg/467/38c12dec-1af0-4d3b-adc5-2ec5b0d305f4/pr26-75a.pdf | 2026-11-09 | same; SHA-256 `1b367a264a0ea1abf47415062d2967555f16a178eb98fe4ab443af2a6ece9a34` | site area 31,695.7 m2, zoning Residential, maximum GFA 79,240 m2, 930 units, 99-year lease; the site-location-plan link (an `eservice.ura.gov.sg/maps` URL whose `link` parameter is an lz-string-compressed JSON) gives the point 1.3536922, 103.8581157 |
| URA press release pr24-57 (3 Dec 2024) | https://www.ura.gov.sg/Corporate/Media-Room/Media-Releases/pr24-57 | 2026-11-10 | as above | earlier Chuan Grove site: about 555 units (committed development) |
| URA press release pr25-23 (13 May 2025) | https://www.ura.gov.sg/news/media/pr25-23/ | 2026-11-10 | as above | second Chuan Grove site: about 505 units (committed development) |
| URA, Master Plan 2025 Land Use Layer | https://data.gov.sg/datasets/d_a8c3546b26712e35021f3a681d0353ae/view | 2026-11-09 | Singapore Open Data Licence v1.0 | parcels zoned Residential, GPR 2.5 at the URA point -> `data/inputs/site.geojson` |
| URA, Master Plan 2019 Planning Area Boundary (No Sea) | https://data.gov.sg/datasets/d_4765db0e87b9c86336792efe8a1f7a66/view | 2026-11-09 | Singapore Open Data Licence v1.0 | planning area and region of the site; planning-area centroids for the distribution |

## 3. Travel behaviour

All SingStat Census of Population 2020 tables via data.gov.sg, Singapore Open Data Licence v1.0, retrieved 2026-11-09.

| Table | Dataset | Used |
|---|---|---|
| Employed Residents Aged 15 Years and Over by Usual Mode of Transport to Work, Type of Dwelling and Sex | d_148e3c9b9e5bb2a18b09ea9e15e02f05 | mode shares of residents of condominiums and other apartments |
| Resident Households by Type of Dwelling and Number of Employed Persons in Household | d_31b08a74dc59554fa4b1c2128a55488f | employed persons per condominium household ("5 or more" counted as 5) |
| Employed Residents ... by Planning Area of Workplace, Usual Mode of Transport to Work and Planning Region of Residence | d_5b38192e9c6f8d2c5f38c70939c76e71 | car/taxi commuters living in the North-East Region by workplace (distribution) |
| Employed Residents ... by Planning Area of Residence and Usual Mode of Transport to Work | d_1f8f5ec7201964e365c77551cab99503 | Serangoon row, context only |

Dataset pages: `https://data.gov.sg/datasets/<id>/view`. Census 2020 is six years old; travel behaviour has changed since (for example after the pandemic), which this study does not adjust for.

## 4. Public transport and road observations

| Source | Retrieved | Licence / terms | Used |
|---|---|---|---|
| LTA MRT Station Exit (GEOJSON), https://data.gov.sg/datasets/d_b39d3a0871985372d7e1637193335da5/view | 2026-11-09 | Singapore Open Data Licence v1.0 | exits within 1.2 km (PTAL, site map) |
| LTA DataMall Bus Stops, Bus Services, Bus Routes (API), files dated 2026-09-26 | 2026-09-26 | LTA DataMall terms; data accessed under the Singapore Open Data Licence | stops within 1.2 km; AM/PM peak headways; stop sequences, from which the author mapped services to junction movements (`config/junctions.json`) |
| LTA DataMall Passenger Volume by Bus Stops, August 2026 | 2026-09-26 | as above | weekday tap-ins and tap-outs by hour at six stops next to the site (peak-hour shares) |
| LTA DataMall Traffic Speed Bands, 209 samples from 2026-09-26 19:28 to 2026-10-03 00:06 | sampled in that week | as above | speeds on links within 250 m of each junction, weekdays only; the only AM-peak samples are from Monday 28 September 2026 |

**How the DataMall files were obtained.** DataMall needs an AccountKey. None is configured for this repository and none is stored in it. The files were downloaded in September and October 2026 with the owner's own key for an earlier project (`sg-bus-network-monitor`) and copied from that local folder with `scripts/fetch_data.py --datamall-cache <folder>`. Only derived extracts are committed.

## 5. Road network

| Source | Retrieved | Licence | Used |
|---|---|---|---|
| OpenStreetMap via the Overpass API (https://overpass-api.de/api/interpreter), roads and signal nodes in the box 1.344-1.360 N, 103.850-103.870 E; OSM base timestamp 2026-11-09T09:45:38Z | 2026-11-09 | Open Database License 1.0, (c) OpenStreetMap contributors, https://www.openstreetmap.org/copyright | road centrelines, `lanes`, `oneway`, `maxspeed`, `turn:lanes` tags, traffic-signal nodes -> `data/inputs/osm_roads.geojson`, `osm_signals.csv`. These two files are a derived database and remain under the ODbL |

OpenStreetMap lane tags were not checked on site. Where tags conflict (for example `lanes=3` with two `turn:lanes` entries) the reading used is stated in `config/junctions.json`.

## 6. Synthetic and assumed inputs

| Input | File | Basis |
|---|---|---|
| **Background turning volumes** (five entry flows, turning proportions, AM and PM) | `config/baseline_synthetic.json` | **Synthetic.** Chosen by the author to represent a moderately busy arterial corridor. Not surveyed, not derived from any count. Results are repeated over a range of multipliers |
| Lane use, phasing, lost time, minimum green | `config/junctions.json`, `tia/params.py` | Assumed |
| Committed developments' trip rates and access | `config/study.json` | Assumed: same per-unit rates as the site, via Chuan Grove |
| Every trip of the three sites through J1, none by Chuan Lane | `config/junctions.json` (`paths`) | Assumed; tested in REPORT.md section 6.3 |
| Car occupancy 1.0, opening year 2032, growth 0.5% a year | `config/study.json` | Assumed |
| Circle Line frequency 20 trains per hour, walking detour factor 1.3 | `config/study.json` | Assumed (PTAL) |
| Works location, lane closed, work-zone lane capacity 1,600 pcu/h | `config/study.json` | Assumed (TCP) |

## 7. Attribution text used on figures

"Map data (c) OpenStreetMap contributors (ODbL). Contains information from URA and LTA accessed under the Singapore Open Data Licence."
