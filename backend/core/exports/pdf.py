import io
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from core.models import ExportRecord

INK = colors.HexColor("#172126")
MUTED = colors.HexColor("#5E6A6F")
TEAL = colors.HexColor("#087F73")
TEAL_DARK = colors.HexColor("#075E57")
TEAL_PALE = colors.HexColor("#E8F5F2")
AMBER_PALE = colors.HexColor("#FFF4DB")
GRAY_PALE = colors.HexColor("#F2F5F4")
LINE = colors.HexColor("#D5DEDB")
WHITE = colors.white

REPORT_TITLES = {
    ExportRecord.Type.OPPORTUNITY_SUMMARY: "Opportunity Summary",
    ExportRecord.Type.AI_ANALYSIS: "AI Analysis Report",
    ExportRecord.Type.ACQUISITION_SUMMARY: "Acquisition Summary",
    ExportRecord.Type.APPROVED_FINANCIAL_SCENARIO: (
        "Approved Financial Scenario"
    ),
    ExportRecord.Type.PROJECT_STATUS: "Project Status Report",
}

MONEY_FIELDS = {
    "asking_price",
    "land_cost",
    "hard_cost_per_unit",
    "infrastructure_cost",
    "other_project_costs",
    "monthly_rent_per_unit",
    "loan_amount",
    "sale_price_per_unit",
    "total_project_cost",
    "gross_annual_rent",
    "effective_gross_income",
    "noi",
    "stabilized_value",
    "annual_debt_service",
    "projected_profit",
    "gross_sell_out",
    "net_sell_out",
}
PERCENT_FIELDS = {
    "soft_cost_percentage",
    "vacancy_rate",
    "operating_expense_percentage",
    "cap_rate",
    "interest_rate",
    "selling_cost_percentage",
    "margin",
    "return_on_cost",
    "ltv",
    "ltc",
}

_FONTS_REGISTERED = False


def _register_fonts():
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    fonts_directory = Path(reportlab.__file__).resolve().parent / "fonts"
    regular = fonts_directory / "Vera.ttf"
    bold = fonts_directory / "VeraBd.ttf"
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("BuildSightSans", str(regular)))
        pdfmetrics.registerFont(TTFont("BuildSightSans-Bold", str(bold)))
        pdfmetrics.registerFontFamily(
            "BuildSightSans",
            normal="BuildSightSans",
            bold="BuildSightSans-Bold",
            italic="BuildSightSans",
            boldItalic="BuildSightSans-Bold",
        )
    _FONTS_REGISTERED = True


def _font(bold=False):
    _register_fonts()
    name = "BuildSightSans-Bold" if bold else "BuildSightSans"
    return name if name in pdfmetrics.getRegisteredFontNames() else (
        "Helvetica-Bold" if bold else "Helvetica"
    )


def _text(value, fallback="Not recorded"):
    if value is None or value == "":
        return fallback
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _safe(value, fallback="Not recorded"):
    return escape(_text(value, fallback=fallback))


def _label(value):
    acronyms = {"ai", "apn", "csv", "dscr", "ltc", "ltv", "noi", "pdf"}
    words = str(value or "").replace("_", " ").strip().split()
    return " ".join(
        word.upper() if word.lower() in acronyms else word.title()
        for word in words
    )


def _format_value(field, value):
    if value is None or value == "":
        return "Not recorded"
    text = str(value)
    if field in MONEY_FIELDS:
        try:
            return f"${Decimal(text):,.2f}"
        except (InvalidOperation, TypeError, ValueError):
            return text
    if field in PERCENT_FIELDS:
        return f"{text}%"
    if field == "dscr":
        return f"{text}x"
    return text


def _format_timestamp(snapshot, value):
    if not value:
        return "Not recorded"
    try:
        parsed = (
            value
            if isinstance(value, datetime)
            else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        )
        timezone_name = snapshot.get("organization", {}).get(
            "timezone",
            "UTC",
        )
        localized = parsed.astimezone(ZoneInfo(timezone_name))
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        return _text(value)
    clock = localized.strftime("%I:%M %p %Z").lstrip("0")
    return f"{localized:%b} {localized.day}, {localized.year}, {clock}"


