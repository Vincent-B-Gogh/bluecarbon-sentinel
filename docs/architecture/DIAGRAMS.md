# BlueCarbon Sentinel — Technical Diagrams

All diagrams are maintained as editable Mermaid source files under `docs/assets/diagrams/` and render natively on GitHub.

## 1. Platform Architecture
Source: [`01-platform-architecture.mmd`](../assets/diagrams/01-platform-architecture.mmd)

```mermaid
flowchart LR
    subgraph Client["Frontend (apps/web/)"]
        UI["React 19 + TypeScript + Vite"]
        MAP["MapLibre GL JS (Satellite / Topo / Streets)"]
        UI --> MAP
    end

    subgraph API["Backend API (backend/app/)"]
        AUTH["Auth & RBAC (Argon2 + HttpOnly Sessions)"]
        PROJ["Projects & Boundary Versioning"]
        ECO["EcoWatch Orchestrator"]
        FIND["Findings & Investigation Service"]
        FIELD["FieldTrace Lite API"]
    end

    subgraph Science["Scientific Engine (Inherited, MIT)"]
        BC["src/bluecarbon/ (features, model, predict, carbon)"]
        CKPT["models/bluecarbon_v2.pt (U-Net resnet34, 25 ch)"]
    end

    subgraph Data["External Data Sources"]
        STAC["AWS Earth Search STAC (Sentinel-2 L2A)"]
        PC["Planetary Computer (Sentinel-1 RTC, NASADEM)"]
        GMW["Global Mangrove Watch v4.1.12 (30 m)"]
        MUR["Murray et al. (2022) Tidal Probability (30 m)"]
    end

    subgraph Storage["Persistence & Integrity"]
        DB["SQLAlchemy + Alembic (0001–0006, SQLite)"]
        ART["Artifact Storage (GeoTIFF, PNG, PDF, manifest.json)"]
    end

    UI -->|"/api/v1"| AUTH
    AUTH --> PROJ
    AUTH --> ECO
    AUTH --> FIND
    AUTH --> FIELD
    PROJ --> DB
    FIELD --> DB
    ECO --> STAC
    ECO --> PC
    ECO --> GMW
    ECO --> MUR
    ECO --> BC
    BC --> CKPT
    ECO --> ART
    ECO --> DB
    FIND --> ECO
    ART --> UI
```
*Only implemented components are depicted. The inherited BlueCarbon-AI package is isolated behind the EcoWatch orchestrator.*

---

## 2. End-to-End Monitoring Workflow
Source: [`02-monitoring-workflow.mmd`](../assets/diagrams/02-monitoring-workflow.mmd)

```mermaid
flowchart LR
    A["Study Area & Versioned Boundary (v1)"] --> B["STAC Discovery (Sentinel-2 L2A)"]
    B --> C["Preprocessing & SCL {4,5,6} Mask"]
    C --> D["25-Feature Stack (S2 + S1 + DEM + Tidal)"]
    D --> E["Habitat Classification (bluecarbon_v2.pt)"]
    C --> F["NDVI / NDMI & Temporal Change"]
    E --> G["GMW v4.1.12 Reference Comparison"]
    G --> H["Model Assessment & Disagreement Map"]
    H --> I["Deterministic Findings & Investigation Queue"]
    I --> J["Stratified Sample Plan (SAMPLE_TARGET)"]
    J -. "Future Field Visits" .-> K["FieldTrace Review (UNREVIEWED -> ACCEPTED)"]
    H --> L["PDF Report & SHA-256 Manifest"]
    F --> L
```
*Dashed arrows denote future field surveys required before local validation becomes available.*

---

## 3. EcoWatch Scientific Processing Pipeline
Source: [`03-ecowatch-pipeline.mmd`](../assets/diagrams/03-ecowatch-pipeline.mmd)

