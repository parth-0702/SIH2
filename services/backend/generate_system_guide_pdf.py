"""
generate_system_guide_pdf.py
Generates an authoritative, beautifully formatted technical reference PDF:
"Netra-Screen: Deep Learning Models & Decision-Making Systems Architecture"
"""
import os
import sys
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas

# Palette
TEAL_PRIMARY = colors.HexColor("#1A535C")
TEAL_SECONDARY = colors.HexColor("#2F8176")
TEAL_LIGHT = colors.HexColor("#EAF4F2")
ACCENT_CORAL = colors.HexColor("#FF6B6B")
ACCENT_AMBER = colors.HexColor("#F7B267")
TEXT_DARK = colors.HexColor("#1D2D44")
TEXT_MUTED = colors.HexColor("#5A6B7C")
BG_LIGHT = colors.HexColor("#F8FAFA")
LINE_COLOR = colors.HexColor("#D1DFDE")
WHITE = colors.HexColor("#FFFFFF")

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super(NumberedCanvas, self).__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super(NumberedCanvas, self).showPage()
        super(NumberedCanvas, self).save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(TEXT_MUTED)
        
        # Don't draw header/footer on cover if it looks like cover
        if self._pageNumber > 1:
            # Header
            self.drawString(20 * mm, 285 * mm, "NETRA-SCREEN — AI Models & Clinical Decision Systems Guide")
            self.setStrokeColor(LINE_COLOR)
            self.setLineWidth(0.5)
            self.line(20 * mm, 282 * mm, 190 * mm, 282 * mm)
            
            # Footer
            self.drawString(20 * mm, 12 * mm, "Confidential — For Clinical & Technical Architecture Review")
            page_text = f"Page {self._pageNumber} of {page_count}"
            self.drawRightString(190 * mm, 12 * mm, page_text)
            self.line(20 * mm, 15 * mm, 190 * mm, 15 * mm)
            
        self.restoreState()