def _styles():
    sample = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "Title",
            parent=sample["Title"],
            fontName=_font(True),
            fontSize=23,
            leading=28,
            textColor=INK,
            alignment=TA_LEFT,
            spaceAfter=8,
        ),
        "eyebrow": ParagraphStyle(
            "Eyebrow",
            parent=sample["Normal"],
            fontName=_font(True),
            fontSize=8,
            leading=10,
            textColor=TEAL,
            spaceAfter=5,
        ),
        "h2": ParagraphStyle(
            "Section",
            parent=sample["Heading2"],
            fontName=_font(True),
            fontSize=13,
            leading=17,
            textColor=INK,
            spaceBefore=13,
            spaceAfter=7,
        ),
        "h3": ParagraphStyle(
            "Subsection",
            parent=sample["Heading3"],
            fontName=_font(True),
            fontSize=10,
            leading=13,
            textColor=TEAL_DARK,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=sample["BodyText"],
            fontName=_font(),
            fontSize=8.8,
            leading=13,
            textColor=INK,
            spaceAfter=5,
        ),
        "small": ParagraphStyle(
            "Small",
            parent=sample["BodyText"],
            fontName=_font(),
            fontSize=7.2,
            leading=10,
            textColor=MUTED,
        ),
        "table": ParagraphStyle(
            "TableCell",
            parent=sample["BodyText"],
            fontName=_font(),
            fontSize=7.4,
            leading=10,
            textColor=INK,
        ),
        "table_bold": ParagraphStyle(
            "TableCellBold",
            parent=sample["BodyText"],
            fontName=_font(True),
            fontSize=7.4,
            leading=10,
            textColor=INK,
        ),
        "right": ParagraphStyle(
            "Right",
            parent=sample["BodyText"],
            fontName=_font(),
            fontSize=7.4,
            leading=10,
            alignment=TA_RIGHT,
            textColor=INK,
        ),
    }


def _paragraph(value, style, *, fallback="Not recorded"):
    return Paragraph(_safe(value, fallback=fallback), style)


def _key_value_table(rows, styles, *, widths=None):
    body = [
        [
            _paragraph(label, styles["table_bold"]),
            _paragraph(value, styles["table"]),
        ]
        for label, value in rows
    ]
    table = Table(body, colWidths=widths or [1.75 * inch, 5.25 * inch])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (0, -1), GRAY_PALE),
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _list_flowables(title, values, styles):
    flowables = [Paragraph(_safe(title), styles["h3"])]
    if not values:
        flowables.append(
            Paragraph("Not recorded", styles["body"])
        )
        return flowables
    if isinstance(values, dict):
        values = [
            f"{_label(key)}: {_text(value)}"
            for key, value in values.items()
        ]
    elif not isinstance(values, list):
        values = [values]
    for value in values:
        if isinstance(value, dict):
            value = "; ".join(
                f"{_label(key)}: {_text(item)}"
                for key, item in value.items()
            )
        flowables.append(
            Paragraph(f"&#8226; {_safe(value)}", styles["body"])
        )
    return flowables


