"""
Modernized Institutional PDF, Formatted Multi-Sheet Excel, and Clean CSV Report Engine.

Primary PDF renderer: WeasyPrint + Jinja2 HTML/CSS
Fallback PDF renderer: ReportLab (clean institutional layout if WeasyPrint fails)
Excel renderer: openpyxl (Sheet 1: Summary, Sheet 2: Report Data)
CSV renderer: UTF-8 with BOM (utf-8-sig) for seamless Excel opening
"""
from __future__ import annotations

import csv
import html as _html
import io
import logging
import math
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

# Brand palette — subtle institutional violet matching NexLab design tokens
VIOLET_PRIMARY = '#7c3aed'
VIOLET_DARK = '#5b21b6'
VIOLET_TINT = '#f5f3ff'
VIOLET_BORDER = '#ddd6fe'
SLATE_900 = '#0f172a'
SLATE_700 = '#334155'
SLATE_500 = '#64748b'
SLATE_200 = '#e2e8f0'
SLATE_100 = '#f1f5f9'
SLATE_50 = '#f8fafc'

_NUMERIC_RE = re.compile(r'^-?\d+(?:\.\d+)?$')
_PERCENT_RE = re.compile(r'^-?\d+(?:\.\d+)?%$')


def _now_utc_label() -> str:
    return datetime.utcnow().strftime('%d %B %Y, %H:%M UTC')


def parse_numeric_cell(val: Any) -> Any:
    """Convert numeric strings cleanly into int/float so Excel formulas work."""
    if val is None or isinstance(val, bool):
        return '' if val is None else ('Yes' if val else 'No')
    if isinstance(val, (int, float)):
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return ''
        return val
    s = str(val).strip()
    if s == '' or s == '—' or s == '-':
        return ''
    if _NUMERIC_RE.match(s):
        try:
            if '.' in s:
                return float(s)
            return int(s)
        except ValueError:
            return s
    return s


def _extract_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return None
        return float(val)
    s = str(val).strip()
    if not s or s in ('—', '-'):
        return None
    if _PERCENT_RE.match(s):
        s = s[:-1].strip()
    if _NUMERIC_RE.match(s):
        try:
            return float(s)
        except ValueError:
            return None
    return None


def _is_score_header(h: str) -> bool:
    hl = (h or '').lower()
    if any(skip in hl for skip in ('id', 'roll', 'phone', 'year', 'attempts', 'count', 'total', 'enrolled', 'allocated', 'points earned', 'graded', 'time', 'exp #', 'experiment')):
        if not any(keep in hl for keep in ('avg', 'average', 'score', 'grade', 'pct', '%', 'attainment', 'completion', 'mastery', 'confidence')):
            return False
    return any(tok in hl for tok in ('avg', 'average', 'final score', 'final grade', 'score (%)', 'grade (%)', 'mastery', 'completion (%)', 'attainment', 'percent of graded'))


def compute_kpis_from_rows(headers: Sequence[str], rows: Sequence[Sequence[Any]], pass_threshold: float = 40.0) -> List[Dict[str, str]]:
    """Compute real KPI summary strip metrics strictly from actual data rows."""
    kpis: List[Dict[str, str]] = [
        {'label': 'Total Records', 'value': str(len(rows)), 'tone': 'default'},
    ]
    if not headers or not rows:
        return kpis

    # Find the primary score/percentage column for Average / Pass % / Highest / Lowest
    score_col_idx = None
    priority_terms = (
        'final score (%)', 'average grade (%)', 'avg grade (%)', 'avg final grade (%)',
        'percent of graded marks (%)', 'overall score', 'attainment (%)', 'mastery avg (%)',
        'viva score', 'completion (%)',
    )
    lower_headers = [str(h or '').strip().lower() for h in headers]
    for term in priority_terms:
        for i, lh in enumerate(lower_headers):
            if term in lh:
                score_col_idx = i
                break
        if score_col_idx is not None:
            break
    if score_col_idx is None:
        for i, lh in enumerate(lower_headers):
            if _is_score_header(lh):
                score_col_idx = i
                break

    if score_col_idx is not None:
        vals: List[float] = []
        for row in rows:
            if score_col_idx < len(row):
                num = _extract_float(row[score_col_idx])
                if num is not None:
                    vals.append(num)
        if vals:
            avg_val = sum(vals) / len(vals)
            pass_count = sum(1 for v in vals if v >= pass_threshold)
            pass_pct = (pass_count / len(vals)) * 100.0
            col_name = str(headers[score_col_idx])
            suffix = '%' if ('%' in col_name or 'pct' in col_name.lower() or 'grade' in col_name.lower() or 'score' in col_name.lower() or 'attainment' in col_name.lower() or 'completion' in col_name.lower()) else ''
            kpis.append({'label': 'Average Score', 'value': f'{avg_val:.1f}{suffix}', 'tone': 'primary'})
            kpis.append({'label': f'Pass Rate (≥{int(pass_threshold)})', 'value': f'{pass_pct:.1f}%', 'tone': 'success'})
            kpis.append({'label': 'Highest', 'value': f'{max(vals):.1f}{suffix}', 'tone': 'default'})
            kpis.append({'label': 'Lowest', 'value': f'{min(vals):.1f}{suffix}', 'tone': 'warning' if min(vals) < pass_threshold else 'default'})

    return kpis