```mermaid
flowchart TD
    S2["Sentinel-2 L2A (10 m / 20 m, AWS Earth Search)"] --> PRE["BOA Radiometric Scaling & SCL {4,5,6} Mask"]
    CW["8-Scene Clear-Water Composite (10 m / 20 m)"] --> FEAT["25-Feature Tensor Assembly (EPSG:32643)"]
    S1["Sentinel-1 RTC (VV, VH, VH/VV in dB)"] --> FEAT
    DEM["NASADEM Elevation (30 m -> 10 m)"] --> FEAT
    TID["Murray Tidal Probability (30 m -> 10 m)"] --> FEAT
    PRE --> IDX["NDVI / NDMI (20 m) & Spectral Indices"]
    IDX --> FEAT
    PRE --> FEAT
    FEAT --> UNET["Inherited U-Net (resnet34, tile 256, overlap 64, TTA)"]
    UNET --> CLS["7-Class Habitat GeoTIFF (10 m)"]
    UNET --> CNF["Relative Softmax Confidence GeoTIFF (10 m)"]
    CLS --> AGG["3x3 Mode Aggregation (30 m Comparison Grid)"]
    AGG --> GMWCMP["GMW v4.1.12 Comparison & Disagreement Raster"]
```
*Input resolutions are preserved explicitly: Sentinel-2 optical bands (10 m / 20 m), NASADEM and Murray tidal probability (30 m), and GMW v4.1.12 reference (30 m).*

---

## 4. Data Provenance & Reproducibility
Source: [`04-provenance-reproducibility.mmd`](../assets/diagrams/04-provenance-reproducibility.mmd)

```mermaid
flowchart LR
    BND["Boundary GeoJSON (version, SHA-256)"] --> MAN["Canonical manifest.json"]
    OBS["Source STAC Items (T1, T2 IDs & Dates)"] --> MAN
    CFG["Processing Config (CRS, Mask Rules, Resampling)"] --> MAN
    MOD["Model Checkpoint (SHA-256: b486a9f0...)"] --> MAN
    REF["Reference Layer (GMW v4.1.12, DOI, CC-BY-4.0)"] --> MAN
    OUT["Outputs (GeoTIFF, PNG, CSV, GeoJSON, report.pdf)"] --> HASH["Per-File SHA-256 Checksums"]
    HASH --> MAN
    MAN --> VER["POST /runs/{id}/verify (74/74 VALID)"]
```
*Cryptographic verification proves artifact integrity against the recorded manifest; it does not by itself establish ecological accuracy.*

---

## 5. Model Assessment & Reference Agreement
Source: [`05-model-assessment.mmd`](../assets/diagrams/05-model-assessment.mmd)

```mermaid
flowchart LR
    CLS["U-Net Mangrove (10 m: 12.10 ha)"] --> MODE["3x3 Mode Resampling (30 m: 14.94 ha)"]
    GMW["GMW v4.1.12 2025 (30 m: 23.85 ha)"] --> CM["Common Valid Mask (13,754 px / 1,237.86 ha)"]
    MODE --> CM
    CM --> MET["IoU: 0.3596 | Dice/F1: 0.5290 | Prec: 0.6867 | Rec: 0.4302"]
    CM --> DIS["Disagreement Map (TP, FP/U-Net Only, FN/GMW Only, TN)"]
    DIS --> NOTE["Labelled: Reference-Map Agreement (NOT Local Field Accuracy)"]
```

---

## 6. Field Investigation Workflow (FieldTrace Lite)
Source: [`06-field-investigation.mmd`](../assets/diagrams/06-field-investigation.mmd)

```mermaid
flowchart LR
    DIS["Spatial Disagreement Strata (30 m)"] --> SP["Deterministic Stratified Sample Plan"]
    SP --> ST["SAMPLE_TARGET Pins (Proposed, NOT Ground Truth)"]
    ST -. "Field Survey" .-> OBS["Manual Entry / CSV / GeoJSON Import"]
    OBS --> REV["Independent Review (Self-Approval Guard)"]
    REV --> ELIG{"Eligible FIELD_VISIT?"}
    ELIG -- "Yes" --> EVAL["Local Field Accuracy Evaluation"]
    ELIG -- "No (Current State)" --> UNAV["LOCAL_FIELD_VALIDATION_UNAVAILABLE"]
```