def _document_header(snapshot, report_type, styles):
    opportunity = snapshot["opportunity"]
    organization = snapshot["organization"]
    return [
        Paragraph("BUILDSIGHT AI / CLIENT REPORT", styles["eyebrow"]),
        Paragraph(REPORT_TITLES[report_type], styles["title"]),
        Paragraph(
            (
                f"<b>{_safe(opportunity['name'])}</b> "
                f"({_safe(opportunity['code'])})"
            ),
            styles["body"],
        ),
        Spacer(1, 5),
        _key_value_table(
            [
                ("Organization", organization["name"]),
                (
                    "Generated as of",
                    _format_timestamp(snapshot, snapshot["generated_at"]),
                ),
                ("Workflow position", opportunity["current_stage_label"]),
                ("Opportunity status", _label(opportunity["status"])),
                ("Report version", snapshot["report_version"]),
            ],
            styles,
        ),
        Spacer(1, 10),
        Paragraph("Value classification", styles["h2"]),
        Table(
            [
                [
                    _paragraph("PROJECTED", styles["table_bold"]),
                    _paragraph(
                        "Current planning assumptions; not an approval or result.",
                        styles["table"],
                    ),
                ],
                [
                    _paragraph(
                        "APPROVED PROJECTED",
                        styles["table_bold"],
                    ),
                    _paragraph(
                        "Projected values from the current Owner-approved "
                        "financial scenario.",
                        styles["table"],
                    ),
                ],
                [
                    _paragraph("REALIZED", styles["table_bold"]),
                    _paragraph(
                        "Not recorded in the Paid Beta unless explicitly stated.",
                        styles["table"],
                    ),
                ],
            ],
            colWidths=[1.65 * inch, 5.35 * inch],
            style=TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, 0), (0, 0), TEAL_PALE),
                    ("BACKGROUND", (0, 1), (0, 1), AMBER_PALE),
                    ("BACKGROUND", (0, 2), (0, 2), GRAY_PALE),
                    ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                    ("INNERGRID", (0, 0), (-1, -1), 0.35, LINE),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            ),
        ),
    ]


def _parcel_section(snapshot, styles):
    parcel = snapshot["parcel"]
    address = ", ".join(
        part
        for part in [
            parcel.get("address_line1"),
            parcel.get("address_line2"),
            parcel.get("city"),
            parcel.get("state"),
            parcel.get("postal_code"),
        ]
        if part
    )
    return [
        Paragraph("Parcel", styles["h2"]),
        _key_value_table(
            [
                ("Parcel name", parcel.get("name")),
                ("Address", address),
                ("County / jurisdiction", parcel.get("county")),
                ("APN", parcel.get("parcel_number")),
                ("Lot size (acres)", parcel.get("lot_size_acres")),
                ("PROJECTED asking price", _format_value(
                    "asking_price", parcel.get("asking_price")
                )),
                ("Zoning code (unverified)", parcel.get("zoning_code")),
                ("Notes", parcel.get("notes")),
            ],
            styles,
        ),
    ]


def _financial_summary(snapshot, styles, *, full=False):
    scenario = snapshot.get("selected_financial_scenario")
    effective = snapshot.get("finance_approval_effective", False)
    if not scenario:
        return [
            Paragraph("Financial scenario", styles["h2"]),
            Paragraph(
                "No selected financial scenario was recorded at report time.",
                styles["body"],
            ),
            Paragraph(
                "<b>REALIZED:</b> Costs, revenue, and profit are not recorded "
                "in the Paid Beta.",
                styles["body"],
            ),
        ]

    basis = "APPROVED PROJECTED" if effective else "PROJECTED"
    rows = [
        ("Value basis", basis),
        ("Scenario", f"{scenario['name']} v{scenario['version']}"),
        ("Strategy", _label(scenario["strategy"])),
        ("Scenario status", _label(scenario["status"])),
        ("Formula version", scenario["formula_version"]),
    ]
    output_fields = scenario.get("outputs", {})
    for field in (
        "total_project_cost",
        "projected_profit",
        "margin",
        "return_on_cost",
        "stabilized_value",
        "noi",
        "dscr",
        "net_sell_out",
    ):
        if output_fields.get(field) is not None:
            rows.append(
                (
                    f"{basis} {_label(field)}",
                    _format_value(field, output_fields[field]),
                )
            )
    summary = [
        Paragraph("Financial scenario", styles["h2"]),
        _key_value_table(rows, styles),
    ]
    flowables = summary if full else [KeepTogether(summary)]
    if full:
        input_rows = [
            (
                f"PROJECTED assumption - {_label(field)}",
                _format_value(field, value),
            )
            for field, value in scenario.get("inputs", {}).items()
            if value is not None
        ]
        output_rows = [
            (
                f"{basis} - {_label(field)}",
                _format_value(field, value),
            )
            for field, value in scenario.get("outputs", {}).items()
            if value is not None
        ]
        flowables.extend(
            [
                Paragraph("Assumptions", styles["h3"]),
                _key_value_table(input_rows, styles),
                Paragraph("Calculated outputs", styles["h3"]),
                _key_value_table(output_rows, styles),
            ]
        )
    flowables.extend(
        [
            Spacer(1, 6),
            Paragraph(
                "<b>REALIZED:</b> Actual costs, revenue, and profit are not "
                "recorded in the Paid Beta.",
                styles["body"],
            ),
        ]
    )
    return flowables