def create_pdf(output_path: str):
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm
    )

    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=24,
        leading=28,
        textColor=TEAL_PRIMARY,
        spaceAfter=6
    )
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=12,
        leading=16,
        textColor=TEAL_SECONDARY,
        spaceAfter=15
    )
    h1_style = ParagraphStyle(
        'Heading1_Custom',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=15,
        leading=18,
        textColor=TEAL_PRIMARY,
        spaceBefore=12,
        spaceAfter=6,
        keepWithNext=True
    )
    h2_style = ParagraphStyle(
        'Heading2_Custom',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=11.5,
        leading=15,
        textColor=TEAL_SECONDARY,
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True
    )
    body_style = ParagraphStyle(
        'Body_Custom',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=TEXT_DARK,
        spaceAfter=6
    )
    bullet_style = ParagraphStyle(
        'Bullet_Custom',
        parent=body_style,
        leftIndent=12,
        firstLineIndent=-8,
        spaceAfter=3
    )
    code_callout = ParagraphStyle(
        'CodeCallout',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=8,
        leading=11,
        textColor=TEXT_DARK,
        backColor=BG_LIGHT,
        borderColor=LINE_COLOR,
        borderWidth=0.5,
        borderPadding=6,
        spaceBefore=4,
        spaceAfter=6
    )
    table_text = ParagraphStyle(
        'TableText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.8,
        leading=10.5,
        textColor=TEXT_DARK
    )
    table_header = ParagraphStyle(
        'TableHeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10.5,
        textColor=WHITE
    )

    story = []

    # ── HEADER / BANNER ──
    story.append(Paragraph("NETRA-SCREEN SYSTEM ARCHITECTURE", subtitle_style))
    story.append(Paragraph("Comprehensive Guide to AI Models & Decision Engines", title_style))
    story.append(Paragraph("<b>Scope:</b> Neural Network Mechanisms, Image Quality Gateways, Triage Rules, Spatial Routing & Clinical Decision Support", body_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=TEAL_PRIMARY, spaceBefore=4, spaceAfter=14))

    # ── EXECUTIVE SUMMARY ──
    story.append(Paragraph("1. System Overview & Decision Philosophy", h1_style))
    summary_text = (
        "<b>Netra-Screen</b> is an end-to-end tele-ophthalmology screening platform designed for rural and primary "
        "health centers (PHCs). Rather than acting as a black-box autonomous diagnostic tool, the system functions as a "
        "<b>multi-stage clinical decision support pipeline</b>. Decisions in Netra-Screen occur across five distinct tiers: "
        "(1) <i>Image Quality Gatekeeping</i>, (2) <i>Deep Learning Diabetic Retinopathy (DR) Staging</i>, "
        "(3) <i>Explainable Visual Attention (Grad-CAM)</i>, (4) <i>Clinical Triage & Urgency Flagging</i>, "
        "and (5) <i>Geospatial Capacity-Balanced Specialist Routing</i>. Final diagnostic sign-off is strictly reserved for "
        "licensed ophthalmologists."
    )
    story.append(Paragraph(summary_text, body_style))
    story.append(Spacer(1, 4 * mm))

    # ── HOW THE CORE AI MODEL WORKS ──
    story.append(Paragraph("2. Deep Dive: How the Core DR Model Works", h1_style))
    model_intro = (
        "The core diagnostic classifier in Netra-Screen is a fine-tuned <b>EfficientNet-B4 Convolutional Neural Network</b>. "
        "It evaluates digital fundus photographs and maps them into the 5 International Clinical Diabetic Retinopathy (ICDR) severity levels."
    )
    story.append(Paragraph(model_intro, body_style))

    story.append(Paragraph("A. Input Preprocessing & Mathematical Contract", h2_style))
    preproc_text = (
        "Every incoming photograph is subjected to a deterministic mathematical contract before reaching the model: "
        "<br/>• <b>Resolution Resizing:</b> Resized to exactly <b>380 × 380 pixels</b> using bilinear interpolation. "
        "<br/>• <b>Tensor Conversion:</b> Color channels transformed from RGB integers [0, 255] to floating-point tensors in range [0.0, 1.0]. "
        "<br/>• <b>ImageNet Standardization:</b> Normalized using channel-wise mean μ = [0.485, 0.456, 0.406] and standard deviation σ = [0.229, 0.224, 0.225]. "
        "<br/>• <b>Batch Expansion:</b> Formatted into tensor shape <code>[1, 3, 380, 380]</code>."
    )
    story.append(Paragraph(preproc_text, body_style))

    story.append(Paragraph("B. Model Architecture & Layer Configuration", h2_style))
    arch_text = (
        "The network utilizes compound scaling (depth, width, and resolution) via Mobile Inverted Bottleneck Convolutions (MBConv) "
        "with Squeeze-and-Excitation optimization: "
        "<br/>• <b>Backbone:</b> EfficientNet-B4 with 19.3 million parameters extracted through 32 MBConv stages. "
        "<br/>• <b>Feature Extraction:</b> Final convolutional feature map yields a rich 1792-channel spatial representation. "
        "<br/>• <b>Regularization:</b> Global Adaptive Average Pooling followed by a <b>Dropout rate of p = 0.40</b> to inhibit co-adaptation. "
        "<br/>• <b>Classification Head:</b> Fully connected linear layer: <code>nn.Linear(in_features=1792, out_features=5)</code>, emitting raw logits [z₀, z₁, z₂, z₃, z₄]."
    )
    story.append(Paragraph(arch_text, body_style))

    story.append(Paragraph("C. Probability Distribution & Classification Decision", h2_style))
    prob_text = (
        "The 5 logits correspond to the 5 progressive DR stages: "
        "<b>0: No DR</b>, <b>1: Mild NPDR</b>, <b>2: Moderate NPDR</b>, <b>3: Severe NPDR</b>, and <b>4: Proliferative DR (PDR)</b>. "
        "<br/>The model evaluates probability using the Softmax activation function:"
    )
    story.append(Paragraph(prob_text, body_style))
    story.append(Paragraph("P(class = i) = exp(zᵢ) / ∑_{j=0}^{4} exp(zⱼ)  for i ∈ {0, 1, 2, 3, 4}", code_callout))
    
    scoring_text = (
        "• <b>Predicted Grade:</b> argmax_{i} P(class = i) (the class with the highest probability). <br/>"
        "• <b>Confidence Score:</b> max_{i} P(class = i) (ranging between 0.0 and 1.0). <br/>"
        "• <b>Referable DR Probability:</b> P(referable) = P(Moderate) + P(Severe) + P(Proliferative) = P(2) + P(3) + P(4). "
        "If Predicted Grade ≥ 2, the case is marked as clinically referable."
    )
    story.append(Paragraph(scoring_text, body_style))

    story.append(Paragraph("D. Interpretability & Explainability via Grad-CAM", h2_style))
    gradcam_text = (
        "To prevent 'black box' diagnosis and assist ophthalmologists during tele-review, Netra-Screen calculates "
        "<b>Gradient-weighted Class Activation Mapping (Grad-CAM)</b> at the final feature layer (<code>model.features[-1]</code>): "
        "<br/>1. <b>Gradient Backpropagation:</b> The gradient of the winning class logit y^c is calculated with respect to each feature activation map A^k. "
        "<br/>2. <b>Neuron Importance Weights:</b> Global average pooling of gradients: α_k^c = (1/Z) ∑ᵢ ∑ⱼ (∂y^c / ∂A_{i,j}^k). "
        "<br/>3. <b>Rectified Linear Activation:</b> Weighted linear combination L^c = ReLU(∑_k α_k^c A^k), focusing exclusively on features that positively support the predicted DR grade. "
        "<br/>4. <b>Dynamic Contour Overlay:</b> Netra-Screen performs quantile thresholding (top 18% highest activations) with morphological dilation and erosion, generating an amber boundary contour that pinpoints lesions (microaneurysms, hemorrhages, hard exudates) while leaving healthy retinal tissue transparent."
    )
    story.append(Paragraph(gradcam_text, body_style))
    story.append(Spacer(1, 4 * mm))

    # ── TRAINING & VALIDATION BENCHMARKS ──
    story.append(Paragraph("E. Checkpoint Validation & Held-out Performance", h2_style))
    perf_text = (
        "The deployed model checkpoint (<code>robust_efficientnet_b4_dr.pth</code>, Best Epoch 18) was trained on the APTOS-2019 dataset "
        "with strict byte-level deduplication, group-aware holdouts, square-root class weighting, and AdamW optimization. "
        "Independent scoring on the <b>701 held-out test images</b> yielded verified clinical-grade metrics:"
    )
    story.append(Paragraph(perf_text, body_style))

    # Table of metrics
    metrics_data = [
        [Paragraph("Metric", table_header), Paragraph("Score", table_header), Paragraph("Clinical Interpretation", table_header)],
        [Paragraph("Overall Accuracy", table_text), Paragraph("<b>84.59%</b>", table_text), Paragraph("Proportion of cases correctly assigned to exact ICDR grade 0-4", table_text)],
        [Paragraph("Quadratic Weighted Kappa (QWK)", table_text), Paragraph("<b>0.911</b>", table_text), Paragraph("Near-perfect inter-rater agreement with expert clinical graders", table_text)],
        [Paragraph("Referable DR Sensitivity", table_text), Paragraph("<b>93.80%</b>", table_text), Paragraph("93.8% of patients needing treatment (Grade 2+) are caught (low false negatives)", table_text)],
        [Paragraph("Referable DR Specificity", table_text), Paragraph("<b>93.91%</b>", table_text), Paragraph("93.9% of healthy/mild patients are spared unnecessary hospital referrals", table_text)],
        [Paragraph("Referable ROC-AUC", table_text), Paragraph("<b>0.982</b>", table_text), Paragraph("High separability between non-referable and vision-threatening cases", table_text)],
        [Paragraph("Macro F1-Score", table_text), Paragraph("<b>0.684</b>", table_text), Paragraph("Balanced performance across rare classes (Severe & Proliferative DR)", table_text)],
    ]
    t_metrics = Table(metrics_data, colWidths=[42 * mm, 24 * mm, 108 * mm])
    t_metrics.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), TEAL_PRIMARY),
        ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -1), 0.5, LINE_COLOR),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, BG_LIGHT]),
    ]))
    story.append(t_metrics)
    story.append(Spacer(1, 5 * mm))

    # ── ALL MODELS IN THE SYSTEM ──
    story.append(PageBreak())
    story.append(Paragraph("3. Complete Catalog of Decision Models in the System", h1_style))
    catalog_intro = (
        "Netra-Screen incorporates <b>7 distinct decision modules and specialized models</b> that collaborate "
        "to ensure safe, resilient, and equitable clinical care. Below is the systematic breakdown of every model:"
    )
    story.append(Paragraph(catalog_intro, body_style))

    # Model 1
    story.append(Paragraph("Model 1: Retinal Image Quality Control (QC) Gatekeeper", h2_style))
    m1_text = (
        "<b>File:</b> <code>services/backend/image_qc.py</code> | <b>Paradigm:</b> Computer Vision & Statistical Signal Processing<br/>"
        "<b>Role in Decision:</b> Validates physical fundus photograph gradeability before passing data to AI models or clinicians. "
        "Rejects degraded, ungradable, or non-retinal photos immediately with clear corrective feedback for the health worker.<br/>"
        "• <b>Blur / Sharpness Check:</b> Evaluates focus via the variance of the Laplacian: σ²(∇²I_gray). Fundus photography contains naturally smooth tissue; threshold is calibrated to <code>BLUR_THRESHOLD ≥ 10.0</code>.<br/>"
        "• <b>Brightness / Illumination Check:</b> Computes mean pixel intensity μ(I_gray). Rejects underexposed images (< 40.0) or overexposed flash glare (> 220.0).<br/>"
        "• <b>Retinal Circle / Field Verification:</b> Employs dual-mode detection: (a) OpenCV Hough Circles transform for circular fundus masks; and (b) HSV color-space warm saturated contour analysis as a robust fallback for edge-cropped camera sensors. Requires retinal field coverage ratio ≥ 20% (<code>RETINA_CIRCLE_MIN_RATIO = 0.20</code>)."
    )
    story.append(Paragraph(m1_text, body_style))
    story.append(Spacer(1, 2 * mm))

    # Model 2
    story.append(Paragraph("Model 2: Core Deep Learning DR Grading & Severity Classifier", h2_style))
    m2_text = (
        "<b>Files:</b> <code>services/ml/inference.py</code>, <code>services/backend/model_service.py</code> | <b>Paradigm:</b> Deep CNN (PyTorch)<br/>"
        "<b>Role in Decision:</b> Computes the automated severity grade (0 to 4), confidence probability, and referability status. "
        "Operates with zero synthetic fallback: if weights are absent, it returns an explicit HTTP 503 rather than fabricating medical output."
    )
    story.append(Paragraph(m2_text, body_style))
    story.append(Spacer(1, 2 * mm))

    # Model 3
    story.append(Paragraph("Model 3: Clinical Triage & Urgency Decision Engine", h2_style))
    m3_text = (
        "<b>Files:</b> <code>services/backend/app.py</code> (<code>is_urgent()</code>), <code>config.py</code> | <b>Paradigm:</b> Clinical Rule-Based Triage<br/>"
        "<b>Role in Decision:</b> Stratifies incoming cases into standard vs. urgent clinical priority. A case is flagged as <b>URGENT</b> if: "
        "<br/>1. <code>ai_grade ≥ URGENT_GRADE_THRESHOLD (3)</code>: Severe NPDR or Proliferative DR represents imminent risk of retinal detachment or permanent blindness. "
        "<br/>2. <code>ai_confidence < URGENT_CONFIDENCE_THRESHOLD (0.60)</code>: Low model certainty indicates an ambiguous, borderline, or atypical presentation requiring rapid human specialist resolution. "
        "<br/><b>Decision Consequence:</b> Urgent cases bubble to the top of the doctor's queue (sorted by <code>urgent DESC, submitted_at ASC</code>) and display high-visibility warning badges across UI dashboards."
    )
    story.append(Paragraph(m3_text, body_style))
    story.append(Spacer(1, 2 * mm))

    # Model 4
    story.append(Paragraph("Model 4: Geospatial & Queue-Aware Doctor Routing Engine", h2_style))
    m4_text = (
        "<b>File:</b> <code>services/backend/routing.py</code> | <b>Paradigm:</b> Spherical Trigonometry + Load Balancing Optimization<br/>"
        "<b>Role in Decision:</b> Automatically assigns the patient's case to the nearest available eye hospital without relying on third-party paid APIs.<br/>"
        "• <b>Haversine Distance Formulation:</b> Calculates spherical great-circle distance between Health Worker PHC coordinates (φ₁, λ₁) and all registered doctor centers (φ₂, λ₂):"
    )
    story.append(Paragraph(m4_text, body_style))
    story.append(Paragraph("d = 2R · arcsin( √( sin²(Δφ/2) + cos(φ₁)cos(φ₂)sin²(Δλ/2) ) ), where R = 6371 km", code_callout))
    routing_details = (
        "• <b>Capacity Constraints & Load Balancing:</b> Doctor queues are inspected in ascending distance order. "
        "If a doctor's pending queue reaches <code>OVERFLOW_THRESHOLD ≥ 10</code>, they are bypassed to avoid burnout and review delays. "
        "If all doctors are at capacity, the case routes to the doctor with the lowest pending workload."
    )
    story.append(Paragraph(routing_details, body_style))
    story.append(Spacer(1, 2 * mm))

    # Model 5
    story.append(Paragraph("Model 5: Clinician-in-the-Loop Diagnostic & Referral Model", h2_style))
    m5_text = (
        "<b>Files:</b> <code>services/backend/app.py</code> (<code>/api/doc/cases/<id>/review</code>), <code>DoctorReviewPanel.tsx</code> | <b>Paradigm:</b> Human-in-the-Loop (HITL) Medical Verification<br/>"
        "<b>Role in Decision:</b> The final diagnostic and legal medical authority rests with the ophthalmologist. "
        "The doctor inspects high-resolution fundus images, Grad-CAM attention outlines, and AI metrics, then makes one of two formal decisions: "
        "<br/>• <b>Action 'review' (Discharge / Local Follow-up):</b> Assigns confirmed <code>doctor_grade</code>, records management notes, sets status to <code>Reviewed</code>. "
        "<br/>• <b>Action 'refer' (Tertiary Hospital Escalation):</b> Assigns confirmed grade, enters mandatory specialized referral instructions (e.g. anti-VEGF injection, panretinal photocoagulation), sets status to <code>Referred</code>."
    )
    story.append(Paragraph(m5_text, body_style))
    story.append(Spacer(1, 2 * mm))

    # Model 6
    story.append(Paragraph("Model 6: Supplementary Anatomical & Lesion Segmentation Models", h2_style))
    m6_text = (
        "<b>Files:</b> <code>services/ml/structures.py</code>, <code>services/ml/anatomy.py</code> | <b>Paradigm:</b> TorchScript Pixel-Level Neural Segmentation<br/>"
        "<b>Role in Decision:</b> Deep learning modules designed for granular clinical feature extraction when modular TorchScript weights are deployed: "
        "<br/>• <b>Retinal Vessel Segmentation:</b> Outputs binary probability maps [1, 1, 512, 512] for microvascular tortuosity and caliber analysis. "
        "<br/>• <b>Multi-Class Lesion Segmentation:</b> Generates 4 distinct probability channels [1, 4, 512, 512] segmenting microaneurysms, hemorrhages, hard exudates, and cotton wool spots (soft exudates). "
        "<br/>• <b>Optic Disc & Landmark Localization:</b> Computes optic nerve head mask [1, 1, 512, 512] and normalized coordinate vectors [x_disc, y_disc, x_fovea, y_fovea] for macular edema proximity calculation."
    )
    story.append(Paragraph(m6_text, body_style))
    story.append(Spacer(1, 2 * mm))

    # Model 7
    story.append(Paragraph("Model 7: Safety, Provenance & Numerical Contract Engine", h2_style))
    m7_text = (
        "<b>File:</b> <code>services/ml/safety.py</code> | <b>Paradigm:</b> Defensive Numerical Verification & Provenance Cryptography<br/>"
        "<b>Role in Decision:</b> Ensures model outputs comply with medical software safety invariants before any clinical inference is returned: "
        "<br/>• Rejects non-finite values (NaN, infinity), zero-sized arrays, or mismatched tensor dimensions. "
        "<br/>• Validates probability bounds (all p ∈ [0, 1]) and strict probability conservation (∑ pᵢ = 1.0 ± 1e-6). "
        "<br/>• Verifies model weight integrity via SHA-256 cryptographic hashes against sidecar metadata (<code>.meta.json</code>) to eliminate configuration drift."
    )
    story.append(Paragraph(m7_text, body_style))
    story.append(Spacer(1, 5 * mm))

    # ── SUMMARY COMPARISON TABLE ──
    story.append(PageBreak())
    story.append(Paragraph("4. Comparative Matrix of All Decision Models", h1_style))
    
    matrix_data = [
        [Paragraph("Module", table_header), Paragraph("Paradigm", table_header), Paragraph("Input Data", table_header), Paragraph("Decision Thresholds / Logic", table_header), Paragraph("Output & Action", table_header)],
        
        [Paragraph("<b>Image Quality Control (QC)</b>", table_text),
         Paragraph("Classical CV (Laplacian, Hough, HSV)", table_text),
         Paragraph("Raw Retinal Photo (Bytes)", table_text),
         Paragraph("Blur ≥ 10.0<br/>Brightness 40-220<br/>Retina circle ≥ 20%", table_text),
         Paragraph("Pass to AI or Reject with re-take instructions", table_text)],
         
        [Paragraph("<b>DR Severity Classifier</b>", table_text),
         Paragraph("Deep CNN (EfficientNet-B4)", table_text),
         Paragraph("380×380 Preprocessed RGB Tensor", table_text),
         Paragraph("Softmax argmax logit over 5 classes (0 to 4)", table_text),
         Paragraph("Grade (0-4), Confidence, Referability Flag", table_text)],

        [Paragraph("<b>Explainability (Grad-CAM)</b>", table_text),
         Paragraph("Gradient Activation Mapping", table_text),
         Paragraph("Backbone final feature map", table_text),
         Paragraph("Top 18% quantile activation contour", table_text),
         Paragraph("Transparent visual attention overlay PNG", table_text)],

        [Paragraph("<b>Clinical Triage Model</b>", table_text),
         Paragraph("Clinical Rule Engine", table_text),
         Paragraph("Grade & Confidence score", table_text),
         Paragraph("Grade ≥ 3 OR Confidence < 0.60", table_text),
         Paragraph("Flags case as URGENT; prioritizes doctor queue", table_text)],

        [Paragraph("<b>Doctor Routing Engine</b>", table_text),
         Paragraph("Haversine + Queue Balancing", table_text),
         Paragraph("PHC & Doctor Lat/Lon, Pending Queues", table_text),
         Paragraph("Min km distance subject to Queue < 10 cases", table_text),
         Paragraph("Assigns case to nearest available specialist", table_text)],

        [Paragraph("<b>Clinician HITL Review</b>", table_text),
         Paragraph("Expert Clinical Authority", table_text),
         Paragraph("Fundus Photo, Heatmap, AI Grade, History", table_text),
         Paragraph("Ophthalmologist examination & diagnosis", table_text),
         Paragraph("Final Grade, Notes, Reviewed or Referred Status", table_text)],

        [Paragraph("<b>Safety & Contracts</b>", table_text),
         Paragraph("Cryptographic & Numerical Bounds", table_text),
         Paragraph("Weights file, Logits, Probabilities", table_text),
         Paragraph("SHA-256 match, ∑p=1, No NaNs, finite bounds", table_text),
         Paragraph("Guarantees mathematical integrity or halts", table_text)],
    ]

    t_matrix = Table(matrix_data, colWidths=[30 * mm, 30 * mm, 32 * mm, 42 * mm, 40 * mm])
    t_matrix.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), TEAL_PRIMARY),
        ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -1), 0.5, LINE_COLOR),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, BG_LIGHT]),
    ]))
    story.append(t_matrix)
    story.append(Spacer(1, 6 * mm))

    # ── CLINICAL WORKFLOW LIFECYCLE ──
    story.append(Paragraph("5. End-to-End Decision Lifecycle (Patient Walkthrough)", h1_style))
    flow_steps = (
        "<b>Step 1 — Capture & Consent at PHC:</b> Rural health worker photographs patient's fundus and logs age, village, and diabetes duration. Explicit informed consent is mandatory.<br/>"
        "<b>Step 2 — Quality Gatekeeping:</b> Model 1 evaluates blur, illumination, and retinal boundary in milliseconds. If bad, immediate retake prompt prevents ungradable tele-referrals.<br/>"
        "<b>Step 3 — Neural Network Staging:</b> Model 2 processes the image via EfficientNet-B4, emitting class probabilities and Grad-CAM explanation.<br/>"
        "<b>Step 4 — Triage Stratification:</b> Model 3 evaluates if the case requires emergency intervention (severe lesions or ambiguous confidence).<br/>"
        "<b>Step 5 — Geospatial Assignment:</b> Model 4 matches the case to the closest district ophthalmologist who has queue capacity.<br/>"
        "<b>Step 6 — Specialist Validation:</b> The assigned doctor reviews the case in their dedicated portal, confirms or corrects the grade, and prescribes follow-up or tertiary referral.<br/>"
        "<b>Step 7 — Tamper-Evident Report Generation:</b> System compiles an in-memory medical PDF with verified image evidence, Grad-CAM overlay, and doctor sign-off for the patient."
    )
    story.append(Paragraph(flow_steps, body_style))
    story.append(Spacer(1, 4 * mm))

    # ── ETHICAL SAFEGUARDS & GOVERNANCE ──
    story.append(Paragraph("6. Clinical Governance, Privacy & Ethical Safeguards", h1_style))
    gov_text = (
        "• <b>Mandatory Human Review:</b> The AI model explicitly reports <code>calibrated: false</code> and includes a clear disclaimer that AI grades are screening aids, not independent medical diagnoses.<br/>"
        "• <b>Immutable Audit Logging:</b> Every decision step (image upload, AI prediction, quality score, triage flag, doctor assignment, doctor override) is recorded in the MongoDB <code>case_events</code> ledger.<br/>"
        "• <b>Zero Cloud Leakage & Privacy:</b> All machine learning inference, Grad-CAM generation, and geospatial routing execute entirely locally on private infrastructure without exporting patient imagery to third-party commercial APIs.<br/>"
        "• <b>Role-Based Access Control (RBAC):</b> Server-side JWT authentication with cryptographic bcrypt password hashing enforces strict role segregation between health workers and doctors."
    )
    story.append(Paragraph(gov_text, body_style))

    # Build document
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated: {output_path}")

if __name__ == "__main__":
    out_dir = Path("e:/PROJECTS/SIH2/docs")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = str(out_dir / "Netra_Screen_Models_and_Decision_System_Guide.pdf")
    create_pdf(target)
