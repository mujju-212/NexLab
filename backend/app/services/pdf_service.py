"""
PDF Lab Record Generation Service
Primary: pdfkit (wkhtmltopdf) — works on Windows and Linux
Fallback: save to local /tmp if Cloudinary not configured (dev mode)
"""
from flask import render_template, current_app
from app.extensions import db
from app.models.user import User
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.submission import CodeAttempt
from app.models.grading import Grade
from app.models.session import SessionAttendance
from app.models.knowledge import ConceptMastery
from app.models.institution import Institution
from datetime import datetime
import os


def generate_lab_record_pdf(student_id: str, subject_id: str, institution_id: str) -> str:
    """
    Generate PDF lab record for a student for a subject.
    Returns either a Cloudinary secure URL (production) or a local file path (dev).
    """
    # ── Fetch all data ────────────────────────────────────────────────────
    student     = User.query.get(student_id)
    subject     = Subject.query.get(subject_id)
    institution = Institution.query.get(institution_id)

    experiments = Experiment.query.filter_by(
        subject_id=subject_id, institution_id=institution_id, is_published=True
    ).order_by(Experiment.exp_number).all()

    lab_entries = []
    for exp in experiments:
        is_unreleased_exam = (
            (getattr(exp, 'delivery_mode', None) or '').lower() == 'exam'
            and not bool(getattr(exp, 'results_released', False))
        )
        if is_unreleased_exam:
            continue
        submission = CodeAttempt.query.filter_by(
            student_id=student_id,
            experiment_id=exp.id,
            is_final_submission=True
        ).order_by(CodeAttempt.submitted_at.desc()).first()

        grade = Grade.query.filter_by(
            student_id=student_id, experiment_id=exp.id
        ).first()

        lab_entries.append({
            'exp':        exp,
            'submission': submission,
            'grade':      grade,
            'date':       submission.submitted_at if submission else None,
        })

    # Attendance summary (filter to sessions for this subject)
    from app.models.session import LabSession
    from app.models.academic import SectionSubject
    ss_ids = [
        ss.id for ss in SectionSubject.query.filter_by(
            subject_id=subject_id, institution_id=institution_id
        ).all()
    ]
    session_ids = [
        s.id for s in LabSession.query.filter(
            LabSession.section_subject_id.in_(ss_ids)
        ).all()
    ] if ss_ids else []

    all_attendances = SessionAttendance.query.filter(
        SessionAttendance.student_id == student_id,
        SessionAttendance.session_id.in_(session_ids)
    ).all() if session_ids else []

    present_count  = sum(1 for a in all_attendances if a.status in ('present', 'late'))
    total_sessions = len(all_attendances)

    # Mastery summary
    masteries = ConceptMastery.query.filter_by(
        student_id=student_id, institution_id=institution_id
    ).order_by(ConceptMastery.mastery_score.desc()).all()

    # ── Render HTML ───────────────────────────────────────────────────────
    try:
        html_string = render_template(
            'lab_record/template.html',
            student=student,
            subject=subject,
            institution=institution,
            lab_entries=lab_entries,
            present_count=present_count,
            total_sessions=total_sessions,
            masteries=masteries,
            generated_at=datetime.utcnow().strftime('%d %B %Y, %I:%M %p UTC'),
        )
    except Exception as e:
        current_app.logger.warning(f"HTML template render failed: {e} — using plain HTML")
        html_string = _fallback_html(student, subject, lab_entries, present_count, total_sessions)

    # ── Generate PDF ──────────────────────────────────────────────────────
    pdf_bytes = _render_pdf(html_string)

    # ── Upload or save locally ────────────────────────────────────────────
    cloud_name = current_app.config.get('CLOUDINARY_CLOUD_NAME', '')
    api_key    = current_app.config.get('CLOUDINARY_API_KEY', '')

    if cloud_name and api_key:
        return _upload_cloudinary(pdf_bytes, institution_id, student_id, subject_id)
    else:
        return _save_local(pdf_bytes, institution_id, student_id, subject_id)


