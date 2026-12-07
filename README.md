# Fragmented boundaries shape fiscal and utility stakes in Asian data centers

Research data and reproducibility code for the study by Yue Zhuo and Fengqi You. The study compares Singapore–Johor–Batam, Bangkok–Eastern Economic Corridor and Greater Tokyo to examine how metropolitan boundaries shape data center development, fiscal outcomes and utility service.

| Location | Contents |
| --- | --- |
| [data](data/README.md) | Source tables for the five main figures, three supplementary figures and two supplementary tables. The index describes units, reporting areas and scenario definitions. |
| [reproduction](reproduction/README.md) | Analysis and figure builders, archived inputs, pinned software requirements, replay commands and checksums for selected regenerated outputs. |
| [provenance](provenance/README.md) | Evidence-use identifiers and locators for the original publications, administrative records and utility data. |

To check the published CSVs, run `(cd data && sha256sum -c SHA256SUMS)` from the repository root. The [replay instructions](reproduction/README.md) describe how to make a disposable workspace and regenerate the figures and model outputs. The workflow starts with archived study inputs. Source collection, manual extraction, and inventory reconciliation are documented through the study and source locators.

Use the original providers' access and reuse terms for third-party records and layers. See [source and geospatial attribution](provenance/README.md). Cite the study and record the Git commit used in derived analyses. Citation metadata are in [CITATION.cff](CITATION.cff).