def _opportunity_summary(snapshot, styles):
    opportunity = snapshot["opportunity"]
    return [
        Paragraph("Opportunity details", styles["h2"]),
        _key_value_table(
            [
                ("Description", opportunity.get("description")),
                ("Owner", opportunity.get("owner")),
                (
                    "Assigned team",
                    ", ".join(opportunity.get("assigned_members", []))
                    or "Not assigned",
                ),
                ("Target date", opportunity.get("target_date")),
                (
                    "Created",
                    _format_timestamp(snapshot, opportunity.get("created_at")),
                ),
                (
                    "Last updated",
                    _format_timestamp(snapshot, opportunity.get("updated_at")),
                ),
            ],
            styles,
        ),
        *_parcel_section(snapshot, styles),
        *_financial_summary(snapshot, styles),
    ]


def _ai_analysis(snapshot, styles):
    analysis = snapshot.get("selected_ai_analysis")
    flowables = [Paragraph("Analysis record", styles["h2"])]
    if not analysis:
        flowables.append(
            Paragraph(
                "No selected completed AI analysis was recorded at report time.",
                styles["body"],
            )
        )
    else:
        result = analysis.get("result") or {}
        flowables.extend(
            [
                _key_value_table(
                    [
                        ("Version", analysis.get("version")),
                        ("Provider", analysis.get("provider")),
                        ("Model", analysis.get("model_name")),
                        ("Prompt version", analysis.get("prompt_version")),
                        ("Schema version", analysis.get("schema_version")),
                        ("Review status", _label(
                            analysis.get("review_status")
                        )),
                        ("Verdict", _label(result.get("verdict"))),
                        ("Estimated yield", result.get("estimated_yield")),
                    ],
                    styles,
                ),
                Paragraph("Executive summary", styles["h2"]),
                Paragraph(
                    _safe(result.get("executive_summary")),
                    styles["body"],
                ),
            ]
        )
        for title, field in (
            ("Assumptions", "assumptions"),
            ("Unknown information", "unknown_information"),
            ("Market considerations", "market_considerations"),
            ("Risks", "risks"),
            ("Mitigations", "mitigations"),
            ("Recommended next actions", "recommended_next_actions"),
        ):
            flowables.extend(
                _list_flowables(title, result.get(field), styles)
            )
    flowables.extend(
        [
            Spacer(1, 8),
            Table(
                [
                    [
                        Paragraph(
                            "<b>Independent verification required</b><br/>"
                            "Zoning, title, market, legal, and regulatory "
                            "information has not been independently verified. "
                            "Human review and qualified professional advice are "
                            "required before relying on this report.",
                            styles["body"],
                        )
                    ]
                ],
                colWidths=[7 * inch],
                style=TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), AMBER_PALE),
                        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#D59A21")),
                        ("LEFTPADDING", (0, 0), (-1, -1), 9),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                        ("TOPPADDING", (0, 0), (-1, -1), 8),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ]
                ),
            )
        ]
    )
    return flowables


