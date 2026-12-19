"""Polished Netra-Screen case report generated entirely in memory.

The report separates model screening output from the doctor's decision and
never presents Grad-CAM attention as lesion segmentation or diagnosis.
"""
import datetime
import io
from html import escape
from pathlib import Path
from typing import Optional, Union

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Circle, Drawing, Path
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import BLUR_THRESHOLD, BRIGHTNESS_MAX, BRIGHTNESS_MIN, GRADE_LABELS, RETINA_CIRCLE_MIN_RATIO

INK = colors.HexColor('#17323A')
MUTED = colors.HexColor('#607983')
TEAL = colors.HexColor('#2F8176')
TEAL_DARK = colors.HexColor('#1E6058')
MINT = colors.HexColor('#EAF4F1')
LINE = colors.HexColor('#D5E3E1')
PANEL = colors.HexColor('#F5F8F8')
GRADE_COLORS = {
    0: colors.HexColor('#2F7D68'), 1: colors.HexColor('#927226'),
    2: colors.HexColor('#A5652A'), 3: colors.HexColor('#A34452'),
    4: colors.HexColor('#8B2940'),
}


def build_referral_slip(case, buffer):
    styles = getSampleStyleSheet()
    referral = case.get("referral") or {}
    distance = referral.get("distance_km")
    facility = referral.get("facility") or "Location unavailable. Ask the referring doctor to confirm a destination."
    fields = [
        ("Patient screening ID", case.get("screening_patient_id") or "Not recorded"),
        ("Case", case["id"]),
        ("Eye care facility", ", ".join(filter(None, [facility, referral.get("area")]))),
        ("Distance from patient locality", f"{distance:.1f} km by straight line" if distance is not None else "Unavailable"),
        ("Referring doctor", case.get("doctor_name") or "Not recorded"),
        ("Review date", (case.get("reviewed_at") or "")[:10] or "Not recorded"),
        ("Doctor's grade", GRADE_LABELS.get(case.get("doctor_grade"), "Not recorded")),
        ("Referral instructions", case.get("referral_note") or "Contact the reviewing doctor"),
    ]
    story = [Paragraph("Netra-Screen eye care referral", styles["Title"])]
    for label, value in fields:
        story.append(Paragraph(f"<b>{escape(label)}</b><br/>{escape(str(value))}", styles["BodyText"]))
        story.append(Spacer(1, 8))
    if referral.get("osm"):
        story.append(Paragraph("Nearest listed eye hospital. Confirm services and availability before travel.", styles["BodyText"]))
        story.append(Paragraph(f'<a href="https://www.openstreetmap.org/{escape(referral["osm"])}">View hospital map</a>'
                               ' | © OpenStreetMap contributors, www.openstreetmap.org/copyright', styles["BodyText"]))
    SimpleDocTemplate(buffer, pagesize=A4, title="Netra-Screen eye care referral").build(story)
    buffer.seek(0)


def _brand_symbol(size=16 * mm) -> Drawing:
    """Vector reproduction of public/brand/netra-symbol.svg."""
    drawing = Drawing(size, size)
    scale = size / 64
    upper = Path()
    upper.moveTo(6 * scale, 32 * scale)
    upper.curveTo(13 * scale, 21 * scale, 22 * scale, 15 * scale, 32 * scale, 15 * scale)
    upper.curveTo(40 * scale, 15 * scale, 47 * scale, 18 * scale, 53 * scale, 25 * scale)
    upper.strokeColor = colors.HexColor('#62B7A4')
    upper.strokeWidth = 4.5 * scale
    upper.fillColor = None
    upper.strokeLineCap = 1
    lower = Path()
    lower.moveTo(58 * scale, 32 * scale)
    lower.curveTo(51 * scale, 43 * scale, 42 * scale, 49 * scale, 32 * scale, 49 * scale)
    lower.curveTo(24 * scale, 49 * scale, 17 * scale, 46 * scale, 11 * scale, 39 * scale)
    lower.strokeColor = colors.HexColor('#358D82')
    lower.strokeWidth = 4.5 * scale
    lower.fillColor = None
    lower.strokeLineCap = 1
    drawing.add(upper)
    drawing.add(lower)
    drawing.add(Circle(32 * scale, 32 * scale, 10.5 * scale, fillColor=None,
                       strokeColor=colors.HexColor('#62B7A4'), strokeWidth=4 * scale))
    drawing.add(Circle(32 * scale, 32 * scale, 6 * scale, fillColor=colors.HexColor('#358D82'), strokeColor=None))
    drawing.add(Circle(35 * scale, 29 * scale, 2.5 * scale, fillColor=colors.HexColor('#EAF9F2'), strokeColor=None))
    drawing.add(Circle(57 * scale, 20 * scale, 3 * scale, fillColor=colors.HexColor('#62B7A4'), strokeColor=None))
    return drawing


