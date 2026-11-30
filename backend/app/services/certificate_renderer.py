"""
Executive Certificate Renderer & Persistence Helper.
Produces a refined, print-ready A4 Landscape certificate HTML/PDF honoring
CertificateTemplate branding, and guarantees a persisted IssuedCertificate row
with a real verifiable NEX-XXXX-XXXX-XXXX code.
"""
import html as _html
import pathlib
from datetime import datetime
from typing import Optional, Tuple

from app.extensions import db
from app.models.certificates import (
    CertificateTemplate,
    IssuedCertificate,
    generate_certificate_code,
)


def ensure_issued_certificate(
    *,
    user_id: str,
    recipient_name: str,
    course_slug: str,
    course_title: str,
    track_type: str = 'course',
    institution_id: Optional[str] = None,
    issued_at: Optional[datetime] = None,
    commit: bool = True,
) -> Tuple[IssuedCertificate, Optional[CertificateTemplate]]:
    """Fetch existing IssuedCertificate or atomically create a verified one."""
    existing = IssuedCertificate.query.filter_by(
        user_id=user_id,
        course_slug=course_slug,
        track_type=track_type,
    ).first()
    if existing:
        tpl = existing.template
        if not tpl:
            tpl = CertificateTemplate.query.filter_by(is_default=True, is_active=True).first()
        return existing, tpl

    cert_code = generate_certificate_code()
    for _ in range(10):
        if not IssuedCertificate.query.filter_by(certificate_code=cert_code).first():
            break
        cert_code = generate_certificate_code()

    default_tpl = CertificateTemplate.query.filter_by(is_default=True, is_active=True).first()
    cert_row = IssuedCertificate(
        certificate_code=cert_code,
        user_id=user_id,
        institution_id=institution_id,
        course_slug=course_slug,
        course_title=course_title or 'Course',
        track_type=track_type,
        template_id=default_tpl.id if default_tpl else None,
        status='active',
        issued_at=issued_at or datetime.utcnow(),
        recipient_name=recipient_name or 'Learner',
    )
    from sqlalchemy.exc import IntegrityError
    db.session.add(cert_row)
    try:
        if commit:
            db.session.commit()
        else:
            db.session.flush()
    except IntegrityError:
        db.session.rollback()
        existing = IssuedCertificate.query.filter_by(
            user_id=user_id,
            course_slug=course_slug,
            track_type=track_type,
        ).first()
        if existing:
            tpl = existing.template or CertificateTemplate.query.filter_by(is_default=True, is_active=True).first()
            return existing, tpl
        raise
    return cert_row, default_tpl



