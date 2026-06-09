"""PDF compliance report generator for Complyr.

Reads the audit log (JSONL) and generates a formatted PDF report with:
- Executive summary
- Findings by severity (CRITICAL, HIGH, MEDIUM)
- Remediation actions taken
- Timeline of all events
- Compliance status summary

Uses reportlab for PDF generation.
"""

import json
import os
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)


def generate_audit_report() -> dict[str, Any]:
    """Generate a PDF compliance report from the audit log.

    Reads complyr/audit.jsonl (or the path from AUDIT_LOG_PATH env var),
    builds a structured report, and writes it to complyr/reports/ with a
    timestamped filename.

    Returns:
        dict with:
            report_filename (str): The filename of the generated report.
            report_path (str): Full filesystem path to the PDF.
            page_count (int): Number of pages in the report.
            finding_count (int): Number of PII findings logged.
            action_count (int): Number of remediation actions logged.
            generated_at (str): ISO timestamp of generation.
    """
    home = Path(os.environ.get("COMPLYR_HOME", os.getcwd()))
    audit_path = Path(os.environ.get("AUDIT_LOG_PATH", home / "audit.jsonl"))
    reports_dir = home / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc)
    filename = f"compliance-report-{ts.strftime('%Y%m%d-%H%M%S')}.pdf"
    filepath = reports_dir / filename

    # Read audit log
    entries = _read_audit_log(audit_path)

    # Build PDF
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        str(filepath),
        pagesize=letter,
        title="Complyr Compliance Report",
        author="Complyr Agent",
        subject="MongoDB Data Compliance Audit",
    )

    styles = _build_styles()
    story = _build_story(entries, styles, ts)

    doc.build(story)
    page_count = _count_pages(filepath)

    # Count by type
    findings = [e for e in entries if e.get("finding_type")]
    actions = [e for e in entries if e.get("action") in ("apply_field_encryption",)]

    return {
        "report_filename": filename,
        "report_path": str(filepath),
        "page_count": page_count,
        "finding_count": len(findings),
        "action_count": len(actions),
        "generated_at": ts.isoformat(),
    }


def _read_audit_log(path: Path) -> list[dict]:
    """Read and parse the JSONL audit log."""
    if not path.exists():
        return []
    entries = []
    with path.open() as f:
        for line in f:
            if stripped := line.strip():
                try:
                    entries.append(json.loads(stripped))
                except json.JSONDecodeError:
                    pass
    return entries


def _build_styles():
    """Build reportlab styles for the report."""
    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        "Title_Comp",
        parent=styles["Title"],
        fontSize=24,
        leading=30,
        spaceAfter=6,
        textColor=colors.HexColor("#1a1a2e"),
    ))
    styles.add(ParagraphStyle(
        "Subtitle",
        parent=styles["Normal"],
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#666666"),
        spaceAfter=20,
    ))
    styles.add(ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading1"],
        fontSize=16,
        leading=20,
        spaceAfter=12,
        spaceBefore=20,
        textColor=colors.HexColor("#1a1a2e"),
    ))
    styles.add(ParagraphStyle(
        "SeverityCritical",
        parent=styles["Normal"],
        textColor=colors.HexColor("#cc0000"),
        fontSize=10,
    ))
    styles.add(ParagraphStyle(
        "SeverityHigh",
        parent=styles["Normal"],
        textColor=colors.HexColor("#e68a00"),
        fontSize=10,
    ))
    styles.add(ParagraphStyle(
        "SeverityMedium",
        parent=styles["Normal"],
        textColor=colors.HexColor("#0066cc"),
        fontSize=10,
    ))
    return styles