def _draw_watermark(canvas):
    """Draw a complete low-contrast brand lockup above page content."""
    canvas.saveState()
    canvas.translate(A4[0] / 2, A4[1] / 2)
    canvas.rotate(32)
    pale = colors.HexColor('#6FA79E')
    canvas.setStrokeColor(pale)
    canvas.setFillColor(pale)
    if hasattr(canvas, 'setFillAlpha'):
        canvas.setFillAlpha(.10)
    if hasattr(canvas, 'setStrokeAlpha'):
        canvas.setStrokeAlpha(.10)
    canvas.setLineCap(1)

    size = 27 * mm
    scale = size / 64
    canvas.saveState()
    canvas.translate(-72 * mm, -11 * mm)
    canvas.scale(scale, scale)
    path = canvas.beginPath()
    path.moveTo(6, 32)
    path.curveTo(13, 21, 22, 15, 32, 15)
    path.curveTo(40, 15, 47, 18, 53, 25)
    canvas.setLineWidth(4.5)
    canvas.drawPath(path, stroke=1, fill=0)
    path = canvas.beginPath()
    path.moveTo(58, 32)
    path.curveTo(51, 43, 42, 49, 32, 49)
    path.curveTo(24, 49, 17, 46, 11, 39)
    canvas.drawPath(path, stroke=1, fill=0)
    canvas.circle(32, 32, 10.5, stroke=1, fill=0)
    canvas.circle(32, 32, 6, stroke=0, fill=1)
    canvas.circle(57, 20, 3, stroke=0, fill=1)
    canvas.restoreState()

    word_x = -37 * mm
    baseline = -2.5 * mm
    canvas.setFont('Helvetica-Bold', 37)
    canvas.drawString(word_x, baseline, 'netra')
    netra_width = canvas.stringWidth('netra', 'Helvetica-Bold', 37)
    canvas.setFont('Helvetica', 37)
    canvas.drawString(word_x + netra_width, baseline, 'screen')
    canvas.setFont('Helvetica-Bold', 8)
    canvas.drawCentredString(12 * mm, -11 * mm, 'VERIFIED RETINAL SCREENING REPORT')
    canvas.restoreState()


class _WatermarkedDocTemplate(SimpleDocTemplate):
    def afterPage(self):
        _draw_watermark(self.canv)


def _qr_code(value: str, size=21 * mm) -> Drawing:
    widget = QrCodeWidget(value)
    x1, y1, x2, y2 = widget.getBounds()
    width, height = x2 - x1, y2 - y1
    drawing = Drawing(size, size, transform=[size / width, 0, 0, size / height, 0, 0])
    drawing.add(widget)
    return drawing


def _format_timestamp(value) -> str:
    if not value:
        return 'Not recorded'
    raw = str(value).replace('Z', '+00:00')
    try:
        parsed = datetime.datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.timezone.utc)
        return parsed.astimezone(datetime.timezone.utc).strftime('%d %b %Y, %H:%M UTC')
    except ValueError:
        return str(value)


