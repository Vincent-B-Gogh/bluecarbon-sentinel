# Third-Party Notices and Attribution Inventory

**Project:** BlueCarbon Sentinel  
**Created by:** Vincent  
**Repository:** https://github.com/Vincent-B-Gogh/bluecarbon-sentinel  

---

## 1. Inherited Scientific Foundation (MIT License)

BlueCarbon Sentinel incorporates scientific modules, configuration schemas, model checkpoints, and demonstration artifacts originally developed in **BlueCarbon-AI**:

- **Source Repository:** https://github.com/yanicksanchez14-creator/bluecarbon-ai
- **Author:** Yanick Sanchez
- **License:** MIT License (see [LICENSE](LICENSE))

```text
MIT License

Copyright (c) 2025-2026 Yanick Sanchez

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Inherited components include `src/bluecarbon/`, `models/bluecarbon_v2.pt`, `models/bluecarbon_v2.seagrass.json`, `models/model_report.json`, `data/soil_carbon_cores.csv`, `data/site_biomass.json`, `configs/`, `demo_data/`, `demo_kelp/`, `scripts/`, `app/streamlit_app.py`, and `tests/`.

---

## 2. Secondary Architectural Reference

- **CO2NEX-Wallet / project-data:** https://github.com/CO2NEX-Wallet/project-data  
  Referenced for high-level architectural patterns around evidence manifests and transaction record structure only. No environmental datasets, project records, or blockchain transactions from that repository are merged into BlueCarbon Sentinel.

---

## 3. Preliminary Inventory of External Datasets, Models & Libraries Requiring Attribution / License Verification

> **Important Notice:** This inventory catalogs third-party assets referenced or bundled in the inherited codebase and planned architecture. **Inclusion here does not constitute legal clearance for commercial or production redistribution.** Each external dataset and model license must be independently verified against the specific deployment use case.

### A. Satellite & Geospatial Datasets (Referenced in `README.md`, `docs/METHODOLOGY.md`, `configs/default.yaml`)
| Asset | Source / Citation | Status / Verification Needed |
|---|---|---|
| Sentinel-2 L2A (`COPERNICUS/S2_SR_HARMONIZED`) | ESA Copernicus | Open Copernicus data policy; attribution required. |
| Cloud Score+ (`GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED`) | Google / Pasquarella et al. (2023) | Verify Earth Engine / CC-BY terms. |
| Sentinel-1 SAR & ALOS PALSAR-2 Yearly Mosaic | ESA Copernicus / JAXA | Verify JAXA ALOS PALSAR-2 mosaic terms for non-research use. |
| ESA WorldCover 2021 v200 | Zanaga et al. (2022), ESA | Typically CC-BY-4.0; verify exact dataset license. |
| Global Mangrove Watch v3 (2020) | Bunting et al. (2022) | Verify CC-BY-4.0 / commercial use terms. |
| GWL_FCS30 | Zhang et al. (2023) | Verify ESSD / dataset license terms. |
| Global Intertidal / Tidal Wetland Change | Murray et al. (2019, 2022) | Verify Science / UQ / JCU dataset terms. |
| Allen Coral Atlas v2.0 | Allen Coral Atlas Partnership (2022) | Verify CC-BY-4.0 / non-commercial restrictions if any. |
| NASADEM (`NASA/NASADEM_HGT/001`) | NASA JPL | Public domain / NASA Earthdata policy; verify attribution. |
| GEBCO Grid | GEBCO / Sat-IO | Verify GEBCO Terms of Use & attribution. |
| Mangrove Aboveground Biomass (2000) | Simard et al. (2019), NASA ORNL DAAC 1665 | NASA ORNL DAAC open data; attribution required. |
| GEDI L4A & Meta 1m Canopy Height | NASA GEDI / Meta | Verify respective data licenses (especially Meta canopy height). |
| Coastal Carbon Library v1.7.0 (`data/soil_carbon_cores.csv`) | Smithsonian Environmental Research Center (2023), doi:10.25573/serc.21565671 | Bundled reduced CSV (`2,515` cores); verify CC-BY-4.0 and individual study citations. |
| IPCC 2013 Wetlands Supplement (Ch. 4) | IPCC (2014) | Reference emission/accumulation defaults; verify citation rules. |
| Regional Survey Layers (FWC, Seamap Australia, VIMS, NOAA/TPWD, CDFW, MassDEP, NJDEP, PREP/UNH, EMODnet, USFWS NWI, EA England, NRW Wales, NatureScot, NPWS Ireland) | Respective public agencies listed in `configs/default.yaml` | Used during upstream label generation; verify individual agency terms if re-fetched. |
| India BM FR05.001 Methodology Profile | Bureau of Energy Efficiency (BEE), Ministry of Power, Government of India | Reference public methodology document for CarbonCore eligibility/profile metadata; verify official PDF terms and version before release. |

### B. Pre-trained Model Weights & Code Dependencies
| Asset | Source / License | Notes |
|---|---|---|
| `models/bluecarbon_v2.pt` (U-Net ResNet-34) | Inherited from BlueCarbon-AI (MIT) + `segmentation-models-pytorch` / ImageNet ResNet-34 weights | Verify upstream ResNet-34 / `timm` weight licenses (`Apache-2.0` / `BSD-3-Clause` / `MIT` depending on backbone). |
| `models/bluecarbon_v2.seagrass.json` | Inherited from BlueCarbon-AI (MIT) / LightGBM | Disabled (`enabled: false`) in current release; LightGBM is MIT. |
| Prithvi-EO-1.0-100M (`src/bluecarbon/prithvi.py`) | `ibm-nasa-geospatial/Prithvi-EO-1.0-100M` (documented as Apache-2.0) | Optional candidate model; not bundled in `models/`. |
| Python Core Libraries | `pyproject.toml` (`torch`, `rasterio`, `pyproj`, `scipy`, `lightgbm`, `pydantic`, `typer`, `reportlab`, `matplotlib`, etc.) | BSD/MIT/Apache/PSF licenses; verify full transitive tree at release. |
| Planned Web & Contract Libraries | React, Vite, Tailwind CSS, shadcn/ui, MapLibre GL JS, Recharts, FastAPI, SQLAlchemy, Alembic, OpenZeppelin Contracts, Foundry | To be inventoried with exact pinned versions upon installation in later milestones. |