_SAFE_DATA_IMG_RE = __import__('re').compile(r'^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=\s]+$')


def _safe_url_fetcher(url: str, timeout: int = 10, ssl_context=None):
    """Deny-by-default WeasyPrint URL fetcher: blocks file://, non-https, and private/loopback IPs."""
    import ipaddress
    import socket
    from urllib.parse import urlparse

    if not url or not isinstance(url, str):
        raise ValueError('Blocked empty URL in PDF render')
    if url.startswith('data:'):
        if not _SAFE_DATA_IMG_RE.match(url):
            raise ValueError('Blocked disallowed data URI in PDF render')
        from weasyprint import default_url_fetcher
        return default_url_fetcher(url, timeout=timeout, ssl_context=ssl_context)

    parsed = urlparse(url)
    if parsed.scheme != 'https' or not parsed.hostname:
        raise ValueError(f'Blocked disallowed URL scheme in PDF render: {parsed.scheme}')

    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f'Blocked unresolvable host in PDF render: {exc}') from exc

    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ValueError('Blocked private/loopback IP in PDF render')

    import requests
    max_bytes = 5 * 1024 * 1024
    with requests.get(url, timeout=(5, min(int(timeout or 10), 15)), allow_redirects=False, stream=True) as resp:
        if resp.status_code >= 300:
            raise ValueError(f'Blocked redirect/error HTTP {resp.status_code} in PDF render')
        content_length = resp.headers.get('Content-Length')
        if content_length:
            try:
                if int(content_length) > max_bytes:
                    raise ValueError('Blocked oversized response (>5MB) in PDF render')
            except ValueError as exc:
                if 'oversized' in str(exc):
                    raise
        chunks = []
        total = 0
        for chunk in resp.iter_content(chunk_size=65536):
            if not chunk:
                continue
            total += len(chunk)
            if total > max_bytes:
                raise ValueError('Blocked oversized response (>5MB) in PDF render')
            chunks.append(chunk)
        mime = (resp.headers.get('Content-Type') or 'application/octet-stream').split(';')[0].strip()
        return {'string': b''.join(chunks), 'mime_type': mime}


def _render_pdf(html_string: str) -> bytes:
    """Try WeasyPrint directly first; fall back to pdfkit only when wkhtmltopdf is installed."""
    # Option 1: WeasyPrint (preferred — pure Python API, full CSS @page support)
    try:
        from weasyprint import HTML
        pdf = HTML(string=html_string, url_fetcher=_safe_url_fetcher).write_pdf()
        if pdf and pdf.startswith(b'%PDF'):
            return pdf
    except ValueError as ssrf_err:
        if 'Blocked ' in str(ssrf_err):
            current_app.logger.error(f"WeasyPrint SSRF guard blocked URL: {ssrf_err}")
            raise
        current_app.logger.warning(f"WeasyPrint failed: {ssrf_err} — checking wkhtmltopdf fallback")
    except Exception as wp_err:
        current_app.logger.warning(f"WeasyPrint failed: {wp_err} — checking wkhtmltopdf fallback")

    # Option 2: pdfkit (only if wkhtmltopdf binary is installed)
    import shutil
    if shutil.which('wkhtmltopdf'):
        try:
            import pdfkit
            options = {
                'page-size': 'A4',
                'margin-top': '15mm',
                'margin-bottom': '15mm',
                'margin-left': '15mm',
                'margin-right': '15mm',
                'encoding': 'UTF-8',
                'quiet': '',
                'disable-local-file-access': '',
                'disable-javascript': '',
            }
            pdf = pdfkit.from_string(html_string, False, options=options)
            if pdf and pdf.startswith(b'%PDF'):
                return pdf
        except Exception as pdfkit_err:
            current_app.logger.warning(f"pdfkit failed: {pdfkit_err} — saving HTML as fallback")

    # Option 3: Return HTML as bytes (dev-mode ultimate fallback)
    return html_string.encode('utf-8')