CERTIFICATE_VARIANTS = {
    'executive_parchment': {
        'label': 'Executive Parchment',
        'body_bg': '#f1f5f9',
        'sheet_bg': '#fdfcf8',
        'sheet_border': '#0f172a',
        'inner_border': '#c29b40',
        'inner_bg': 'radial-gradient(circle at top right, rgba(194, 155, 64, 0.08), transparent 42%), radial-gradient(circle at bottom left, rgba(49, 46, 129, 0.06), transparent 46%), #fdfcf8',
        'text_primary': '#0f172a',
        'text_muted': '#475569',
        'accent': '#312e81',
        'gold': '#b48a2c',
        'seal_bg': 'linear-gradient(145deg, #fffbeb 0%, #fef3c7 100%)',
        'seal_border': '#c29b40',
        'seal_text': '#926c15',
    },
    'obsidian_sovereign': {
        'label': 'Obsidian Sovereign',
        'body_bg': '#020617',
        'sheet_bg': '#0f172a',
        'sheet_border': '#d4af37',
        'inner_border': 'rgba(212, 175, 55, 0.55)',
        'inner_bg': 'radial-gradient(circle at top right, rgba(212, 175, 55, 0.14), transparent 44%), radial-gradient(circle at bottom left, rgba(99, 102, 241, 0.12), transparent 48%), #0f172a',
        'text_primary': '#f8fafc',
        'text_muted': '#cbd5e1',
        'accent': '#e2c26b',
        'gold': '#d4af37',
        'seal_bg': 'linear-gradient(145deg, #1e293b 0%, #0f172a 100%)',
        'seal_border': '#d4af37',
        'seal_text': '#f3d87c',
    },
    'academic_royal': {
        'label': 'Academic Royal',
        'body_bg': '#eef2ff',
        'sheet_bg': '#ffffff',
        'sheet_border': '#1e3a8a',
        'inner_border': '#3b82f6',
        'inner_bg': 'radial-gradient(circle at top left, rgba(30, 58, 138, 0.07), transparent 42%), radial-gradient(circle at bottom right, rgba(79, 70, 229, 0.06), transparent 45%), #ffffff',
        'text_primary': '#0f172a',
        'text_muted': '#475569',
        'accent': '#1e3a8a',
        'gold': '#2563eb',
        'seal_bg': 'linear-gradient(145deg, #eff6ff 0%, #dbeafe 100%)',
        'seal_border': '#1d4ed8',
        'seal_text': '#1e40af',
    },
    'minimalist_swiss': {
        'label': 'Minimalist Swiss',
        'body_bg': '#f8fafc',
        'sheet_bg': '#ffffff',
        'sheet_border': '#e2e8f0',
        'inner_border': '#0f172a',
        'inner_bg': '#ffffff',
        'text_primary': '#09090b',
        'text_muted': '#52525b',
        'accent': '#4f46e5',
        'gold': '#4f46e5',
        'seal_bg': '#f4f4f5',
        'seal_border': '#18181b',
        'seal_text': '#18181b',
    },
}

VALID_CERTIFICATE_VARIANTS = set(CERTIFICATE_VARIANTS.keys())