def _acquisition_summary(snapshot, styles):
    stage = next(
        (
            item
            for item in snapshot.get("stages", [])
            if item.get("sequence") == 3
        ),
        None,
    ) or {}
    acquisition = snapshot.get("acquisition")
    if not acquisition:
        return [
            *_parcel_section(snapshot, styles),
            Paragraph("Acquisition workflow", styles["h2"]),
            _key_value_table(
                [
                    ("Stage status", _label(stage.get("status"))),
                    (
                        "Reached",
                        _format_timestamp(snapshot, stage.get("reached_at")),
                    ),
                    (
                        "Completed",
                        _format_timestamp(snapshot, stage.get("completed_at")),
                    ),
                    ("Acquisition record", "Not created"),
                ],
                styles,
            ),
            Spacer(1, 7),
            Paragraph(
                "No acquisition workspace was recorded as of this report. "
                "Human review is required; this report is not professional advice.",
                styles["body"],
            ),
        ]
    terms = acquisition.get("deal_terms", {})
    dates = acquisition.get("critical_dates", {})
    contacts = acquisition.get("contacts", [])
    checklist = acquisition.get("checklist", [])
    gates = acquisition.get("gates", [])
    policy = acquisition.get("preclosing_finance_policy", {})
    contact_values = [
        (
            f"{contact.get('role_label')}: "
            f"{contact.get('name') or 'Not recorded'}"
            + (
                f" — {contact.get('company')}"
                if contact.get("company")
                else ""
            )
            + (
                f" — {contact.get('email')}"
                if contact.get("email")
                else ""
            )
        )
        for contact in contacts
    ]
    checklist_values = [
        f"{item.get('label')}: {_label(item.get('status'))}"
        + (f" — {item.get('notes')}" if item.get("notes") else "")
        for item in checklist
    ]
    gate_values = [
        f"{gate.get('label')}: {_label(gate.get('effective_state'))}"
        + (
            f" by {gate.get('decided_by')}"
            if gate.get("decided_by")
            else ""
        )
        for gate in gates
    ]
    return [
        *_parcel_section(snapshot, styles),
        Paragraph("Acquisition workflow", styles["h2"]),
        _key_value_table(
            [
                ("Stage status", _label(stage.get("status"))),
                ("Acquisition status", acquisition.get("status_label")),
                ("Internal owner", acquisition.get("internal_owner")),
                (
                    "Pre-closing finance policy",
                    (
                        f"Approved by {policy.get('approved_by')}"
                        if policy.get("enabled")
                        else "Not approved"
                    ),
                ),
            ],
            styles,
        ),
        Paragraph("Deal terms", styles["h2"]),
        _key_value_table(
            [
                (
                    "Initial offer",
                    _format_value("land_cost", terms.get("initial_offer_amount")),
                ),
                (
                    "Accepted purchase price",
                    _format_value(
                        "land_cost",
                        terms.get("accepted_purchase_price"),
                    ),
                ),
                (
                    "Earnest-money deposit",
                    _format_value(
                        "land_cost",
                        terms.get("earnest_money_deposit"),
                    ),
                ),
                (
                    "Option / extension fees",
                    _format_value(
                        "land_cost",
                        terms.get("option_extension_fees"),
                    ),
                ),
                ("Financing contingency", terms.get("financing_contingency")),
                ("Inspection contingency", terms.get("inspection_contingency")),
                (
                    "Entitlement contingency",
                    terms.get("entitlement_contingency"),
                ),
                ("Special terms", terms.get("special_terms")),
                ("Notes", terms.get("notes")),
            ],
            styles,
        ),
        Paragraph("Critical dates", styles["h2"]),
        _key_value_table(
            [
                (_label(field), value)
                for field, value in dates.items()
            ],
            styles,
        ),
        *_list_flowables("Transaction contacts", contact_values, styles),
        *_list_flowables("Due-diligence checklist", checklist_values, styles),
        *_list_flowables("Acquisition gates", gate_values, styles),
        Spacer(1, 7),
        Paragraph(
            "<b>REALIZED:</b> Accepted purchase price and actual closing date "
            "are shown only when recorded in the acquisition workspace. Title, "
            "diligence, legal, engineering, environmental, appraisal, lending, "
            "and investment conclusions require professional verification.",
            styles["body"],
        ),
    ]


