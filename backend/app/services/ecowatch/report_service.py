"""PDF monitoring report generator using ReportLab."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.security import utc_now


def _fmt_num(val: float | int | None, digits: int = 3) -> str:
    if val is None:
        return "N/A"
    if isinstance(val, int):
        return f"{val:,}"
    return f"{val:.{digits}f}"


def _styled_table(rows: list[list[str]], col_widths: list[float] | None = None) -> Table:
    tbl = Table(rows, colWidths=col_widths)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#10262c")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def build_ecowatch_pdf_report(
    *,
    out_path: Path,
    run_id: str,
    project_name: str,
    project_location: str,
    boundary_version: int,
    boundary_area_ha: float,
    provider: str,
    stac_collection: str,
    t1_meta: dict[str, Any],
    t2_meta: dict[str, Any],
    analysis_crs: str,
    output_resolution_m: int,
    cloud_mask_method: str,
    results: dict[str, Any],
    model_info: dict[str, Any],
    warnings: list[str],
    manifest_sha256: str,
    layer_paths: dict[str, Path],
) -> Path:
    """Generate a traceable EcoWatch monitoring PDF report."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title=f"BlueCarbon Sentinel EcoWatch Report — {project_name}",
    )

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("BCSH1", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#10262c"))
    h2 = ParagraphStyle("BCSH2", parent=styles["Heading2"], fontSize=11.5, textColor=colors.HexColor("#1f5f6b"), spaceBefore=10)
    body = ParagraphStyle("BCSBody", parent=styles["BodyText"], fontSize=9, leading=12.5, textColor=colors.HexColor("#1e293b"))
    small = ParagraphStyle("BCSSmall", parent=styles["BodyText"], fontSize=8, leading=11, textColor=colors.HexColor("#475569"))

    story: list[Any] = []
    story.append(Paragraph("BLUECARBON SENTINEL — ECOWATCH MONITORING REPORT", h1))
    story.append(
        Paragraph(
            f"<b>Project:</b> {project_name} ({project_location}) &nbsp;|&nbsp; "
            f"<b>Run ID:</b> {run_id}<br/>"
            f"<b>Generated (UTC):</b> {utc_now().strftime('%Y-%m-%d %H:%M:%S UTC')} &nbsp;|&nbsp; "
            f"<b>Attributed Creator:</b> Created by Vincent",
            small,
        )
    )
    story.append(Spacer(1, 8))

    # 1. Study Area & Boundary Basis
    story.append(Paragraph("1. Study Area & Boundary Provenance", h2))
    story.append(
        Paragraph(
            f"Boundary version <b>v{boundary_version}</b> (EPSG:4326) with geodesic area "
            f"<b>{boundary_area_ha:,.2f} ha</b>. Note: Geometric boundary area describes the analysis "
            "polygon footprint only; it is neither an official legal forest extent nor verified mangrove cover.",
            body,
        )
    )

    # 2. Observed Satellite Acquisitions
    story.append(Paragraph("2. Satellite Observations [PROVENANCE: OBSERVED]", h2))
    t1_res = results.get("t1", {})
    t2_res = results.get("t2", {})
    acq_rows = [
        ["Epoch", "STAC Item ID", "Date (UTC)", "Platform", "Scene Cloud %", "SCL-Valid AOI %"],
        [
            "Baseline (t1)",
            str(t1_meta.get("item_id", "")),
            str(t1_meta.get("acquired_at", ""))[:10],
            str(t1_meta.get("platform", "")),
            _fmt_num(t1_meta.get("cloud_cover_pct"), 3),
            _fmt_num((t1_res.get("aoi_valid_fraction") or 0) * 100.0, 2) + "%",
        ],
        [
            "Comparison (t2)",
            str(t2_meta.get("item_id", "")),
            str(t2_meta.get("acquired_at", ""))[:10],
            str(t2_meta.get("platform", "")),
            _fmt_num(t2_meta.get("cloud_cover_pct"), 3),
            _fmt_num((t2_res.get("aoi_valid_fraction") or 0) * 100.0, 2) + "%",
        ],
    ]
    story.append(_styled_table(acq_rows, [2.3 * cm, 5.2 * cm, 2.2 * cm, 2.3 * cm, 2.5 * cm, 2.5 * cm]))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            f"<b>Provider / Collection:</b> {provider} / {stac_collection}. "
            f"<b>Radiometry:</b> PB t1={t1_meta.get('processing_baseline', 'N/A')} "
            f"(pre-offset applied={t1_meta.get('boa_offset_applied', 'N/A')}), "
            f"t2={t2_meta.get('processing_baseline', 'N/A')} "
            f"(pre-offset applied={t2_meta.get('boa_offset_applied', 'N/A')}). "
            "<b>Attribution:</b> Contains modified Copernicus Sentinel-2 data (ESA).",
            small,
        )
    )

    # 3. Processing & Alignment Methodology
    story.append(Paragraph("3. Preprocessing & Spectral Methodology [PROVENANCE: DERIVED]", h2))
    story.append(
        Paragraph(
            f"All bands are reprojected to <b>{analysis_crs}</b> on a common <b>{output_resolution_m} m</b> grid "
            "(matching the native 20 m SWIR B11 and SCL resolution; 10 m Red/NIR bands aggregated via average resampling; "
            "categorical SCL masked via nearest-neighbor). Radiometric scaling enforces single-application reflectance conversion "
            "(offset set to 0.0 when earthsearch:boa_offset_applied=True). "
            f"SCL Quality Mask: {cloud_mask_method} (labelled as SCL-valid observation coverage, not guaranteed cloud-free). "
            "Formulas: <b>NDVI = (B08 - B04)/(B08 + B04)</b>; <b>NDMI = (B08 - B11)/(B08 + B11)</b> with non-negative "
            "reflectance and denominator >= 0.005 stability rule.",
            body,
        )
    )

    # 4. NDVI, NDMI & Temporal Comparison
    story.append(Paragraph("4. Spectral Indicators & Temporal Comparison [PROVENANCE: DERIVED]", h2))
    chg = results.get("change", {})
    ndvi_chg = chg.get("ndvi_change", {})
    ndmi_chg = chg.get("ndmi_change", {})
    t1_ndvi = t1_res.get("ndvi", {})
    t2_ndvi = t2_res.get("ndvi", {})
    t1_ndmi = t1_res.get("ndmi", {})
    t2_ndmi = t2_res.get("ndmi", {})

    metrics_rows = [
        ["Indicator / Metric", "Baseline (t1)", "Comparison (t2)", "Delta (t2 - t1)"],
        [
            "NDVI Mean / Median",
            f"{_fmt_num(t1_ndvi.get('mean'))} / {_fmt_num(t1_ndvi.get('median'))}",
            f"{_fmt_num(t2_ndvi.get('mean'))} / {_fmt_num(t2_ndvi.get('median'))}",
            f"{_fmt_num(ndvi_chg.get('mean_delta'))} / {_fmt_num(ndvi_chg.get('median_delta'))}",
        ],
        [
            "NDVI Range (P10 .. P90)",
            f"{_fmt_num(t1_ndvi.get('p10'))} .. {_fmt_num(t1_ndvi.get('p90'))}",
            f"{_fmt_num(t2_ndvi.get('p10'))} .. {_fmt_num(t2_ndvi.get('p90'))}",
            f"{_fmt_num(ndvi_chg.get('p10_delta'))} .. {_fmt_num(ndvi_chg.get('p90_delta'))}",
        ],
        [
            "NDMI Mean / Median",
            f"{_fmt_num(t1_ndmi.get('mean'))} / {_fmt_num(t1_ndmi.get('median'))}",
            f"{_fmt_num(t2_ndmi.get('mean'))} / {_fmt_num(t2_ndmi.get('median'))}",
            f"{_fmt_num(ndmi_chg.get('mean_delta'))} / {_fmt_num(ndmi_chg.get('median_delta'))}",
        ],
        [
            "Compared Valid Intersection",
            f"{_fmt_num(t1_ndvi.get('valid_area_ha'), 2)} ha",
            f"{_fmt_num(t2_ndvi.get('valid_area_ha'), 2)} ha",
            f"{_fmt_num(chg.get('compared_area_ha'), 2)} ha ({_fmt_num((chg.get('compared_aoi_fraction') or 0) * 100, 1)}%)",
        ],
        [
            "NDVI Change (+ / - / stable ha, |Δ|>0.05)",
            "—",
            "—",
            f"+{_fmt_num(ndvi_chg.get('positive_change_area_ha'), 2)} / "
            f"-{_fmt_num(ndvi_chg.get('negative_change_area_ha'), 2)} / "
            f"{_fmt_num(ndvi_chg.get('stable_area_ha'), 2)}",
        ],
    ]
    story.append(_styled_table(metrics_rows, [5.4 * cm, 3.6 * cm, 3.6 * cm, 4.4 * cm]))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "<b>Interpretation constraint:</b> Spectral condition change only — not verified mangrove extent gain/loss, "
            "confirmed restoration, or carbon sequestration.",
            small,
        )
    )

    # 4b. SCL Class Partition (Water vs Vegetation vs Non-vegetated)
    t1_scl_cls = t1_ndvi.get("by_scl_class", {})
    t2_scl_cls = t2_ndvi.get("by_scl_class", {})
    if t1_scl_cls or t2_scl_cls:
        story.append(Spacer(1, 6))
        scl_rows = [["Accepted SCL Stratum", "t1 Area (ha) / Mean NDVI", "t2 Area (ha) / Mean NDVI"]]
        for key_name, label in (
            ("4_vegetation", "SCL 4 — Vegetation"),
            ("5_not_vegetated", "SCL 5 — Not-vegetated"),
            ("6_water", "SCL 6 — Water"),
        ):
            c1 = t1_scl_cls.get(key_name, {})
            c2 = t2_scl_cls.get(key_name, {})
            scl_rows.append(
                [
                    label,
                    f"{_fmt_num(c1.get('area_ha'), 2)} ha / {_fmt_num(c1.get('mean'), 4)}",
                    f"{_fmt_num(c2.get('area_ha'), 2)} ha / {_fmt_num(c2.get('mean'), 4)}",
                ]
            )
        story.append(_styled_table(scl_rows, [5.4 * cm, 5.8 * cm, 5.8 * cm]))

    # 5. Visual Layers
    story.append(Paragraph("5. Visual Monitoring Layers", h2))
    img_pairs = [
        ("t1_truecolor", "t1 True Color (OBSERVED/Scaled)", "t2_truecolor", "t2 True Color (OBSERVED/Scaled)"),
        ("t2_ndvi", "t2 NDVI (DERIVED)", "change_ndvi", "ΔNDVI Change (DERIVED)"),
    ]
    img_rows: list[list[Any]] = []
    for k_left, lbl_left, k_right, lbl_right in img_pairs:
        p_l, p_r = layer_paths.get(k_left), layer_paths.get(k_right)
        if p_l and p_l.exists() and p_r and p_r.exists():
            img_rows.append(
                [
                    [RLImage(str(p_l), width=7.5 * cm, height=4.4 * cm), Paragraph(lbl_left, small)],
                    [RLImage(str(p_r), width=7.5 * cm, height=4.4 * cm), Paragraph(lbl_right, small)],
                ]
            )
    if img_rows:
        story.append(Table(img_rows, colWidths=[8.5 * cm, 8.5 * cm]))

    # 6. Global Mangrove Watch External Reference & Stratified Comparison
    gmw_ref = results.get("gmw_reference", {})
    strat = results.get("mangrove_stratified", {})
    if gmw_ref and gmw_ref.get("doi"):
        story.append(
            Paragraph(
                f"6. External Mangrove Reference Extent — {gmw_ref.get('dataset_name', 'GMW')} "
                f"{gmw_ref.get('dataset_release', '')} [PROVENANCE: REFERENCE_PRODUCT]",
                h2,
            )
        )
        story.append(
            Paragraph(
                f"<b>DOI:</b> {gmw_ref.get('doi')} &nbsp;|&nbsp; "
                f"<b>License:</b> {gmw_ref.get('license', 'CC-BY-4.0')} &nbsp;|&nbsp; "
                f"<b>Source Resolution:</b> ~{gmw_ref.get('source_resolution_m', 30)} m (EPSG:4326) &nbsp;|&nbsp; "
                f"<b>Comparison Grid:</b> {gmw_ref.get('comparison_grid_resolution_m', 30)} m "
                f"({gmw_ref.get('comparison_grid_crs', analysis_crs)}, nearest-neighbor categorical reprojection).<br/>"
                f"<b>Caveat:</b> {gmw_ref.get('interpretation_label', '')} Global GMW accuracy is not site-specific ground truth.",
                small,
            )
        )
        story.append(Spacer(1, 4))
        y1 = gmw_ref.get("year_t1", 2023)
        y2 = gmw_ref.get("year_t2", 2025)
        geo_vec = gmw_ref.get("geodesic_vector_summary", {})
        gmw_rows = [
            ["GMW-Reported Metric (~30 m)", "Value (30 m Comparison Grid)", "Geodesic Vector / Notes"],
            [
                f"Mapped Mangrove Extent ({y1})",
                f"{_fmt_num(gmw_ref.get('mapped_extent_2023_ha'), 2)} ha",
                f"{_fmt_num(geo_vec.get('year_t1_ha'), 4)} ha (WGS84 ellipsoid)",
            ],
            [
                f"Mapped Mangrove Extent ({y2})",
                f"{_fmt_num(gmw_ref.get('mapped_extent_2025_ha'), 2)} ha",
                f"{_fmt_num(geo_vec.get('year_t2_ha'), 4)} ha (WGS84 ellipsoid)",
            ],
            [
                f"Mapped Persistence ({y1} ∩ {y2})",
                f"{_fmt_num(gmw_ref.get('intersection_persistent_ha'), 2)} ha",
                "MANGROVE_IN_BOTH_YEARS",
            ],
            [
                f"Product-Mapped Gain ({y2} only)",
                f"{_fmt_num(gmw_ref.get('product_mapped_gain_ha'), 2)} ha",
                "Not independently verified restoration",
            ],
            [
                f"Product-Mapped Loss ({y1} only)",
                f"{_fmt_num(gmw_ref.get('product_mapped_loss_ha'), 2)} ha",
                "Not automatic degradation proof",
            ],
        ]
        story.append(_styled_table(gmw_rows, [5.6 * cm, 4.8 * cm, 6.6 * cm]))

        gmw_imgs: list[list[Any]] = []
        p_g23, p_g25 = layer_paths.get("gmw_2023"), layer_paths.get("gmw_2025")
        p_mndvi = layer_paths.get("mangrove_t2_ndvi")
        if p_g23 and p_g23.exists() and p_g25 and p_g25.exists():
            gmw_imgs.append(
                [
                    [RLImage(str(p_g23), width=7.5 * cm, height=4.4 * cm), Paragraph(f"GMW {y1} Extent (REFERENCE_PRODUCT)", small)],
                    [RLImage(str(p_g25), width=7.5 * cm, height=4.4 * cm), Paragraph(f"GMW {y2} Extent (REFERENCE_PRODUCT)", small)],
                ]
            )
        if p_mndvi and p_mndvi.exists():
            gmw_imgs.append(
                [
                    [RLImage(str(p_mndvi), width=7.5 * cm, height=4.4 * cm), Paragraph("t2 NDVI within GMW Mangrove Mask (DERIVED)", small)],
                    Paragraph("Spectral indicators inside GMW mapped mangrove mask isolate canopy/moisture condition from surrounding upland.", small),
                ]
            )
        if gmw_imgs:
            story.append(Spacer(1, 4))
            story.append(Table(gmw_imgs, colWidths=[8.5 * cm, 8.5 * cm]))

        strata = strat.get("strata", {})
        if strata:
            story.append(Paragraph("7. Mangrove-Stratified Spectral Comparison (30 m Grid) [PROVENANCE: DERIVED]", h2))
            st_rows = [["Stratum", "Valid Area (t1 / t2 ha)", "NDVI (t1 -> t2 / Δ)", "NDMI (t1 -> t2 / Δ)"]]
            for skey, slabel in (
                ("persistent_mangrove", "Persistent Mangrove (2023∩2025)"),
                ("gmw_2023_mangrove", "GMW 2023 Mangrove Mask"),
                ("gmw_2025_mangrove", "GMW 2025 Mangrove Mask"),
                ("gmw_mapped_gain", "GMW Mapped Gain (2025 only)"),
                ("gmw_mapped_loss", "GMW Mapped Loss (2023 only)"),
                ("non_mangrove_terrestrial", "Non-Mangrove Terrestrial (SCL 4/5)"),
                ("open_water", "Open Water (SCL 6)"),
            ):
                sobj = strata.get(skey)
                if not sobj or sobj.get("stratum_total_pixels", 0) == 0:
                    continue
                t1s = sobj.get("t1", {})
                t2s = sobj.get("t2", {})
                dlt = sobj.get("temporal_delta", {})
                st_rows.append(
                    [
                        slabel,
                        f"{_fmt_num(t1s.get('valid_area_ha'), 2)} / {_fmt_num(t2s.get('valid_area_ha'), 2)}",
                        f"{_fmt_num(t1s.get('ndvi_mean'), 3)} -> {_fmt_num(t2s.get('ndvi_mean'), 3)} ({_fmt_num(dlt.get('ndvi_mean_delta'), 3)})",
                        f"{_fmt_num(t1s.get('ndmi_mean'), 3)} -> {_fmt_num(t2s.get('ndmi_mean'), 3)} ({_fmt_num(dlt.get('ndmi_mean_delta'), 3)})",
                    ]
                )
            story.append(_styled_table(st_rows, [5.1 * cm, 3.6 * cm, 4.1 * cm, 4.2 * cm]))

    # 8. Inherited Habitat Model Status & Exploratory Real-Site Inference
    story.append(Paragraph("8. Inherited Habitat Model Assessment [PROVENANCE: MODEL_DERIVED]", h2))
    story.append(
        Paragraph(
            f"<b>Status:</b> {model_info.get('status', 'UNAVAILABLE')} "
            f"({model_info.get('exploratory_status', 'N/A')})<br/>"
            f"<b>Model / Checkpoint:</b> {model_info.get('model_name', 'BlueCarbon-AI')} "
            f"[{model_info.get('arch', 'Unet')}/{model_info.get('encoder', 'resnet34')}] — "
            f"{model_info.get('checkpoint_filename', 'N/A')} "
            f"(SHA-256: {model_info.get('checkpoint_sha256', 'N/A')})<br/>"
            f"<b>Summary:</b> {model_info.get('reason', 'Not executed.')}",
            body,
        )
    )

    if model_info.get("status") == "COMPLETED":
        story.append(Spacer(1, 4))
        class_rows = [["Class ID / Name", "Predicted Area (ha)", "Share (%)", "Mean Conf (%)", "Median Conf (%)"]]
        for cls_item in model_info.get("class_summary", []):
            if cls_item.get("pixel_count", 0) == 0:
                continue
            class_rows.append(
                [
                    f"{cls_item['id']} — {cls_item['name']}",
                    f"{_fmt_num(cls_item.get('area_ha'), 2)} ha",
                    f"{_fmt_num(cls_item.get('share_of_valid_pct'), 2)}%",
                    f"{_fmt_num(cls_item.get('confidence_mean_pct'), 1)}%" if cls_item.get("confidence_mean_pct") is not None else "N/A",
                    f"{_fmt_num(cls_item.get('confidence_median_pct'), 1)}%" if cls_item.get("confidence_median_pct") is not None else "N/A",
                ]
            )
        if len(class_rows) > 1:
            story.append(_styled_table(class_rows, [5.0 * cm, 3.3 * cm, 2.7 * cm, 3.0 * cm, 3.0 * cm]))

        gmw_cmp = model_info.get("gmw_exploratory_comparison") or {}
        if gmw_cmp.get("both_mangrove_ha") is not None:
            story.append(Spacer(1, 6))
            cmp_rows = [
                [
                    f"Exploratory Agreement vs GMW {gmw_cmp.get('gmw_year_compared', '')} (30m mode grid)",
                    "Area / Metric",
                    "Interpretation Rule",
                ],
                [
                    "Both Mapped Mangrove (U-Net ∩ GMW)",
                    f"{_fmt_num(gmw_cmp.get('both_mangrove_ha'), 2)} ha",
                    "Exploratory spatial overlap only",
                ],
                [
                    "U-Net Only Mangrove",
                    f"{_fmt_num(gmw_cmp.get('unet_only_mangrove_ha'), 2)} ha",
                    "Predicted class=1 outside GMW mask",
                ],
                [
                    "GMW Only Mangrove",
                    f"{_fmt_num(gmw_cmp.get('gmw_only_mangrove_ha'), 2)} ha",
                    "GMW mapped mangrove not predicted class=1",
                ],
                [
                    "Jaccard IoU / Binary Agreement",
                    f"{_fmt_num(gmw_cmp.get('jaccard_iou'), 3)} / {_fmt_num(gmw_cmp.get('binary_spatial_agreement_pct'), 1)}%",
                    "NOT local ground-truth accuracy",
                ],
            ]
            story.append(_styled_table(cmp_rows, [6.2 * cm, 4.3 * cm, 6.5 * cm]))

        p_cls = layer_paths.get("model_habitat_class")
        p_cnf = layer_paths.get("model_confidence")
        if p_cls and p_cls.exists() and p_cnf and p_cnf.exists():
            story.append(Spacer(1, 6))
            story.append(
                Table(
                    [
                        [
                            [RLImage(str(p_cls), width=7.5 * cm, height=4.4 * cm), Paragraph("Exploratory U-Net Habitat (10m MODEL_DERIVED)", small)],
                            [RLImage(str(p_cnf), width=7.5 * cm, height=4.4 * cm), Paragraph("U-Net Top-Class Confidence % (10m MODEL_DERIVED)", small)],
                        ]
                    ],
                    colWidths=[8.5 * cm, 8.5 * cm],
                )
            )

        for lim in model_info.get("limitations", []):
            story.append(Paragraph(f"• {lim}", small))

        # 8b. V1.3 Model Evaluation, Disagreement & Field Validation Plan
        eval_obj = model_info.get("evaluation") or {}
        if eval_obj:
            story.append(Spacer(1, 6))
            story.append(Paragraph("8b. Spatial Disagreement & Field Validation Readiness", h2))
            ar = eval_obj.get("area_reconciliation") or {}
            n10 = ar.get("native_10m_grid") or {}
            c30 = ar.get("comparison_30m_grid") or {}
            story.append(
                Paragraph(
                    f"<b>Native 10 m Mangrove Area:</b> {_fmt_num(n10.get('mangrove_area_ha'), 2)} ha "
                    f"vs <b>30 m Mode Comparison Grid:</b> {_fmt_num(c30.get('unet_mangrove_area_ha'), 2)} ha "
                    f"(Δ {_fmt_num(ar.get('difference_30m_minus_10m_ha'), 2)} ha). "
                    f"<b>Field Validation Status:</b> {eval_obj.get('local_field_validation_status', 'LOCAL_FIELD_VALIDATION_UNAVAILABLE')}.",
                    small,
                )
            )
            cmat = eval_obj.get("binary_confusion_matrix") or {}
            cnts = cmat.get("counts") or {}
            mets = cmat.get("metrics") or {}
            cm_rows = [
                ["Exploratory Metric (vs GMW, NOT ground truth)", "Value"],
                ["TP / FP / FN / TN (30 m pixels)", f"{cnts.get('true_positive_px', 0)} / {cnts.get('false_positive_px', 0)} / {cnts.get('false_negative_px', 0)} / {cnts.get('true_negative_px', 0)}"],
                ["IoU / Dice-F1", f"{_fmt_num(mets.get('iou'), 4)} / {_fmt_num(mets.get('dice_f1'), 4)}"],
                ["Ref-Positive Precision / Recall", f"{_fmt_num(mets.get('reference_positive_precision'), 4)} / {_fmt_num(mets.get('reference_positive_recall'), 4)}"],
                ["Specificity / Balanced Accuracy", f"{_fmt_num(mets.get('specificity'), 4)} / {_fmt_num(mets.get('balanced_accuracy'), 4)}"],
                ["Overall Pixel Agreement (inflated by non-mangrove)", _fmt_num(mets.get('overall_pixel_agreement'), 4)],
            ]
            story.append(Spacer(1, 3))
            story.append(_styled_table(cm_rows, [9.5 * cm, 7.5 * cm]))
            p_dis = layer_paths.get("model_disagreement")
            if p_dis and p_dis.exists():
                story.append(Spacer(1, 4))
                story.append(RLImage(str(p_dis), width=9.0 * cm, height=5.2 * cm))
                story.append(Paragraph("30 m Spatial Disagreement (emerald=both, sky=U-Net only, rose=GMW only)", small))
            smp = model_info.get("sampling_plan") or {}
            if smp.get("total_samples"):
                story.append(
                    Paragraph(
                        f"<b>Stratified Survey Targets (SAMPLE_TARGET — NOT ground truth):</b> "
                        f"{smp.get('total_samples')} points (seed={smp.get('seed')}, min_dist={smp.get('min_distance_m')} m).",
                        small,
                    )
                )

    story.append(Paragraph("9. Confounders, Limitations & Cryptographic Integrity", h2))
    for w in warnings:
        story.append(Paragraph(f"• {w}", small))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            f"<b>Canonical Manifest SHA-256:</b> {manifest_sha256}<br/>"
            "Cryptographic verification confirms artifact integrity relative to the recorded manifest; "
            "it does not establish ecological truth or regulatory carbon credit certification.",
            small,
        )
    )

    doc.build(story)
    return out_path