def render_certificate_html(
    *,
    recipient_name: str,
    course_title: str,
    cert_code: str,
    issued_date_str: str,
    subtitle_line: str,
    scope_meta: str,
    track_label: str = 'INTERACTIVE CURRICULUM',
    template: Optional[CertificateTemplate] = None,
    layout_style: Optional[str] = None,
) -> str:
    """Render an executive-grade A4 landscape HTML certificate."""
    issuer = _html.escape((template.issuer_name if template and template.issuer_name else 'NexLab Academy').upper())
    variant_key = (layout_style or (getattr(template, 'layout_style', None) if template else None) or 'executive_parchment').strip().lower()
    theme = CERTIFICATE_VARIANTS.get(variant_key, CERTIFICATE_VARIANTS['executive_parchment'])
    import re as _re_hex
    raw_accent = template.accent_color.strip() if (template and template.accent_color and variant_key == 'executive_parchment') else ''
    accent = raw_accent if _re_hex.match(r'^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$', raw_accent) else theme['accent']
    signatory_name = _html.escape(
        template.signatory_name if template and template.signatory_name else 'NexLab Academic Team'
    )
    signatory_title = _html.escape(
        template.signatory_title if template and template.signatory_title else 'Director of Curriculum'
    )
    safe_recipient = _html.escape(recipient_name or 'Learner')
    safe_title = _html.escape(course_title or 'Curriculum')
    safe_code = _html.escape(cert_code)
    safe_issued = _html.escape(issued_date_str)
    safe_subtitle = _html.escape(subtitle_line)
    safe_scope = _html.escape(scope_meta)
    safe_track = _html.escape(track_label)
    verify_path = _html.escape(f'/verify/{cert_code}')

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Certificate of Achievement — {safe_title}</title>
<style>
  @page {{ size: A4 landscape; margin: 0; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 28px;
    background: {theme['body_bg']};
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: {theme['text_primary']};
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .sheet {{
    width: 100%;
    max-width: 1040px;
    margin: 0 auto;
    background: {theme['sheet_bg']};
    border: 2px solid {theme['sheet_border']};
    padding: 14px;
    position: relative;
    box-shadow: 0 20px 50px rgba(15, 23, 42, 0.12);
  }}
  .inner-frame {{
    border: 1.5px solid {theme['inner_border']};
    padding: 40px 54px 36px;
    position: relative;
    background: {theme['inner_bg']};
  }}
  .corner {{
    position: absolute;
    width: 24px;
    height: 24px;
    border-color: {accent};
    border-style: solid;
  }}
  .corner-tl {{ top: 10px; left: 10px; border-width: 3px 0 0 3px; }}
  .corner-tr {{ top: 10px; right: 10px; border-width: 3px 3px 0 0; }}
  .corner-bl {{ bottom: 10px; left: 10px; border-width: 0 0 3px 3px; }}
  .corner-br {{ bottom: 10px; right: 10px; border-width: 0 3px 3px 0; }}
  .header-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid #e2dcc8;
    padding-bottom: 18px;
    margin-bottom: 28px;
  }}
  .brand-lockup {{
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  .brand-mark {{
    width: 38px;
    height: 38px;
    border-radius: 9px;
    background: {accent};
    color: #ffffff;
    font-weight: 800;
    font-size: 18px;
    display: flex;
    align-items: center;
    justify-content: center;
    letter-spacing: -0.5px;
  }}
  .brand-name {{
    font-size: 13px;
    font-weight: 800;
    letter-spacing: 3.2px;
    color: #0f172a;
  }}
  .track-pill {{
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 1.8px;
    color: {accent};
    background: rgba(49, 46, 129, 0.07);
    border: 1px solid rgba(49, 46, 129, 0.22);
    padding: 6px 14px;
    border-radius: 999px;
  }}
  .center-stage {{
    text-align: center;
    padding: 6px 24px 18px;
  }}
  .cert-kicker {{
    font-size: 11.5px;
    letter-spacing: 3.5px;
    text-transform: uppercase;
    color: #9a7424;
    font-weight: 700;
    margin-bottom: 8px;
  }}
  h1 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 38px;
    font-weight: 700;
    color: #0f172a;
    margin: 0 0 18px;
    letter-spacing: 0.4px;
  }}
  .presented-to {{
    font-size: 13px;
    color: #64748b;
    letter-spacing: 0.6px;
    margin: 0 0 10px;
  }}
  .recipient {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 34px;
    font-style: italic;
    color: {accent};
    margin: 4px auto 16px;
    padding: 0 36px 10px;
    display: inline-block;
    border-bottom: 1.5px solid #c29b40;
  }}
  .statement {{
    font-size: 14.5px;
    line-height: 1.65;
    color: #334155;
    max-width: 680px;
    margin: 0 auto 8px;
  }}
  .course-title {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 22px;
    font-weight: 700;
    color: #0f172a;
    margin: 8px 0 6px;
  }}
  .scope-meta {{
    font-size: 12.5px;
    color: #64748b;
    font-weight: 500;
  }}
  .footer-grid {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    margin-top: 34px;
    padding-top: 20px;
    border-top: 1px solid #e2dcc8;
    gap: 24px;
  }}
  .sig-block {{
    min-width: 220px;
  }}
  .sig-script {{
    font-family: Georgia, "Times New Roman", serif;
    font-style: italic;
    font-size: 20px;
    color: #0f172a;
    padding-bottom: 6px;
    border-bottom: 1px solid #94a3b8;
    margin-bottom: 6px;
  }}
  .sig-title {{
    font-size: 11px;
    color: #64748b;
    letter-spacing: 0.4px;
  }}
  .seal {{
    width: 82px;
    height: 82px;
    border-radius: 50%;
    border: 2px solid #c29b40;
    background: radial-gradient(circle, #fffbeb 0%, #fef3c7 100%);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    color: #92400e;
    box-shadow: inset 0 0 0 3px #fdfcf8, inset 0 0 0 4.5px rgba(194, 155, 64, 0.55);
  }}
  .seal-top {{ font-size: 8px; font-weight: 800; letter-spacing: 1.4px; }}
  .seal-mid {{ font-family: Georgia, serif; font-size: 15px; font-weight: 700; margin: 2px 0; }}
  .seal-bot {{ font-size: 7.5px; font-weight: 700; letter-spacing: 1px; }}
  .verify-block {{
    text-align: right;
    min-width: 240px;
  }}
  .verify-label {{
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 1.4px;
    color: #64748b;
    font-weight: 700;
    margin-bottom: 4px;
  }}
  .verify-code {{
    font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace;
    font-size: 13px;
    font-weight: 700;
    color: #0f172a;
    letter-spacing: 0.8px;
    margin-bottom: 4px;
  }}
  .verify-meta {{
    font-size: 11px;
    color: #64748b;
    line-height: 1.45;
  }}
</style>
</head>
<body>
  <div class="sheet">
    <div class="inner-frame">
      <div class="corner corner-tl"></div>
      <div class="corner corner-tr"></div>
      <div class="corner corner-bl"></div>
      <div class="corner corner-br"></div>

      <div class="header-row">
        <div class="brand-lockup">
          <div class="brand-mark">N</div>
          <div class="brand-name">{issuer}</div>
        </div>
        <div class="track-pill">{safe_track}</div>
      </div>

      <div class="center-stage">
        <div class="cert-kicker">Verified Credential</div>
        <h1>Certificate of Completion</h1>
        <p class="presented-to">This credential is proudly awarded to</p>
        <div class="recipient">{safe_recipient}</div>
        <p class="statement">{safe_subtitle}</p>
        <div class="course-title">{safe_title}</div>
        <div class="scope-meta">{safe_scope}</div>
      </div>

      <div class="footer-grid">
        <div class="sig-block">
          <div class="sig-script">{signatory_name}</div>
          <div class="sig-title">{signatory_title}</div>
        </div>

        <div class="seal">
          <div class="seal-top">OFFICIAL</div>
          <div class="seal-mid">✓</div>
          <div class="seal-bot">VERIFIED</div>
        </div>

        <div class="verify-block">
          <div class="verify-label">Credential ID</div>
          <div class="verify-code">{safe_code}</div>
          <div class="verify-meta">
            Issued {safe_issued}<br/>
            Verify at {verify_path}
          </div>
        </div>
      </div>
    </div>
  </div>
</body>
</html>"""


def write_certificate_pdf_or_html(html: str, out_dir: pathlib.Path, stem: str) -> Tuple[pathlib.Path, bool]:
    """Render HTML to PDF (via pdfkit or pdf_service), falling back to HTML. Returns (path, is_pdf)."""
    out_dir.mkdir(exist_ok=True)
    pdf_path = out_dir / f'{stem}.pdf'
    try:
        import pdfkit
        pdf_bytes = pdfkit.from_string(html, False, options={
            'page-size': 'A4',
            'orientation': 'Landscape',
            'margin-top': '0mm',
            'margin-bottom': '0mm',
            'margin-left': '0mm',
            'margin-right': '0mm',
            'disable-local-file-access': '',
            'disable-javascript': '',
        })
        if pdf_bytes and pdf_bytes.startswith(b'%PDF'):
            pdf_path.write_bytes(pdf_bytes)
            return pdf_path, True
    except Exception:
        pass
    try:
        from app.services.pdf_service import _render_pdf
        pdf_bytes = _render_pdf(html)
        if pdf_bytes and pdf_bytes.startswith(b'%PDF'):
            pdf_path.write_bytes(pdf_bytes)
            return pdf_path, True
    except Exception:
        pass
    html_path = out_dir / f'{stem}.html'
    html_path.write_text(html, encoding='utf-8')
    return html_path, False