def _composite_attention(photo_bytes: bytes, heatmap_bytes: bytes) -> bytes:
    """Place the transparent Grad-CAM outline over the submitted photograph."""
    with PILImage.open(io.BytesIO(photo_bytes)) as source, PILImage.open(io.BytesIO(heatmap_bytes)) as attention:
        base = source.convert('RGBA')
        # The model contract stretches both axes to 380x380. Nearest-neighbour
        # preserves zero-alpha field boundaries when mapping that exact geometry
        # back onto the submitted image.
        overlay = attention.convert('RGBA').resize(base.size, PILImage.Resampling.NEAREST)
        rendered = PILImage.alpha_composite(base, overlay)
        output = io.BytesIO()
        rendered.convert('RGB').save(output, format='JPEG', quality=91, optimize=True)
        return output.getvalue()


def _image_flowable(raw: bytes, max_width=78 * mm, max_height=56 * mm) -> Image:
    image = Image(io.BytesIO(raw))
    scale = min(max_width / image.imageWidth, max_height / image.imageHeight)
    image.drawWidth = image.imageWidth * scale
    image.drawHeight = image.imageHeight * scale
    return image


def build_pdf(case: dict, output_target: Union[str, io.BytesIO], photo_bytes: Optional[bytes] = None,
              heatmap_bytes: Optional[bytes] = None, verify_url: Optional[str] = None,
              eye_photos: Optional[dict] = None) -> Union[str, io.BytesIO]:
    is_trained_output = case.get('model_mode') == 'trained'
    grade = case.get('ai_grade')
    grade_color = GRADE_COLORS.get(grade, MUTED)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle('Brand', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=18, leading=21, textColor=TEAL_DARK))
    styles.add(ParagraphStyle('ReportTitle', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=21, leading=25, textColor=INK, spaceAfter=2))
    styles.add(ParagraphStyle('Meta', parent=styles['Normal'], fontSize=8.5, leading=12, textColor=MUTED))
    styles.add(ParagraphStyle('Section', parent=styles['Heading2'], fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=TEAL_DARK, spaceBefore=10, spaceAfter=6))
    styles.add(ParagraphStyle('BodyTextSmall', parent=styles['Normal'], fontSize=8.5, leading=12.5, textColor=INK))
    styles.add(ParagraphStyle('SmallMuted', parent=styles['Normal'], fontSize=7.5, leading=10.5, textColor=MUTED))
    styles.add(ParagraphStyle('FieldLabel', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=7.2, leading=9, textColor=MUTED, textTransform='uppercase'))
    styles.add(ParagraphStyle('FieldValue', parent=styles['Normal'], fontSize=8.5, leading=11, textColor=INK))
    styles.add(ParagraphStyle('Notice', parent=styles['Normal'], fontSize=8, leading=11.5, textColor=colors.HexColor('#704B19')))
    styles.add(ParagraphStyle('GradeKicker', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=7.5, leading=9, textColor=MUTED, textTransform='uppercase'))
    styles.add(ParagraphStyle('GradeValue', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=25, leading=27, textColor=grade_color))
    styles.add(ParagraphStyle('GradeLabel', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=INK))
    styles.add(ParagraphStyle('Caption', parent=styles['Normal'], fontSize=7.3, leading=10, textColor=MUTED, alignment=1))
    styles.add(ParagraphStyle('BrandWhite', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=19, leading=20, textColor=colors.white))
    styles.add(ParagraphStyle('HeaderTitle', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=colors.white, alignment=2))
    styles.add(ParagraphStyle('HeaderMeta', parent=styles['Normal'], fontSize=6.7, leading=9.5, textColor=colors.HexColor('#D9F1EC'), alignment=2))
    styles.add(ParagraphStyle('QRCaption', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=5.8, leading=7, textColor=INK, alignment=1))
    styles.add(ParagraphStyle('TableHeader', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=7.2, leading=9, textColor=colors.white))

    def p(value, style='BodyTextSmall'):
        text = value if value not in (None, '') else 'Not recorded'
        return Paragraph(escape(str(text)), styles[style])

    generated = datetime.datetime.now(datetime.timezone.utc).strftime('%d %b %Y, %H:%M UTC')
    story = []
    lockup = Table([[_brand_symbol(), Paragraph('<b>netra</b><font name="Helvetica" color="#98BCB7">screen</font><br/><font size="6.8" color="#D8EDE8">AI RETINAL SCREENING</font>', styles['BrandWhite'])]], colWidths=[18 * mm, 83 * mm])
    lockup.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 3), ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 0)]))
    report_meta = [Paragraph('RETINAL SCREENING REPORT', styles['HeaderTitle']), Paragraph(f'Report ID: {str(case.get("id", ""))[:8].upper()}<br/>Generated: {generated}', styles['HeaderMeta'])]
    qr_cell = [_qr_code(verify_url) if verify_url else Spacer(1, 18 * mm), Paragraph('SCAN VERIFIED REPORT', styles['QRCaption'])]
    header = Table([[lockup, report_meta, qr_cell]], colWidths=[103 * mm, 46 * mm, 25 * mm], rowHeights=[31 * mm])
    header.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (1, 0), TEAL_DARK), ('BACKGROUND', (2, 0), (2, 0), colors.white),
        ('BOX', (0, 0), (-1, -1), .7, TEAL_DARK), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'), ('ALIGN', (2, 0), (2, 0), 'CENTER'),
        ('LEFTPADDING', (0, 0), (0, 0), 8), ('RIGHTPADDING', (1, 0), (1, 0), 8),
        ('LEFTPADDING', (2, 0), (2, 0), 2), ('RIGHTPADDING', (2, 0), (2, 0), 2),
        ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.extend([header, Spacer(1, 5 * mm)])

    status = str(case.get('status') or 'Pending')
    confidence = case.get('ai_confidence')
    confidence_text = f'{confidence:.1%}' if confidence is not None else 'Not recorded'
    grade_card = Table([
        [p('MODEL-PREDICTED SCREENING GRADE' if is_trained_output else 'PLACEHOLDER GRADE', 'GradeKicker'), p('CASE STATUS', 'FieldLabel')],
        [p(f'Grade {grade}' if grade is not None else 'Grade unavailable', 'GradeValue'), p(status, 'GradeLabel')],
        [p(GRADE_LABELS.get(grade, 'Unknown'), 'GradeLabel'), p(f'Confidence: {confidence_text}', 'SmallMuted')],
    ], colWidths=[112 * mm, 62 * mm])
    grade_card.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), PANEL), ('BOX', (0, 0), (-1, -1), .7, LINE),
        ('LINEBEFORE', (0, 0), (0, -1), 5, grade_color), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, 0), 9), ('BOTTOMPADDING', (0, -1), (-1, -1), 10),
        ('LEFTPADDING', (0, 0), (-1, -1), 12), ('RIGHTPADDING', (0, 0), (-1, -1), 12),
    ]))
    story.extend([grade_card, Spacer(1, 4 * mm)])

    if is_trained_output:
        notice = (f'AI screening output from {case.get("model_version", "model version unavailable")}. '
                  'The outlined Grad-CAM regions are generated from the predicted grade score and show model influence only. '
                  'They are not lesion boundaries, clinical proof, or a diagnosis. Independent doctor review is required.')
    else:
        notice = 'Legacy placeholder output: grade and confidence are dummy values; the heatmap is not clinical evidence.'
    if case.get('simulated'):
        notice = 'Simulated case: fictitious patient and random output. No retinal image was acquired. ' + notice
    notice_table = Table([[p(notice, 'Notice')]], colWidths=[174 * mm])
    notice_table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#FFF7E9')), ('BOX', (0, 0), (-1, -1), .6, colors.HexColor('#E7C98E')), ('LEFTPADDING', (0, 0), (-1, -1), 10), ('RIGHTPADDING', (0, 0), (-1, -1), 10), ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8)]))
    story.extend([notice_table, p('Patient and case details', 'Section')])

    details = [
        ('Patient', case.get('patient_name'), 'Mobile', case.get('patient_mobile')),
        ('Age', case.get('patient_age'), 'Place', case.get('patient_place')),
        ('Diabetes duration', f'{case.get("diabetes_duration")} years' if case.get('diabetes_duration') not in (None, '') else 'Not recorded', 'Consent', _format_timestamp(case.get('consent_at'))),
        ('Submitted', _format_timestamp(case.get('submitted_at')), 'Assigned doctor', case.get('doctor_name')),
    ]
    detail_rows = [[p(ll, 'FieldLabel'), p(lv, 'FieldValue'), p(rl, 'FieldLabel'), p(rv, 'FieldValue')] for ll, lv, rl, rv in details]
    detail_table = Table(detail_rows, colWidths=[29 * mm, 58 * mm, 29 * mm, 58 * mm])
    detail_table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('GRID', (0, 0), (-1, -1), .45, LINE), ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.white, PANEL]), ('LEFTPADDING', (0, 0), (-1, -1), 7), ('RIGHTPADDING', (0, 0), (-1, -1), 7), ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 7)]))
    story.append(detail_table)

    if case.get("eyes"):
        panels = []
        for side in ("right", "left"):
            eye = case["eyes"].get(side)
            if not eye:
                continue
            panel = [p(side.title() + " eye" + (" (OD)" if side == "right" else " (OS)"), "FieldValue")]
            photo = (eye_photos or {}).get(side)
            if photo:
                panel.append(_image_flowable(photo))
            final = (case.get("eye_grades") or {}).get(side, "Pending")
            panel.append(p(f"AI grade {eye['ai_grade']} | Doctor grade: {final}", "FieldValue"))
            panel.append(p(f"{eye['image_variant'].title()} image, QC passed" +
                           (" (priority)" if eye.get("urgent") else ""), "SmallMuted"))
            panel.append(p(f"Model score {eye['ai_confidence']:.1%}", "SmallMuted"))
            if eye.get("uncertainty", {}).get("flagged"):
                panel.append(p("Uncertain prediction. Use the doctor's assessment.", "FieldValue"))
            panels.append(panel)
        pair = Table([panels], colWidths=[87 * mm] * len(panels), hAlign="LEFT")
        pair.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(KeepTogether([p("Eye assessments", "Section"), pair]))
        if case.get("missing_eye_reason"):
            story.append(p("Single-eye capture. " + case["missing_eye_reason"], "SmallMuted"))
        story.append(p("The summary uses the highest grade for each assessment. "
                       "The model details below describe the " + case["primary_eye"] + " eye.", "SmallMuted"))
    if case.get("uncertain_eyes"):
        story.append(p("Model uncertainty flagged for " + ", ".join(case["uncertain_eyes"]) +
                       ". This review flag alone does not establish severity.", "FieldValue"))
    if case.get("calibration"):
        story.append(p("IDRiD temperature scaling. Raw model score " +
                       f"{case['raw_confidence']:.1%}.", "SmallMuted"))
    story.append(p('AI retinal screening panel', 'Section'))
    screening_rows = [[p('TEST / CHECK', 'TableHeader'), p('RESULT', 'TableHeader'), p('INTERPRETATION', 'TableHeader'), p('REFERENCE', 'TableHeader')]]
    screening_rows.extend([
        [p('Diabetic retinopathy grade'), p(f'Grade {grade}' if grade is not None else 'Unavailable', 'FieldValue'), p(GRADE_LABELS.get(grade, 'Unknown'), 'FieldValue'), p('Grade 0-4', 'SmallMuted')],
        [p('Model confidence'), p(confidence_text, 'FieldValue'), p('Model score', 'SmallMuted'), p('Not a disease probability', 'SmallMuted')],
        [p('Focus quality'), p(f'{case.get("qc_blur"):.1f}' if case.get('qc_blur') is not None else 'Not measured', 'FieldValue'), p('Pass' if case.get('qc_blur') is not None and case.get('qc_blur') >= BLUR_THRESHOLD else 'Review', 'FieldValue'), p(f'>= {BLUR_THRESHOLD:.0f}', 'SmallMuted')],
        [p('Mean brightness'), p(f'{case.get("qc_brightness"):.1f}' if case.get('qc_brightness') is not None else 'Not measured', 'FieldValue'), p('Pass' if case.get('qc_brightness') is not None and BRIGHTNESS_MIN <= case.get('qc_brightness') <= BRIGHTNESS_MAX else 'Review', 'FieldValue'), p(f'{BRIGHTNESS_MIN:.0f}-{BRIGHTNESS_MAX:.0f}', 'SmallMuted')],
        [p('Retinal field coverage'), p(f'{case.get("qc_circle"):.1%}' if case.get('qc_circle') is not None else 'Not measured', 'FieldValue'), p('Pass' if case.get('qc_circle') is not None and case.get('qc_circle') >= RETINA_CIRCLE_MIN_RATIO else 'Review', 'FieldValue'), p(f'>= {RETINA_CIRCLE_MIN_RATIO:.0%}', 'SmallMuted')],
        [p('Clinical review'), p(status, 'FieldValue'), p('Doctor grade recorded' if case.get('doctor_grade') is not None else 'Awaiting doctor decision', 'FieldValue'), p('Required', 'SmallMuted')],
    ])
    screening_table = Table(screening_rows, colWidths=[55 * mm, 31 * mm, 58 * mm, 30 * mm], repeatRows=1)
    screening_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), TEAL_DARK), ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), .45, LINE), ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, PANEL]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6), ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(screening_table)

    if not case.get('simulated'):
        image_cells = []
        if photo_bytes:
            photo_caption = ('Enhanced derivative selected for inference; original preserved separately'
                             if case.get('image_enhanced') else 'Original retinal photograph selected for inference')
            image_cells.append([_image_flowable(photo_bytes), Spacer(1, 2 * mm), p(photo_caption, 'Caption')])
        elif case.get('image_path') and Path(case['image_path']).is_file():
            photo_bytes = Path(case['image_path']).read_bytes()
            image_cells.append([_image_flowable(photo_bytes), Spacer(1, 2 * mm), p('Submitted retinal photograph', 'Caption')])
        else:
            image_cells.append([Spacer(1, 35 * mm), p('Submitted photograph unavailable', 'Caption')])
        if photo_bytes and heatmap_bytes and is_trained_output:
            combined = _composite_attention(photo_bytes, heatmap_bytes)
            if case.get('explanation_type') == 'retina_bounded_gradcam_v2':
                attention_caption = 'Grad-CAM relative influence: magenta = highest, amber = high, cyan = supporting. Not lesion boundaries or disease severity.'
            else:
                attention_caption = 'Outlined Grad-CAM attention - predicted-grade influence, not lesion boundaries'
            image_cells.append([_image_flowable(combined), Spacer(1, 2 * mm), p(attention_caption, 'Caption')])
        elif heatmap_bytes:
            image_cells.append([_image_flowable(heatmap_bytes), Spacer(1, 2 * mm), p('Attention image (source photograph unavailable for composite)', 'Caption')])
        else:
            image_cells.append([Spacer(1, 35 * mm), p('Grad-CAM attention unavailable', 'Caption')])
        images_table = Table([image_cells], colWidths=[87 * mm, 87 * mm])
        images_table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('BOX', (0, 0), (-1, -1), .5, LINE), ('INNERGRID', (0, 0), (-1, -1), .5, LINE), ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 7)]))
        story.append(KeepTogether([p('Retinal image and model attention', 'Section'), images_table]))

        quality_values = [
            ('Focus score', case.get('qc_blur'), lambda x: x >= BLUR_THRESHOLD, lambda x: f'{x:.1f}'),
            ('Mean brightness', case.get('qc_brightness'), lambda x: BRIGHTNESS_MIN <= x <= BRIGHTNESS_MAX, lambda x: f'{x:.1f}'),
            ('Retinal field ratio', case.get('qc_circle'), lambda x: x >= RETINA_CIRCLE_MIN_RATIO, lambda x: f'{x:.1%}'),
        ]
        quality_rows = [[p('QUALITY HEURISTIC', 'FieldLabel'), p('MEASURED VALUE', 'FieldLabel'), p('CONFIGURED CHECK', 'FieldLabel')]]
        for label, value, passed, formatter in quality_values:
            result = 'Not measured' if value is None else ('Pass' if passed(value) else 'Fail')
            quality_rows.append([p(label), p(formatter(value) if value is not None else 'Not measured'), p(result)])
        quality = Table(quality_rows, colWidths=[74 * mm, 50 * mm, 50 * mm], repeatRows=1)
        quality.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), MINT), ('GRID', (0, 0), (-1, -1), .45, LINE), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('LEFTPADDING', (0, 0), (-1, -1), 7), ('RIGHTPADDING', (0, 0), (-1, -1), 7), ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]))
        quality_section = [p('Image quality checks', 'Section'), quality]
        if case.get('qc_message'):
            quality_section.extend([Spacer(1, 2 * mm), p(case.get('qc_message'), 'SmallMuted')])
        if case.get('image_enhanced'):
            quality_section.extend([Spacer(1, 2 * mm), p(
                f'Enhancement: {case.get("enhancement_version", "version unavailable")}. '
                'The immutable original was retained. Enhancement is an unvalidated viewing aid and does not prove preservation of clinical findings.',
                'Notice')])
        story.append(KeepTogether(quality_section))

    story.append(p('Routing and clinical review', 'Section'))
    doctor_grade = case.get('doctor_grade')
    doctor_value = 'Not yet recorded' if doctor_grade is None else f'Grade {doctor_grade} - {GRADE_LABELS.get(doctor_grade, "Unknown")}'
    route_review = [
        [p('ROUTING REASON', 'FieldLabel'), p(case.get('routing_note'), 'FieldValue')],
        [p('URGENT FLAG', 'FieldLabel'), p(('Yes' if case.get('urgent') else 'No') + ' - screening workflow flag; doctor assessment required', 'FieldValue')],
        [p('DOCTOR GRADE', 'FieldLabel'), p(doctor_value, 'FieldValue')],
        [p('DOCTOR NOTE', 'FieldLabel'), p(case.get('doctor_note') or 'Not yet recorded', 'FieldValue')],
        [p('REFERRAL NOTE', 'FieldLabel'), p(case.get('referral_note') or 'Not applicable / not recorded', 'FieldValue')],
    ]
    review_table = Table(route_review, colWidths=[38 * mm, 136 * mm])
    review_table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('GRID', (0, 0), (-1, -1), .45, LINE), ('ROWBACKGROUNDS', (0, 0), (-1, -1), [PANEL, colors.white]), ('LEFTPADDING', (0, 0), (-1, -1), 8), ('RIGHTPADDING', (0, 0), (-1, -1), 8), ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 7)]))
    story.append(review_table)

    final_notice = Table([[p('Screening support only. This report is not a diagnosis. The assigned doctor makes the final clinical decision.', 'Notice')]], colWidths=[174 * mm])
    final_notice.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#FFF7E9')), ('BOX', (0, 0), (-1, -1), .6, colors.HexColor('#E7C98E')), ('LEFTPADDING', (0, 0), (-1, -1), 10), ('RIGHTPADDING', (0, 0), (-1, -1), 10), ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8)]))
    story.extend([Spacer(1, 5 * mm), final_notice])

    def decorate_page(canvas, doc):
        canvas.saveState()
        canvas.setTitle(f'Netra-Screen report - {case.get("id", "case")}')
        canvas.setStrokeColor(LINE)
        canvas.line(18 * mm, 15 * mm, 192 * mm, 15 * mm)
        canvas.setFont('Helvetica', 6.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, 'NETRA-SCREEN  |  NOT A DIAGNOSIS')
        if verify_url:
            canvas.drawCentredString(112 * mm, 10 * mm, 'Scan QR for the interactive verified report')
        canvas.drawRightString(192 * mm, 10 * mm, f'Page {doc.page}')
        canvas.restoreState()

    doc = _WatermarkedDocTemplate(output_target, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                                  topMargin=14 * mm, bottomMargin=20 * mm,
                                  title=f'Netra-Screen report - {case.get("id", "case")}', author='Netra-Screen')
    doc.build(story, onFirstPage=decorate_page, onLaterPages=decorate_page)
    if isinstance(output_target, io.BytesIO):
        output_target.seek(0)
    return output_target