def _project_status(snapshot, styles):
    stage_rows = [
        [
            _paragraph(str(stage["sequence"]), styles["table"]),
            _paragraph(stage["name"], styles["table_bold"]),
            _paragraph(_label(stage["status"]), styles["table"]),
            _paragraph(
                _label((stage.get("approval") or {}).get("effective_state")),
                styles["table"],
            ),
            _paragraph(
                _format_timestamp(snapshot, stage.get("completed_at")),
                styles["table"],
            ),
        ]
        for stage in snapshot.get("stages", [])
    ]
    stage_table = LongTable(
        [
            [
                _paragraph("#", styles["table_bold"]),
                _paragraph("Stage", styles["table_bold"]),
                _paragraph("Status", styles["table_bold"]),
                _paragraph("Approval", styles["table_bold"]),
                _paragraph("Completed", styles["table_bold"]),
            ],
            *stage_rows,
        ],
        colWidths=[
            0.3 * inch,
            2.15 * inch,
            1.05 * inch,
            1.1 * inch,
            2.4 * inch,
        ],
        repeatRows=1,
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), TEAL_PALE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        ),
    )
    task_summary = snapshot.get("tasks", {})
    document_summary = snapshot.get("documents", {})
    delivery_indicators = KeepTogether(
        [
            Paragraph("Delivery indicators", styles["h2"]),
            _key_value_table(
                [
                    ("Open tasks", task_summary.get("open")),
                    ("Overdue tasks", task_summary.get("overdue")),
                    ("Completed tasks", task_summary.get("completed")),
                    ("Clean documents", document_summary.get("clean")),
                    (
                        "Documents awaiting scan",
                        document_summary.get("pending"),
                    ),
                    (
                        "Blocked document scans",
                        document_summary.get("blocked"),
                    ),
                    (
                        "Selected AI review",
                        _label(
                            (
                                snapshot.get("selected_ai_analysis") or {}
                            ).get("review_status")
                        ),
                    ),
                ],
                styles,
            ),
        ]
    )
    return [
        Paragraph("Nine-stage workflow", styles["h2"]),
        stage_table,
        delivery_indicators,
        *_financial_summary(snapshot, styles),
    ]


def _page_decoration(canvas, document, snapshot, title):
    canvas.saveState()
    width, height = letter
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(0.65 * inch, height - 0.48 * inch, width - 0.65 * inch, height - 0.48 * inch)
    canvas.setFont(_font(True), 8)
    canvas.setFillColor(TEAL_DARK)
    canvas.drawString(0.65 * inch, height - 0.34 * inch, "BUILDSIGHT AI")
    canvas.setFont(_font(), 7)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(
        width - 0.65 * inch,
        height - 0.34 * inch,
        title,
    )
    canvas.line(0.65 * inch, 0.47 * inch, width - 0.65 * inch, 0.47 * inch)
    canvas.drawString(
        0.65 * inch,
        0.3 * inch,
        f"Confidential - {snapshot['organization']['name']}",
    )
    canvas.drawRightString(
        width - 0.65 * inch,
        0.3 * inch,
        f"Page {document.page}",
    )
    canvas.restoreState()


def render_pdf_report(report_type, snapshot):
    if report_type not in REPORT_TITLES:
        raise ValueError("Unsupported PDF report type.")
    styles = _styles()
    output = io.BytesIO()
    title = REPORT_TITLES[report_type]
    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.68 * inch,
        bottomMargin=0.65 * inch,
        title=title,
        author="BuildSight AI",
        subject=f"{title} for {snapshot['opportunity']['name']}",
        pageCompression=0,
    )
    story = _document_header(snapshot, report_type, styles)
    if report_type == ExportRecord.Type.OPPORTUNITY_SUMMARY:
        story.extend(_opportunity_summary(snapshot, styles))
    elif report_type == ExportRecord.Type.AI_ANALYSIS:
        story.extend(_ai_analysis(snapshot, styles))
    elif report_type == ExportRecord.Type.ACQUISITION_SUMMARY:
        story.extend(_acquisition_summary(snapshot, styles))
    elif report_type == ExportRecord.Type.APPROVED_FINANCIAL_SCENARIO:
        story.extend(_financial_summary(snapshot, styles, full=True))
    elif report_type == ExportRecord.Type.PROJECT_STATUS:
        story.extend(_project_status(snapshot, styles))
    if report_type != ExportRecord.Type.ACQUISITION_SUMMARY:
        story.extend(
            [
                Spacer(1, 4),
                Paragraph(
                    "Prepared from saved BuildSight AI records. Human review is "
                    "required; this report is not professional advice.",
                    styles["small"],
                ),
            ]
        )
    decorate = lambda canvas, doc: _page_decoration(  # noqa: E731
        canvas,
        doc,
        snapshot,
        title,
    )
    document.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return output.getvalue()