def _normalize_metadata(metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    m = dict(metadata or {})
    return {
        'institution_name': m.get('institution_name') or 'Institution',
        'institution_code': m.get('institution_code') or '',
        'department': m.get('department') or '',
        'academic_year': m.get('academic_year') or '',
        'batch': m.get('batch') or '',
        'section': m.get('section') or '',
        'subject_name': m.get('subject_name') or '',
        'subject_code': m.get('subject_code') or '',
        'instructor_name': m.get('instructor_name') or '',
        'report_id': m.get('report_id') or '',
        'report_type': m.get('report_type') or '',
        'generated_at': m.get('generated_at') or _now_utc_label(),
        'include_header': bool(m.get('include_header', True)),
        'include_signature': bool(m.get('include_signature', True)),
        'pass_threshold': float(m.get('pass_threshold', 40.0) or 40.0),
    }


def _meta_items(meta: Dict[str, Any]) -> List[Tuple[str, str]]:
    items: List[Tuple[str, str]] = []
    if meta.get('academic_year'):
        items.append(('Academic Year', str(meta['academic_year'])))
    if meta.get('department'):
        items.append(('Department', str(meta['department'])))
    if meta.get('batch'):
        items.append(('Batch', str(meta['batch'])))
    if meta.get('section'):
        items.append(('Section', str(meta['section'])))
    subj = ''
    if meta.get('subject_name') and meta.get('subject_code'):
        subj = f"{meta['subject_name']} ({meta['subject_code']})"
    elif meta.get('subject_name') or meta.get('subject_code'):
        subj = str(meta.get('subject_name') or meta.get('subject_code'))
    if subj:
        items.append(('Subject', subj))
    if meta.get('instructor_name'):
        items.append(('Instructor', str(meta['instructor_name'])))
    if meta.get('report_id'):
        items.append(('Report ID', str(meta['report_id'])))
    return items


# ══════════════════════════════════════════════════════════════════════════════
# Jinja2 HTML Templates for WeasyPrint
# ══════════════════════════════════════════════════════════════════════════════

_INSTITUTIONAL_PDF_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{{ title }}</title>
<style>
  @page {
    size: A4 {{ orientation }};
    margin: 14mm 12mm 16mm 12mm;
    @bottom-left {
      content: "{{ footer_left }}";
      font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif;
      font-size: 7.5pt;
      color: #64748b;
    }
    @bottom-right {
      content: "Page " counter(page) " of " counter(pages);
      font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif;
      font-size: 7.5pt;
      color: #64748b;
    }
  }
  * { box-sizing: border-box; }
  body {
    font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif;
    font-size: 8.5pt;
    color: #0f172a;
    margin: 0;
    padding: 0;
    line-height: 1.38;
  }
  .letterhead {
    border-top: 4px solid #7c3aed;
    padding: 10px 0 10px 0;
    border-bottom: 1.5px solid #e2e8f0;
    margin-bottom: 12px;
  }
  .lh-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
  }
  .inst-name {
    font-size: 13pt;
    font-weight: 700;
    color: #0f172a;
    letter-spacing: -0.01em;
    margin: 0;
  }
  .inst-code {
    display: inline-block;
    margin-left: 6px;
    padding: 1px 6px;
    background: #f5f3ff;
    color: #5b21b6;
    border: 1px solid #ddd6fe;
    border-radius: 3px;
    font-size: 7.5pt;
    font-weight: 700;
    vertical-align: middle;
  }
  .badge {
    display: inline-block;
    background: #5b21b6;
    color: #ffffff;
    font-size: 7pt;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    padding: 3px 8px;
    border-radius: 3px;
    white-space: nowrap;
  }
  .report-title {
    font-size: 15pt;
    font-weight: 700;
    color: #5b21b6;
    margin: 6px 0 2px 0;
  }
  .report-sub {
    font-size: 8pt;
    color: #64748b;
    margin: 0;
  }
  .meta-grid {
    display: table;
    width: 100%;
    border-collapse: collapse;
    margin-top: 8px;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 4px;
  }
  .meta-row { display: table-row; }
  .meta-cell {
    display: table-cell;
    padding: 5px 8px;
    font-size: 7.6pt;
    border-right: 1px solid #e2e8f0;
    vertical-align: top;
  }
  .meta-cell:last-child { border-right: none; }
  .meta-label {
    color: #64748b;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    font-size: 6.4pt;
    font-weight: 700;
    display: block;
    margin-bottom: 1px;
  }
  .meta-val { color: #0f172a; font-weight: 600; }

  .kpi-strip {
    display: table;
    width: 100%;
    table-layout: fixed;
    border-spacing: 6px 0;
    margin: 0 -6px 12px -6px;
  }
  .kpi-card {
    display: table-cell;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-left: 3px solid #7c3aed;
    border-radius: 4px;
    padding: 7px 10px;
    vertical-align: top;
  }
  .kpi-card.success { border-left-color: #059669; }
  .kpi-card.warning { border-left-color: #d97706; }
  .kpi-label {
    font-size: 6.8pt;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #64748b;
    font-weight: 700;
    margin-bottom: 2px;
  }
  .kpi-value {
    font-size: 13pt;
    font-weight: 700;
    color: #0f172a;
    font-variant-numeric: tabular-nums;
  }

  table.data-table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 4px;
    font-size: {{ font_size }}pt;
    table-layout: auto;
  }
  table.data-table thead { display: table-header-group; }
  table.data-table tr { break-inside: avoid; page-break-inside: avoid; }
  table.data-table th {
    background: #5b21b6;
    color: #ffffff;
    font-weight: 700;
    text-align: left;
    padding: 6px 6px;
    border: 0.5px solid #4c1d95;
    font-size: {{ header_font_size }}pt;
    line-height: 1.25;
  }
  table.data-table td {
    padding: 4.5px 6px;
    border: 0.5px solid #cbd5e1;
    color: #1e293b;
    vertical-align: top;
    word-wrap: break-word;
    overflow-wrap: break-word;
  }
  table.data-table tbody tr:nth-child(even) td {
    background: #f5f3ff;
  }
  td.num, th.num {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .empty-note {
    padding: 20px;
    text-align: center;
    color: #64748b;
    border: 1px dashed #cbd5e1;
    background: #f8fafc;
    border-radius: 4px;
    margin: 10px 0;
  }

  .section-heading {
    font-size: 9.5pt;
    font-weight: 700;
    color: #5b21b6;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    border-bottom: 1px solid #ddd6fe;
    padding-bottom: 3px;
    margin: 14px 0 6px 0;
  }

  .sig-block {
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid #e2e8f0;
    break-inside: avoid;
    page-break-inside: avoid;
  }
  .sig-title {
    font-size: 7.2pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #64748b;
    margin-bottom: 24px;
  }
  .sig-grid {
    display: table;
    width: 100%;
    table-layout: fixed;
  }
  .sig-col {
    display: table-cell;
    width: 33.3%;
    padding-right: 18px;
    vertical-align: bottom;
  }
  .sig-line {
    border-top: 1px solid #334155;
    padding-top: 4px;
    font-size: 7.8pt;
    font-weight: 700;
    color: #0f172a;
  }
  .sig-sub {
    font-size: 7pt;
    color: #64748b;
    margin-top: 1px;
  }
</style>
</head>
<body>
  {% if meta.include_header %}
  <div class="letterhead">
    <div class="lh-top">
      <div>
        <div class="inst-name">
          {{ meta.institution_name }}
          {% if meta.institution_code %}<span class="inst-code">{{ meta.institution_code }}</span>{% endif %}
        </div>
        <div class="report-title">{{ title }}</div>
        <p class="report-sub">
          {% if subtitle %}{{ subtitle }} · {% endif %}Generated {{ meta.generated_at }}
        </p>
      </div>
      <div><span class="badge">{{ category_badge }}</span></div>
    </div>

    {% if meta_items %}
    <div class="meta-grid">
      <div class="meta-row">
        {% for label, value in meta_items[:4] %}
        <div class="meta-cell">
          <span class="meta-label">{{ label }}</span>
          <span class="meta-val">{{ value }}</span>
        </div>
        {% endfor %}
      </div>
      {% if meta_items|length > 4 %}
      <div class="meta-row" style="border-top:1px solid #e2e8f0;">
        {% for label, value in meta_items[4:] %}
        <div class="meta-cell">
          <span class="meta-label">{{ label }}</span>
          <span class="meta-val">{{ value }}</span>
        </div>
        {% endfor %}
      </div>
      {% endif %}
    </div>
    {% endif %}
  </div>
  {% else %}
  <div style="margin-bottom:10px;">
    <div class="report-title">{{ title }}</div>
    <p class="report-sub">Generated {{ meta.generated_at }}</p>
  </div>
  {% endif %}

  {% if kpis %}
  <div class="kpi-strip">
    {% for kpi in kpis %}
    <div class="kpi-card {{ kpi.tone or 'default' }}">
      <div class="kpi-label">{{ kpi.label }}</div>
      <div class="kpi-value">{{ kpi.value }}</div>
    </div>
    {% endfor %}
  </div>
  {% endif %}

  {% if headers and rows %}
  <table class="data-table">
    <thead>
      <tr>
        {% for h in headers %}
        <th class="{% if col_is_num[loop.index0] %}num{% endif %}">{{ h }}</th>
        {% endfor %}
      </tr>
    </thead>
    <tbody>
      {% for row in rows %}
      <tr>
        {% for cell in row %}
        <td class="{% if col_is_num[loop.index0] %}num{% endif %}">{{ cell }}</td>
        {% endfor %}
      </tr>
      {% endfor %}
    </tbody>
  </table>
  {% else %}
  <div class="empty-note">No records available for the selected scope.</div>
  {% endif %}

  {% if extra_sections %}
    {% for sec in extra_sections %}
    <div class="section-heading">{{ sec.title }}</div>
    {% if sec.headers and sec.rows %}
    <table class="data-table">
      <thead>
        <tr>
          {% for h in sec.headers %}<th>{{ h }}</th>{% endfor %}
        </tr>
      </thead>
      <tbody>
        {% for r in sec.rows %}
        <tr>
          {% for c in r %}<td>{{ c }}</td>{% endfor %}
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% elif sec.note %}
    <div class="empty-note">{{ sec.note }}</div>
    {% endif %}
    {% endfor %}
  {% endif %}

  {% if meta.include_signature %}
  <div class="sig-block">
    <div class="sig-title">Verification &amp; Approval</div>
    <div class="sig-grid">
      <div class="sig-col">
        <div class="sig-line">Prepared by</div>
        <div class="sig-sub">{{ meta.instructor_name or 'Course Instructor' }}</div>
      </div>
      <div class="sig-col">
        <div class="sig-line">Head of Department</div>
        <div class="sig-sub">{{ meta.department or 'Department Verification' }}</div>
      </div>
      <div class="sig-col" style="padding-right:0;">
        <div class="sig-line">Date</div>
        <div class="sig-sub">{{ meta.generated_at }}</div>
      </div>
    </div>
  </div>
  {% endif %}
</body>
</html>
"""


def _detect_numeric_columns(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[bool]:
    if not headers:
        return []
    result: List[bool] = []
    sample = rows[:50]
    for ci in range(len(headers)):
        non_empty = 0
        numeric = 0
        for r in sample:
            if ci >= len(r):
                continue
            v = r[ci]
            if v is None or str(v).strip() in ('', '—', '-'):
                continue
            non_empty += 1
            if _extract_float(v) is not None:
                numeric += 1
        result.append(non_empty > 0 and numeric / non_empty >= 0.7)
    return result


def _render_html_with_weasyprint(html_str: str) -> bytes:
    from weasyprint import HTML
    from app.services.pdf_service import _safe_url_fetcher
    pdf_bytes = HTML(string=html_str, url_fetcher=_safe_url_fetcher).write_pdf()
    if not pdf_bytes or not pdf_bytes.startswith(b'%PDF'):
        raise RuntimeError('WeasyPrint did not produce valid PDF bytes.')
    return pdf_bytes


def _render_reportlab_fallback(
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    meta: Dict[str, Any],
    kpis: List[Dict[str, str]],
    orientation: str,
    category_badge: str = 'REPORT',
) -> bytes:
    """Clean institutional ReportLab fallback when WeasyPrint is unavailable."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, landscape, portrait
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    pagesize = landscape(A4) if orientation == 'landscape' else portrait(A4)
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=title,
    )
    styles = getSampleStyleSheet()
    inst_style = ParagraphStyle('Inst', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=11, textColor=colors.HexColor(SLATE_900))
    title_style = ParagraphStyle('Title', parent=styles['Title'], fontName='Helvetica-Bold', fontSize=14, leading=17, textColor=colors.HexColor(VIOLET_DARK), alignment=TA_LEFT, spaceAfter=2)
    sub_style = ParagraphStyle('Sub', parent=styles['Normal'], fontName='Helvetica', fontSize=7.5, textColor=colors.HexColor(SLATE_500))
    cell_style = ParagraphStyle('Cell', parent=styles['Normal'], fontName='Helvetica', fontSize=7, leading=8.5, alignment=TA_LEFT)
    cell_num_style = ParagraphStyle('CellNum', parent=cell_style, alignment=TA_RIGHT)
    hdr_style = ParagraphStyle('Hdr', parent=cell_style, fontName='Helvetica-Bold', textColor=colors.white, fontSize=7.2)
    hdr_num_style = ParagraphStyle('HdrNum', parent=hdr_style, alignment=TA_RIGHT)

    story: List[Any] = []
    if meta.get('include_header'):
        code_txt = f" [{_html.escape(meta['institution_code'])}]" if meta.get('institution_code') else ''
        story.append(Paragraph(f"{_html.escape(meta['institution_name'])}{code_txt} — {_html.escape(category_badge)}", inst_style))
        story.append(Paragraph(_html.escape(title), title_style))
        items = _meta_items(meta)
        meta_line = '  ·  '.join(f"<b>{_html.escape(k)}:</b> {_html.escape(v)}" for k, v in items)
        story.append(Paragraph(f"Generated {_html.escape(meta['generated_at'])}" + (f"  ·  {meta_line}" if meta_line else ''), sub_style))
        story.append(Spacer(1, 4 * mm))

    avail_w = pagesize[0] - 24 * mm
    if kpis:
        kpi_cells = [
            Paragraph(f"<font size='6.5' color='{SLATE_500}'>{_html.escape(k['label'].upper())}</font><br/><b><font size='11'>{_html.escape(str(k['value']))}</font></b>", cell_style)
            for k in kpis
        ]
        kw = avail_w / len(kpis)
        kt = Table([kpi_cells], colWidths=[kw] * len(kpis))
        kt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(SLATE_50)),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor(SLATE_200)),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor(SLATE_200)),
            ('LINEBEFORE', (0, 0), (0, -1), 2.5, colors.HexColor(VIOLET_PRIMARY)),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(kt)
        story.append(Spacer(1, 4 * mm))

    if headers and rows:
        cols = len(headers)
        col_is_num = _detect_numeric_columns(headers, rows)
        cw = avail_w / max(1, cols)
        table_data = [[
            Paragraph(_html.escape(str(h)), hdr_num_style if col_is_num[i] else hdr_style)
            for i, h in enumerate(headers)
        ]]
        for r in rows:
            padded = list(r) + [''] * (cols - len(r))
            table_data.append([
                Paragraph(_html.escape(str(padded[i] if padded[i] is not None else '')), cell_num_style if col_is_num[i] else cell_style)
                for i in range(cols)
            ])
        t = LongTable(table_data, colWidths=[cw] * cols, repeatRows=1, splitByRow=1, hAlign='LEFT')
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(VIOLET_DARK)),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 3.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3.5),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor(VIOLET_TINT)]),
        ]))
        story.append(t)
    else:
        story.append(Paragraph('No records available for the selected scope.', sub_style))

    if meta.get('include_signature'):
        story.append(Spacer(1, 10 * mm))
        sig_data = [
            ['____________________________', '____________________________', '____________________________'],
            [f"Prepared by\n{meta.get('instructor_name') or 'Course Instructor'}",
             f"Head of Department\n{meta.get('department') or 'Verification'}",
             f"Date\n{meta['generated_at']}"],
        ]
        st = Table(sig_data, colWidths=[avail_w / 3.0] * 3)
        st.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 7.5),
            ('TEXTCOLOR', (0, 1), (-1, 1), colors.HexColor(SLATE_700)),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 1), (-1, 1), 3),
        ]))
        story.append(st)

    footer_left = f"{meta['institution_name']}" + (f" ({meta['institution_code']})" if meta.get('institution_code') else '')

    def _on_page(canvas, _doc):
        canvas.saveState()
        canvas.setFont('Helvetica', 7.5)
        canvas.setFillColor(colors.HexColor(SLATE_500))
        canvas.drawString(12 * mm, 8 * mm, footer_left)
        canvas.drawRightString(pagesize[0] - 12 * mm, 8 * mm, f"Page {canvas.getPageNumber()}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buf.getvalue()


def render_institutional_pdf(
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    metadata: Optional[Dict[str, Any]] = None,
    kpis: Optional[List[Dict[str, str]]] = None,
    category_badge: str = 'ACADEMIC REPORT',
    subtitle: Optional[str] = None,
    orientation: Optional[str] = None,
    extra_sections: Optional[List[Dict[str, Any]]] = None,
) -> bytes:
    """Render an institution-branded PDF via WeasyPrint + Jinja2 (ReportLab fallback)."""
    meta = _normalize_metadata(metadata)
    norm_headers = [str(h) for h in headers]
    norm_rows = [
        [str(c) if c is not None else '' for c in (list(r) + [''] * max(0, len(norm_headers) - len(r)))[:len(norm_headers)]]
        if norm_headers else [str(c) if c is not None else '' for c in r]
        for r in rows
    ]
    computed_kpis = kpis if kpis is not None else compute_kpis_from_rows(norm_headers, norm_rows, pass_threshold=meta['pass_threshold'])
    orient = orientation or ('landscape' if len(norm_headers) >= 7 else 'portrait')
    col_is_num = _detect_numeric_columns(norm_headers, norm_rows)
    ncols = len(norm_headers)
    if ncols >= 12:
        font_size, header_font_size = 6.2, 6.4
    elif ncols >= 9:
        font_size, header_font_size = 6.8, 7.0
    elif ncols >= 7:
        font_size, header_font_size = 7.4, 7.6
    else:
        font_size, header_font_size = 8.2, 8.3

    footer_left = meta['institution_name'] + (f" ({meta['institution_code']})" if meta.get('institution_code') else '')
    safe_footer_left = re.sub(r'[\x00-\x1f\x7f]', '', str(footer_left)).replace('\\', '\\\\').replace('"', '\\"')

    try:
        from jinja2 import Environment, select_autoescape
        env = Environment(autoescape=select_autoescape(['html', 'xml']))
        tpl = env.from_string(_INSTITUTIONAL_PDF_TEMPLATE)
        html_str = tpl.render(
            title=title,
            subtitle=subtitle,
            category_badge=category_badge,
            orientation=orient,
            meta=meta,
            meta_items=_meta_items(meta),
            kpis=computed_kpis,
            headers=norm_headers,
            rows=norm_rows,
            col_is_num=col_is_num,
            font_size=font_size,
            header_font_size=header_font_size,
            footer_left=safe_footer_left,
            extra_sections=extra_sections or [],
        )
        return _render_html_with_weasyprint(html_str)
    except Exception as exc:
        logger.warning('WeasyPrint institutional PDF failed (%s); falling back to ReportLab.', exc)
        return _render_reportlab_fallback(
            title=title,
            headers=norm_headers,
            rows=norm_rows,
            meta=meta,
            kpis=computed_kpis,
            orientation=orient,
            category_badge=category_badge,
        )


def render_institutional_excel(
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    metadata: Optional[Dict[str, Any]] = None,
    kpis: Optional[List[Dict[str, str]]] = None,
    sheet_name: str = 'Report Data',
    extra_sections: Optional[List[Dict[str, Any]]] = None,
) -> bytes:
    """Render a formatted multi-sheet Excel (.xlsx) workbook via openpyxl."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    meta = _normalize_metadata(metadata)
    norm_headers = [str(h) for h in headers]
    computed_kpis = kpis if kpis is not None else compute_kpis_from_rows(norm_headers, rows, pass_threshold=meta['pass_threshold'])

    wb = openpyxl.Workbook()

    thin_side = Side(style='thin', color='CBD5E1')
    thin_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    violet_fill = PatternFill(start_color='5B21B6', end_color='5B21B6', fill_type='solid')
    soft_violet_fill = PatternFill(start_color='F5F3FF', end_color='F5F3FF', fill_type='solid')
    slate_fill = PatternFill(start_color='F8FAFC', end_color='F8FAFC', fill_type='solid')
    white_fill = PatternFill(start_color='FFFFFF', end_color='FFFFFF', fill_type='solid')

    # ── Sheet 1: Summary ──────────────────────────────────────────────────
    ws_sum = wb.active
    ws_sum.title = 'Summary'
    ws_sum.views.sheetView[0].showGridLines = True

    ws_sum['A1'] = _sanitize_formula_cell(meta['institution_name'] + (f" ({meta['institution_code']})" if meta['institution_code'] else ''))
    ws_sum['A1'].font = Font(name='Calibri', size=14, bold=True, color='0F172A')
    ws_sum.merge_cells('A1:D1')

    ws_sum['A2'] = _sanitize_formula_cell(title)
    ws_sum['A2'].font = Font(name='Calibri', size=12, bold=True, color='5B21B6')
    ws_sum.merge_cells('A2:D2')

    ws_sum['A3'] = f"Generated: {meta['generated_at']}"
    ws_sum['A3'].font = Font(name='Calibri', size=9, italic=True, color='64748B')
    ws_sum.merge_cells('A3:D3')

    row_cursor = 5
    ws_sum.cell(row=row_cursor, column=1, value='REPORT METADATA').font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
    ws_sum.cell(row=row_cursor, column=1).fill = violet_fill
    ws_sum.cell(row=row_cursor, column=2, value='VALUE').font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
    ws_sum.cell(row=row_cursor, column=2).fill = violet_fill
    row_cursor += 1

    meta_rows = [('Institution', meta['institution_name'])]
    if meta['institution_code']:
        meta_rows.append(('Institution Code', meta['institution_code']))
    meta_rows.extend(_meta_items(meta))
    if meta['report_type']:
        meta_rows.append(('Report Type', meta['report_type']))
    meta_rows.append(('Generated At', meta['generated_at']))

    for idx, (label, val) in enumerate(meta_rows):
        c1 = ws_sum.cell(row=row_cursor, column=1, value=_sanitize_formula_cell(label))
        c2 = ws_sum.cell(row=row_cursor, column=2, value=_sanitize_formula_cell(val))
        fill = soft_violet_fill if idx % 2 == 1 else white_fill
        c1.font = Font(name='Calibri', size=10, bold=True, color='334155')
        c2.font = Font(name='Calibri', size=10, color='0F172A')
        c1.fill = fill
        c2.fill = fill
        c1.border = thin_border
        c2.border = thin_border
        row_cursor += 1

    row_cursor += 1
    ws_sum.cell(row=row_cursor, column=1, value='KPI SUMMARY').font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
    ws_sum.cell(row=row_cursor, column=1).fill = violet_fill
    ws_sum.cell(row=row_cursor, column=2, value='METRIC').font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
    ws_sum.cell(row=row_cursor, column=2).fill = violet_fill
    row_cursor += 1

    for idx, kpi in enumerate(computed_kpis):
        c1 = ws_sum.cell(row=row_cursor, column=1, value=_sanitize_formula_cell(kpi['label']))
        c2 = ws_sum.cell(row=row_cursor, column=2, value=_sanitize_formula_cell(parse_numeric_cell(kpi['value'])))
        fill = slate_fill if idx % 2 == 1 else white_fill
        c1.font = Font(name='Calibri', size=10, bold=True, color='334155')
        c2.font = Font(name='Calibri', size=11, bold=True, color='5B21B6')
        c1.fill = fill
        c2.fill = fill
        c1.border = thin_border
        c2.border = thin_border
        c2.alignment = Alignment(horizontal='right')
        row_cursor += 1

    ws_sum.column_dimensions['A'].width = 28
    ws_sum.column_dimensions['B'].width = 40
    ws_sum.column_dimensions['C'].width = 16
    ws_sum.column_dimensions['D'].width = 16

    # ── Sheet 2: Report Data ──────────────────────────────────────────────
    safe_sheet = (sheet_name or 'Report Data')[:31]
    ws_data = wb.create_sheet(title=safe_sheet)

    if norm_headers:
        for ci, h in enumerate(norm_headers, start=1):
            cell = ws_data.cell(row=1, column=ci, value=_sanitize_formula_cell(h))
            cell.fill = violet_fill
            cell.font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            cell.border = thin_border
        ws_data.row_dimensions[1].height = 24

    col_is_num = _detect_numeric_columns(norm_headers, rows) if norm_headers else []

    for ri, raw_row in enumerate(rows, start=2):
        row_fill = soft_violet_fill if ri % 2 == 1 else white_fill
        padded = list(raw_row) + [''] * max(0, len(norm_headers) - len(raw_row))
        for ci, raw_val in enumerate(padded, start=1):
            parsed = _sanitize_formula_cell(parse_numeric_cell(raw_val))
            cell = ws_data.cell(row=ri, column=ci, value=parsed)
            cell.fill = row_fill
            cell.border = thin_border
            cell.font = Font(name='Calibri', size=9.5, color='0F172A')
            is_num = isinstance(parsed, (int, float)) or (ci - 1 < len(col_is_num) and col_is_num[ci - 1])
            cell.alignment = Alignment(
                horizontal='right' if is_num else 'left',
                vertical='center',
                wrap_text=False,
            )

    if norm_headers:
        ws_data.freeze_panes = 'A2'
        last_col = get_column_letter(len(norm_headers))
        last_row = max(1, len(rows) + 1)
        ws_data.auto_filter.ref = f'A1:{last_col}{last_row}'

        # Auto-fit column widths (min 10, max 42)
        for ci in range(1, len(norm_headers) + 1):
            max_len = len(str(norm_headers[ci - 1]))
            for raw_row in rows[:200]:
                if ci - 1 < len(raw_row) and raw_row[ci - 1] is not None:
                    max_len = max(max_len, len(str(raw_row[ci - 1])))
            ws_data.column_dimensions[get_column_letter(ci)].width = max(10, min(42, max_len + 3))

    # Optional extra sections (e.g., Concept Mastery / Attendance in Student Dossier)
    if extra_sections:
        for sec in extra_sections:
            stitle = re.sub(r'[\[\]\*:/\\?]', '', str(sec.get('title') or 'Details'))[:31]
            ws_extra = wb.create_sheet(title=stitle)
            sheaders = sec.get('headers') or []
            srows = sec.get('rows') or []
            for ci, h in enumerate(sheaders, start=1):
                c = ws_extra.cell(row=1, column=ci, value=_sanitize_formula_cell(str(h)))
                c.fill = violet_fill
                c.font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
                c.border = thin_border
            for ri, rr in enumerate(srows, start=2):
                rf = soft_violet_fill if ri % 2 == 1 else white_fill
                for ci, rv in enumerate(rr, start=1):
                    p = _sanitize_formula_cell(parse_numeric_cell(rv))
                    c = ws_extra.cell(row=ri, column=ci, value=p)
                    c.fill = rf
                    c.border = thin_border
                    c.font = Font(name='Calibri', size=9.5, color='0F172A')
            if sheaders:
                ws_extra.freeze_panes = 'A2'
                for ci in range(1, len(sheaders) + 1):
                    ml = len(str(sheaders[ci - 1]))
                    for rr in srows[:100]:
                        if ci - 1 < len(rr) and rr[ci - 1] is not None:
                            ml = max(ml, len(str(rr[ci - 1])))
                    ws_extra.column_dimensions[get_column_letter(ci)].width = max(10, min(42, ml + 3))

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


_FORMULA_INJECTION_RE = re.compile(r'^[=+\-@\t\r]')


def _sanitize_formula_cell(val: Any) -> Any:
    """Prefix strings starting with spreadsheet formula triggers (=,+,-,@,\\t,\\r), even after leading whitespace, with a single quote."""
    if isinstance(val, str) and (
        _FORMULA_INJECTION_RE.match(val)
        or _FORMULA_INJECTION_RE.match(val.lstrip(' \t\r\n'))
    ):
        return f"'{val}"
    return val


def render_clean_csv(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> bytes:
    """Render UTF-8 with BOM (utf-8-sig) CSV bytes for seamless Excel opening."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    if headers:
        writer.writerow([_sanitize_formula_cell(str(h)) if h is not None else '' for h in headers])
    for row in rows:
        writer.writerow(['' if c is None else _sanitize_formula_cell(c) for c in row])
    return buf.getvalue().encode('utf-8-sig')


def build_student_dossier_pdf(dossier: Dict[str, Any]) -> bytes:
    """Build a dedicated Student Individual Performance Dossier PDF (zero mock data)."""
    student = dossier.get('student') or {}
    meta = dict(dossier.get('metadata') or {})
    meta.setdefault('report_type', 'Individual Student Performance Dossier')
    meta.setdefault('generated_at', _now_utc_label())

    title = f"Student Performance Dossier — {student.get('full_name') or 'Student'}"
    subtitle = f"Roll No: {student.get('roll_number') or '—'} · Email: {student.get('email') or '—'}"

    kpis = dossier.get('kpis') or []
    exp_headers = ['Exp #', 'Experiment Title', 'Auto-TC (%)', 'Viva (%)', 'Manual (%)', 'Final Score (%)', 'Status', 'Submitted At']
    exp_rows = [
        [
            e.get('exp_number', ''),
            e.get('title', ''),
            e.get('auto_grade') if e.get('auto_grade') is not None else '—',
            e.get('viva_grade') if e.get('viva_grade') is not None else '—',
            e.get('manual_grade') if e.get('manual_grade') is not None else '—',
            e.get('final_grade') if e.get('final_grade') is not None else '—',
            e.get('status', 'Pending'),
            e.get('submitted_at') or '—',
        ]
        for e in (dossier.get('experiments') or [])
    ]

    extra_sections: List[Dict[str, Any]] = []
    att = dossier.get('attendance') or {}
    extra_sections.append({
        'title': 'Attendance Summary',
        'headers': ['Present', 'Late', 'Absent', 'Total Sessions', 'Attendance (%)'],
        'rows': [[
            att.get('present', 0),
            att.get('late', 0),
            att.get('absent', 0),
            att.get('total', 0),
            f"{att['pct']:.1f}%" if att.get('pct') is not None else '—',
        ]],
    })

    mastery = dossier.get('concept_mastery') or []
    if mastery:
        extra_sections.append({
            'title': 'Concept Mastery Breakdown',
            'headers': ['Concept', 'Mastery Score (%)', 'Attempts'],
            'rows': [
                [
                    m.get('concept', ''),
                    f"{m['mastery_score']:.1f}%" if m.get('mastery_score') is not None else '—',
                    m.get('attempts', 0) if m.get('attempts') is not None else '—',
                ]
                for m in mastery
            ],
        })
    else:
        extra_sections.append({
            'title': 'Concept Mastery Breakdown',
            'note': 'No concept mastery records have been captured for this student yet.',
        })

    return render_institutional_pdf(
        title=title,
        subtitle=subtitle,
        headers=exp_headers,
        rows=exp_rows,
        metadata=meta,
        kpis=kpis,
        category_badge='STUDENT DOSSIER',
        orientation='landscape',
        extra_sections=extra_sections,
    )


def build_student_dossier_excel(dossier: Dict[str, Any]) -> bytes:
    """Build a dedicated formatted multi-sheet Excel workbook for one student."""
    student = dossier.get('student') or {}
    meta = dict(dossier.get('metadata') or {})
    meta.setdefault('report_type', 'Individual Student Performance Dossier')
    title = f"Student Dossier — {student.get('full_name') or 'Student'} ({student.get('roll_number') or '—'})"
    kpis = dossier.get('kpis') or []
    exp_headers = ['Exp #', 'Experiment Title', 'Auto-TC (%)', 'Viva (%)', 'Manual (%)', 'Final Score (%)', 'Status', 'Submitted At']
    exp_rows = [
        [
            e.get('exp_number', ''),
            e.get('title', ''),
            e.get('auto_grade') if e.get('auto_grade') is not None else '',
            e.get('viva_grade') if e.get('viva_grade') is not None else '',
            e.get('manual_grade') if e.get('manual_grade') is not None else '',
            e.get('final_grade') if e.get('final_grade') is not None else '',
            e.get('status', 'Pending'),
            e.get('submitted_at') or '',
        ]
        for e in (dossier.get('experiments') or [])
    ]
    att = dossier.get('attendance') or {}
    extra = [{
        'title': 'Attendance',
        'headers': ['Present', 'Late', 'Absent', 'Total Sessions', 'Attendance (%)'],
        'rows': [[att.get('present', 0), att.get('late', 0), att.get('absent', 0), att.get('total', 0), att.get('pct') if att.get('pct') is not None else '']],
    }]
    mastery = dossier.get('concept_mastery') or []
    if mastery:
        extra.append({
            'title': 'Concept Mastery',
            'headers': ['Concept', 'Mastery Score (%)', 'Attempts'],
            'rows': [[m.get('concept', ''), m.get('mastery_score'), m.get('attempts', 0)] for m in mastery],
        })
    return render_institutional_excel(
        title=title,
        headers=exp_headers,
        rows=exp_rows,
        metadata=meta,
        kpis=kpis,
        sheet_name='Report Data',
        extra_sections=extra,
    )


def build_student_dossier_csv(dossier: Dict[str, Any]) -> bytes:
    """Clean UTF-8-BOM CSV export for a student dossier."""
    exp_headers = ['Exp #', 'Experiment Title', 'Auto-TC (%)', 'Viva (%)', 'Manual (%)', 'Final Score (%)', 'Status', 'Submitted At']
    exp_rows = [
        [
            e.get('exp_number', ''),
            e.get('title', ''),
            e.get('auto_grade') if e.get('auto_grade') is not None else '',
            e.get('viva_grade') if e.get('viva_grade') is not None else '',
            e.get('manual_grade') if e.get('manual_grade') is not None else '',
            e.get('final_grade') if e.get('final_grade') is not None else '',
            e.get('status', 'Pending'),
            e.get('submitted_at') or '',
        ]
        for e in (dossier.get('experiments') or [])
    ]
    return render_clean_csv(exp_headers, exp_rows)
