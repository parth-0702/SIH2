"""
pdf_report.py — ReportLab demonstration case report.
Supports in-memory image bytes from GridFS and streaming PDF generation.
No clinical performance is claimed.
"""
import io
from pathlib import Path
from html import escape
from typing import Optional, Union
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from config import (
    GRADE_LABELS,
    BLUR_THRESHOLD,
    BRIGHTNESS_MIN,
    BRIGHTNESS_MAX,
    RETINA_CIRCLE_MIN_RATIO,
)


def build_pdf(
    case: dict,
    output_target: Union[str, io.BytesIO],
    photo_bytes: Optional[bytes] = None,
    heatmap_bytes: Optional[bytes] = None,
) -> Union[str, io.BytesIO]:
    is_trained_output = case.get('model_mode') == 'trained'
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            'Notice',
            parent=styles['Normal'],
            textColor=colors.HexColor('#8a2500'),
            backColor=colors.HexColor('#fff1df'),
            borderPadding=8,
            spaceAfter=12,
        )
    )

    def p(value, style='Normal'):
        return Paragraph(escape(str(value if value is not None else 'Not recorded')), styles[style])

    story = [p('Netra-Screen', 'Title'), p('Screening workflow report', 'Heading2')]
    if is_trained_output:
        story.append(p(
            f'AI SCREENING OUTPUT: model {case.get("model_version", "version unavailable")}. '
            'The Grad-CAM shows image regions that influenced the model; it is not lesion segmentation, clinical proof, or a diagnosis. Doctor review is required.',
            'Notice',
        ))
    else:
        story.append(p('LEGACY PLACEHOLDER MODEL: AI grades and confidence are dummy values. The heatmap is an illustration, not Grad-CAM or disease evidence.', 'Notice'))

    if case.get('simulated'):
        story.append(p('SIMULATED CASE: fictitious patient and random outputs. No image was acquired or quality-checked.', 'Notice'))

    rows = [
        ('Case ID', case.get('id')),
        ('Patient', case.get('patient_name')),
        ('Mobile', case.get('patient_mobile')),
        ('Place', case.get('patient_place')),
        ('Age', case.get('patient_age')),
        ('Diabetes duration (years)', case.get('diabetes_duration')),
        ('Submitted (UTC)', case.get('submitted_at')),
        ('Consent recorded (UTC)', case.get('consent_at')),
        ('Status', case.get('status')),
        ('Assigned doctor', case.get('doctor_name')),
    ]
    table = Table([[p(k), p(v)] for k, v in rows], colWidths=[52 * mm, 122 * mm])
    table.setStyle(
        TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.white, colors.HexColor('#edf3f7')]),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ])
    )
    story.extend([table, Spacer(1, 5 * mm), p('AI screening output' if is_trained_output else 'Placeholder output', 'Heading2')])

    grade = case.get('ai_grade')
    confidence = case.get('ai_confidence')
    grade_prefix = 'AI grade' if is_trained_output else 'Dummy grade'
    confidence_prefix = 'Model confidence' if is_trained_output else 'Dummy confidence'
    story.append(p(f'{grade_prefix}: {grade} - {GRADE_LABELS.get(grade, "Unknown")}'))
    story.append(p(f'{confidence_prefix}: {confidence:.1%}' if confidence is not None else f'{confidence_prefix}: not recorded'))
    urgency_suffix = ' (screening rule; doctor review required)' if is_trained_output else ' (configured rule applied to placeholder values)'
    story.append(p('Urgent flag: ' + ('Yes' if case.get('urgent') else 'No') + urgency_suffix))

    if not case.get('simulated'):
        cells = []
        # Photo
        if photo_bytes:
            img = Image(io.BytesIO(photo_bytes))
            scale = min(70 * mm / img.imageWidth, 58 * mm / img.imageHeight)
            img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
            cells.append([img, p('Submitted photo')])
        elif case.get('image_path') and Path(case['image_path']).is_file():
            img = Image(case['image_path'])
            scale = min(70 * mm / img.imageWidth, 58 * mm / img.imageHeight)
            img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
            cells.append([img, p('Submitted photo')])
        else:
            cells.append([p('Submitted photo: unavailable')])

        # Heatmap
        if heatmap_bytes:
            img = Image(io.BytesIO(heatmap_bytes))
            scale = min(70 * mm / img.imageWidth, 58 * mm / img.imageHeight)
            img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
            cells.append([img, p('Grad-CAM model-attention map' if is_trained_output else 'Illustrative placeholder heatmap')])
        elif case.get('heatmap_path') and Path(case['heatmap_path']).is_file():
            img = Image(case['heatmap_path'])
            scale = min(70 * mm / img.imageWidth, 58 * mm / img.imageHeight)
            img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
            cells.append([img, p('Grad-CAM model-attention map' if is_trained_output else 'Illustrative placeholder heatmap')])
        else:
            cells.append([p(('Grad-CAM' if is_trained_output else 'Illustrative placeholder heatmap') + ': unavailable')])

        images_table = Table([cells], colWidths=[87 * mm, 87 * mm])
        images_table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP')]))
        story.extend([Spacer(1, 4 * mm), images_table])

        story.append(p('Image quality heuristics (not clinical validation)', 'Heading2'))
        values = [
            ('Blur score', case.get('qc_blur'), lambda x: x >= BLUR_THRESHOLD),
            ('Mean brightness', case.get('qc_brightness'), lambda x: BRIGHTNESS_MIN <= x <= BRIGHTNESS_MAX),
            ('Circular field ratio', case.get('qc_circle'), lambda x: x >= RETINA_CIRCLE_MIN_RATIO),
        ]
        for label, value, passed in values:
            passed_text = 'Not measured' if value is None else ('Pass' if passed(value) else 'Fail')
            story.append(p(f'{label}: {value} - {passed_text} (current configuration)'))
        if case.get('qc_message'):
            story.append(p(case.get('qc_message')))

    story.extend([
        p('Routing reason', 'Heading2'),
        p(case.get('routing_note')),
        p('Doctor decision', 'Heading2'),
    ])

    doctor_grade = case.get('doctor_grade')
    story.append(
        p('No doctor grade recorded' if doctor_grade is None else f'Doctor grade: {doctor_grade} - {GRADE_LABELS.get(doctor_grade, "Unknown")}')
    )
    for label, key in [('Doctor note', 'doctor_note'), ('Referral note', 'referral_note')]:
        if case.get(key):
            story.extend([p(label, 'Heading3'), p(case[key])])

    story.extend([
        Spacer(1, 5 * mm),
        p('Screening support tool. Not a diagnosis. The doctor makes the final decision. Clinical validation status must be verified before patient-care use.', 'Notice'),
    ])

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont('Helvetica', 8)
        canvas.drawString(18 * mm, 10 * mm, 'SCREENING SUPPORT - Not a diagnosis; doctor review required')
        canvas.drawRightString(192 * mm, 10 * mm, f'Page {doc.page}')
        canvas.restoreState()

    doc = SimpleDocTemplate(
        output_target,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=14 * mm,
        bottomMargin=20 * mm,
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)

    if isinstance(output_target, io.BytesIO):
        output_target.seek(0)

    return output_target