def _upload_cloudinary(pdf_bytes: bytes, institution_id, student_id, subject_id) -> str:
    """Upload to Cloudinary and return secure URL"""
    import cloudinary
    import cloudinary.uploader
    cloudinary.config(
        cloud_name=current_app.config['CLOUDINARY_CLOUD_NAME'],
        api_key=current_app.config['CLOUDINARY_API_KEY'],
        api_secret=current_app.config['CLOUDINARY_API_SECRET'],
    )
    result = cloudinary.uploader.upload(
        pdf_bytes,
        resource_type='raw',
        public_id=f"lab_records/{institution_id}/{student_id}/{subject_id}",
        overwrite=True,
        format='pdf',
    )
    return result['secure_url']


def _save_local(pdf_bytes: bytes, institution_id, student_id, subject_id) -> str:
    """Dev fallback: save PDF or printable HTML to local backend/lab_records/ folder, return relative path"""
    import pathlib
    out_dir = pathlib.Path(__file__).parent.parent.parent / 'lab_records'
    out_dir.mkdir(parents=True, exist_ok=True)
    if isinstance(pdf_bytes, str):
        pdf_bytes = pdf_bytes.encode('utf-8')
    is_pdf = pdf_bytes.startswith(b'%PDF')
    ext = 'pdf' if is_pdf else 'html'
    from werkzeug.utils import secure_filename
    safe_inst = secure_filename(str(institution_id or 'inst')) or 'inst'
    safe_stu = secure_filename(str(student_id or 'student')) or 'student'
    safe_sub = secure_filename(str(subject_id or 'subject')) or 'subject'
    filename = f"{safe_inst}_{safe_stu}_{safe_sub}.{ext}"
    path = out_dir / filename

    if not is_pdf:
        content_str = pdf_bytes.decode('utf-8', errors='replace')
        print_script = '<script>window.onload = function() { setTimeout(function() { window.print(); }, 400); };</script>'
        if '</head>' in content_str:
            content_str = content_str.replace('</head>', f'{print_script}</head>')
        elif '</body>' in content_str:
            content_str = content_str.replace('</body>', f'{print_script}</body>')
        else:
            content_str = f"{content_str}{print_script}"
        path.write_text(content_str, encoding='utf-8')
    else:
        path.write_bytes(pdf_bytes)

    base_url = current_app.config.get('BASE_URL', 'http://localhost:5000')
    current_app.logger.info(f"File saved locally (no Cloudinary): {path}")
    return f"{base_url}/lab_records/{filename}"


def _fallback_html(student, subject, lab_entries, present_count, total_sessions) -> str:
    """Minimal HTML lab record when template is missing"""
    import html as _html
    name    = _html.escape(student.full_name if student and student.full_name else 'Unknown')
    subj    = _html.escape(subject.name if subject and subject.name else 'Unknown Subject')
    rows    = ''.join(
        f"<tr><td>{_html.escape(str(e['exp'].exp_number))}</td><td>{_html.escape(str(e['exp'].title or ''))}</td>"
        f"<td>{'Submitted' if e['submission'] else 'Not submitted'}</td>"
        f"<td>{_html.escape(str(e['grade'].final_grade)) if e['grade'] and e['grade'].final_grade is not None else '-'}</td></tr>"
        for e in lab_entries
    )
    return f"""<!DOCTYPE html><html><head><style>
body{{font-family:Arial,sans-serif;margin:30px}}
table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #ccc;padding:8px;text-align:left}}
th{{background:#f0f0f0}}
</style></head><body>
<h1>Lab Record</h1>
<p><b>Student:</b> {name} &nbsp; <b>Subject:</b> {subj}</p>
<p><b>Attendance:</b> {present_count}/{total_sessions} sessions</p>
<table><tr><th>#</th><th>Experiment</th><th>Status</th><th>Grade</th></tr>
{rows}
</table>
<p><small>Generated: {datetime.utcnow().strftime('%d %B %Y %H:%M UTC')}</small></p>
</body></html>"""