def _build_story(
    entries: list[dict],
    styles,
    generated_at: datetime,
) -> list:
    """Build the PDF story (list of flowables)."""
    story = []

    # Title page
    story.append(Spacer(1, 1.5 * inch))
    story.append(Paragraph("Complyr", styles["Title_Comp"]))
    story.append(Paragraph("Automated Compliance Report", styles["Subtitle"]))
    story.append(Spacer(1, 0.3 * inch))
    story.append(Paragraph(
        f"Generated: {generated_at.strftime('%B %d, %Y at %H:%M UTC')}",
        styles["Normal"],
    ))
    story.append(Paragraph(
        f"Audit entries: {len(entries)}",
        styles["Normal"],
    ))
    story.append(PageBreak())

    # Executive summary
    story.append(Paragraph("Executive Summary", styles["SectionHeader"]))
    findings = [e for e in entries if e.get("action") == "scan"]
    encrypts = [e for e in entries if e.get("action") == "apply_field_encryption"]
    raw_reads = [e for e in entries if e.get("action") == "raw_read"]
    reports = [e for e in entries if e.get("action") == "generate_report"]

    summary_data = [
        ["Metric", "Count"],
        ["Scans performed", str(len(findings))],
        ["Raw document reads", str(len(raw_reads))],
        ["Fields encrypted", str(len(encrypts))],
        ["Reports generated", str(len(reports))],
        ["Total audit entries", str(len(entries))],
    ]
    summary_table = Table(summary_data, colWidths=[2.5 * inch, 1.5 * inch])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 0.2 * inch))

    # Findings detail
    findings_detail = [e for e in entries if e.get("finding_type")]
    if findings_detail:
        story.append(Paragraph("Findings Detail", styles["SectionHeader"]))
        for entry in findings_detail:
            severity = entry.get("severity", "MEDIUM")
            sev_style = {
                "CRITICAL": styles["SeverityCritical"],
                "HIGH": styles["SeverityHigh"],
                "MEDIUM": styles["SeverityMedium"],
            }.get(severity, styles["Normal"])

            text = (
                f'<b>{entry.get("finding_type", "Unknown")}</b> '
                f'in <i>{entry.get("target", "unknown")}</i> '
                f'({entry.get("doc_count", 1)} docs)'
            )
            story.append(Paragraph(text, sev_style))
            story.append(Paragraph(
                f'Severity: {severity} | '
                f'Regulation: {entry.get("regulation", "N/A")}',
                styles["Normal"],
            ))
            story.append(Spacer(1, 0.1 * inch))

    # Remediation actions
    encrypts_detail = [e for e in entries if e.get("action") == "apply_field_encryption"]
    if encrypts_detail:
        story.append(Paragraph("Remediation Actions", styles["SectionHeader"]))
        for entry in encrypts_detail:
            story.append(Paragraph(
                f'Encrypted <b>{entry.get("target", "unknown")}</b> '
                f'({entry.get("affected_count", 0)} documents) '
                f'using {entry.get("algorithm", "unknown")}',
                styles["Normal"],
            ))
            story.append(Spacer(1, 0.1 * inch))

    # Timeline
    if entries:
        story.append(Paragraph("Timeline", styles["SectionHeader"]))
        timeline_data = [["Timestamp", "Action", "Target"]]
        for entry in entries[-50:]:  # last 50 entries
            ts = entry.get("ts", "")[0:19].replace("T", " ")
            action = entry.get("action", "?")
            target = entry.get("target", "") or entry.get("finding_type", "")
            if len(target) > 40:
                target = target[:37] + "..."
            timeline_data.append([ts, action, target])

        timeline_table = Table(timeline_data, colWidths=[1.8 * inch, 1.5 * inch, 2.7 * inch])
        timeline_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
        ]))
        story.append(timeline_table)

    story.append(Spacer(1, 0.5 * inch))
    story.append(Paragraph(
        "<i>This report was generated automatically by Complyr.</i>",
        styles["Normal"],
    ))

    return story


def _count_pages(filepath: Path) -> int:
    """Count pages in a PDF by counting page objects."""
    try:
        with open(filepath, "rb") as f:
            content = f.read()
            return content.count(b"/Type /Page") - content.count(b"/Type /Pages")
    except Exception:
        return 0
