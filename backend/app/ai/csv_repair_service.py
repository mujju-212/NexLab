"""
Messy CSV & Excel Repair, Canonicalization, and Safe Bulk User Import Service.

Supports `.csv`, `.tsv`, `.txt`, `.xlsx`, and `.xls` uploads with:
  - Encoding detection (`utf-8-sig`, `utf-8`, `utf-16`, `latin-1`)
  - Delimiter sniffing (`csv.Sniffer` + fallback `,`, `;`, `\\t`, `|`)
  - Column-preserving Excel parsing via `openpyxl` (`values_only=True`, no shifting)
  - Fuzzy header canonicalization (`name`, `email`, `roll_number`, `department`,
    `batch`, `section`, `role`, `phone`)
  - Row repair (trim/collapse whitespace, email typo fixing, role normalization,
    deduplication by lowercase email, invalid row flagging, missing-email review/synthesis)
  - Institution plan quota checking (student/instructor seat limits)
  - Safe transactional bulk user commit with audit logging
"""
from __future__ import annotations

import csv
import io
import logging
import re
import secrets
import uuid
from typing import Any

log = logging.getLogger(__name__)

SUPPORTED_SPREADSHEET_EXTENSIONS = ('.csv', '.tsv', '.txt', '.xlsx', '.xls')

# Security: bulk CSV imports may ONLY create safe non-admin institution roles.
ALLOWED_IMPORT_ROLES = frozenset({'student', 'instructor', 'ta'})
BLOCKED_PRIVILEGED_ROLES = frozenset({
    'admin', 'institution_admin', 'platform_admin', 'super_admin',
    'superadmin', 'root', 'owner', 'sysadmin', 'system_admin',
})

_EMAIL_RE = re.compile(r'^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$')

_DOMAIN_TYPO_MAP: dict[str, str] = {
    'gamil.com': 'gmail.com',
    'gmial.com': 'gmail.com',
    'gmaill.com': 'gmail.com',
    'gnail.com': 'gmail.com',
    'gmai.com': 'gmail.com',
    'gmail.co': 'gmail.com',
    'gmail.con': 'gmail.com',
    'yaho.com': 'yahoo.com',
    'yahooo.com': 'yahoo.com',
    'yhoo.com': 'yahoo.com',
    'hotmial.com': 'hotmail.com',
    'hotmai.com': 'hotmail.com',
    'hotmal.com': 'hotmail.com',
    'outlok.com': 'outlook.com',
    'outllok.com': 'outlook.com',
    'outlook.con': 'outlook.com',
    'iclould.com': 'icloud.com',
}

_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    'name': (
        'name', 'full name', 'fullname', 'student name', 'studentname',
        'learner name', 'instructor name', 'faculty name', 'staff name',
        'candidate name', 'user name', 'username', 'student',
    ),
    'email': (
        'email', 'e mail', 'email address', 'emailaddress', 'mail',
        'mail id', 'email id', 'emailid', 'e mail id', 'official email',
        'college email', 'student email', 'work email',
    ),
    'roll_number': (
        'roll number', 'rollnumber', 'roll no', 'rollno', 'roll',
        'usn', 'reg no', 'regno', 'registration no', 'registration number',
        'register no', 'register number', 'enrollment no', 'enrollment number',
        'enrolment no', 'student id', 'studentid', 'staff id', 'emp id', 'id',
    ),
    'department': (
        'department', 'dept', 'branch', 'stream', 'discipline', 'dept name',
        'department name', 'school', 'program', 'programme',
    ),
    'batch': (
        'batch', 'year', 'academic year', 'cohort', 'class', 'intake',
        'passing year', 'grad year', 'graduation year', 'semester', 'sem',
    ),
    'section': (
        'section', 'sec', 'division', 'div', 'group', 'lab group',
    ),
    'role': (
        'role', 'type', 'user type', 'usertype', 'user role', 'account type',
        'designation', 'category',
    ),
    'phone': (
        'phone', 'mobile', 'phone number', 'mobile number', 'contact',
        'contact number', 'cell', 'tel', 'telephone', 'whatsapp',
    ),
}

_ROLE_MAP: dict[str, str] = {
    'student': 'student',
    'stud': 'student',
    'std': 'student',
    'learner': 'student',
    'pupil': 'student',
    'undergrad': 'student',
    'pg': 'student',
    'ug': 'student',
    'instructor': 'instructor',
    'inst': 'instructor',
    'prof': 'instructor',
    'professor': 'instructor',
    'faculty': 'instructor',
    'teacher': 'instructor',
    'lecturer': 'instructor',
    'tutor': 'instructor',
    'staff': 'instructor',
    'ta': 'ta',
    'teaching assistant': 'ta',
    'teaching_assistant': 'ta',
}


def _clean_ws(val: Any) -> str:
    if val is None:
        return ''
    s = str(val).replace('\u00a0', ' ').replace('\ufeff', '').strip()
    return re.sub(r'[ \t\r\n]+', ' ', s)


def detect_encoding_and_decode(raw_bytes: bytes) -> tuple[str, str]:
    """Decode bytes trying utf-8-sig, utf-8, utf-16, and latin-1 in order."""
    if not raw_bytes:
        return '', 'utf-8'
    if raw_bytes.startswith((b'\xff\xfe', b'\xfe\xff')):
        try:
            return raw_bytes.decode('utf-16'), 'utf-16'
        except UnicodeDecodeError:
            pass
    for enc in ('utf-8-sig', 'utf-8', 'utf-16', 'latin-1'):
        try:
            text = raw_bytes.decode(enc)
            return text, enc
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode('latin-1', errors='replace'), 'latin-1'


def sniff_delimiter(text: str, filename: str = '') -> str:
    """Detect CSV delimiter using csv.Sniffer with frequency fallback."""
    if (filename or '').lower().endswith('.tsv'):
        return '\t'
    sample_lines = [ln for ln in (text or '').splitlines() if ln.strip()][:15]
    sample = '\n'.join(sample_lines)
    if not sample:
        return ','
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
        if dialect.delimiter in (',', ';', '\t', '|'):
            return dialect.delimiter
    except csv.Error:
        pass
    candidates = (',', ';', '\t', '|')
    counts = {d: sum(ln.count(d) for ln in sample_lines) for d in candidates}
    best = max(candidates, key=lambda d: counts[d])
    return best if counts[best] > 0 else ','


def _parse_excel_bytes(raw_bytes: bytes) -> tuple[list[list[str]], str]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=True)
    ws = wb.active
    rows: list[list[str]] = []
    max_cols = 0
    for row in ws.iter_rows(values_only=True):
        # Preserve EVERY cell including empty cells so columns never shift!
        cleaned_row = [_clean_ws(cell) for cell in row]
        if any(cleaned_row):
            max_cols = max(max_cols, len(cleaned_row))
            rows.append(cleaned_row)
    wb.close()
    # Pad shorter rows to uniform width
    for r in rows:
        if len(r) < max_cols:
            r.extend([''] * (max_cols - len(r)))
    return rows, 'xlsx'


def _parse_xls_bytes(raw_bytes: bytes) -> tuple[list[list[str]], str]:
    """Parse legacy binary .xls files via xlrd if installed; otherwise raise a clear error."""
    try:
        import xlrd  # type: ignore
    except ImportError as exc:
        raise ValueError(
            "Legacy binary .xls format is not supported on this server. "
            "Please save or export your spreadsheet as .xlsx or .csv and re-upload."
        ) from exc

    try:
        wb = xlrd.open_workbook(file_contents=raw_bytes)
    except Exception as exc:
        raise ValueError(
            f"Unable to read legacy .xls file ({exc}). "
            "Please save or export your spreadsheet as .xlsx or .csv and re-upload."
        ) from exc
    ws = wb.sheet_by_index(0)
    rows: list[list[str]] = []
    max_cols = 0
    for rx in range(ws.nrows):
        cleaned_row = [_clean_ws(ws.cell_value(rx, cx)) for cx in range(ws.ncols)]
        if any(cleaned_row):
            max_cols = max(max_cols, len(cleaned_row))
            rows.append(cleaned_row)
    for r in rows:
        if len(r) < max_cols:
            r.extend([''] * (max_cols - len(r)))
    return rows, 'xls'


def parse_spreadsheet_rows(raw_bytes: bytes, filename: str) -> tuple[list[list[str]], str]:
    """Parse CSV/TSV/TXT/XLSX/XLS bytes into a rectangular list of string rows."""
    ext = ('.' + filename.rsplit('.', 1)[-1].lower()) if '.' in (filename or '') else '.csv'
    is_zip = raw_bytes[:4] == b'PK\x03\x04'
    is_ole2 = raw_bytes[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'

    if is_ole2 or (ext == '.xls' and not is_zip):
        return _parse_xls_bytes(raw_bytes)
    if ext == '.xlsx' or is_zip:
        return _parse_excel_bytes(raw_bytes)

    text, enc = detect_encoding_and_decode(raw_bytes)
    delim = sniff_delimiter(text, filename=filename)
    reader = csv.reader(io.StringIO(text, newline=''), delimiter=delim)
    rows: list[list[str]] = []
    max_cols = 0
    for row in reader:
        cleaned = [_clean_ws(c) for c in row]
        if any(cleaned):
            max_cols = max(max_cols, len(cleaned))
            rows.append(cleaned)
    for r in rows:
        if len(r) < max_cols:
            r.extend([''] * (max_cols - len(r)))
    delim_label = {'\t': 'tsv', ';': 'csv(;)', '|': 'csv(|)'}.get(delim, 'csv')
    return rows, f'{delim_label}/{enc}'


def _normalize_header_token(raw_header: str) -> str:
    h = _clean_ws(raw_header).lower()
    h = re.sub(r'[^a-z0-9]+', ' ', h).strip()
    return h


def canonicalize_header(raw_header: str) -> str:
    """Fuzzy-map an arbitrary spreadsheet header to a canonical user import field."""
    norm = _normalize_header_token(raw_header)
    if not norm:
        return ''
    # Exact alias match
    for canon, aliases in _HEADER_ALIASES.items():
        if norm in aliases:
            return canon
    # Substring / prefix fuzzy fallback
    for canon, aliases in _HEADER_ALIASES.items():
        for alias in aliases:
            if len(alias) >= 4 and alias in norm:
                return canon
    return norm.replace(' ', '_')


def repair_email(raw_email: str) -> tuple[str, list[tuple[str, str, str]]]:
    """Repair common messy email formatting & domain typos. Returns (fixed_email, repairs)."""
    repairs: list[tuple[str, str, str]] = []
    original = raw_email or ''
    val = original.strip()

    # Strip surrounding quotes/angle brackets/trailing punctuation
    stripped = val.strip('"\'<> ,.;:')
    if stripped != val:
        repairs.append((val, stripped, 'Removed stray quotes/punctuation from email'))
        val = stripped

    # Remove spaces around @ and inside email
    no_space = re.sub(r'\s*@\s*', '@', val)
    no_space = re.sub(r'\s+', '', no_space)
    if no_space != val:
        repairs.append((val, no_space, 'Removed whitespace inside email address'))
        val = no_space

    # Lowercase
    lowered = val.lower()
    if lowered != val:
        repairs.append((val, lowered, 'Normalized email to lowercase'))
        val = lowered

    # Common domain typo fixes
    if '@' in val:
        local, domain = val.rsplit('@', 1)
        domain = domain.strip('.,;')
        if domain in _DOMAIN_TYPO_MAP:
            fixed_domain = _DOMAIN_TYPO_MAP[domain]
            fixed = f'{local}@{fixed_domain}'
            repairs.append((val, fixed, f'Fixed common email domain typo ({domain} -> {fixed_domain})'))
            val = fixed

    return val, repairs


def _is_privileged_role(raw_role: str) -> bool:
    cleaned = _clean_ws(raw_role).lower().replace('-', '_').replace(' ', '_')
    if not cleaned:
        return False
    return cleaned in BLOCKED_PRIVILEGED_ROLES or cleaned.endswith('_admin') or 'superadmin' in cleaned


def normalize_role(raw_role: str, default_role: str = 'student') -> tuple[str, str | None]:
    """Map messy role labels to safe canonical NexLab import roles (student, instructor, ta)."""
    safe_default = _ROLE_MAP.get((default_role or 'student').lower(), 'student')
    if safe_default not in ALLOWED_IMPORT_ROLES:
        safe_default = 'student'
    cleaned = _clean_ws(raw_role).lower()
    if not cleaned:
        return safe_default, None
    if _is_privileged_role(cleaned):
        return '__BLOCKED_PRIVILEGED__', (
            f'Blocked privileged role "{raw_role}": bulk CSV import only permits student, instructor, or ta.'
        )
    if cleaned in _ROLE_MAP:
        mapped = _ROLE_MAP[cleaned]
        if mapped != cleaned:
            return mapped, f'Normalized role "{raw_role}" -> "{mapped}"'
        return mapped, None
    return safe_default, f'Unrecognized role "{raw_role}"; defaulted to "{safe_default}"'


def _check_institution_quota(institution_id: str | int, incoming_students: int, incoming_instructors: int) -> dict[str, Any]:
    """Compare incoming counts against Institution plan student/instructor quotas."""
    try:
        from app.models.institution import Institution
        from app.models.user import User
        from app.institution.quota import get_plan_spec, get_plan_student_limit

        inst = Institution.query.get(str(institution_id)) if institution_id else None
        if not inst:
            return {'ok': True, 'plan': 'unknown', 'note': 'Institution record not found; skipped quota check.'}

        spec = get_plan_spec(inst.plan)
        custom = inst.get_custom_limits() if hasattr(inst, 'get_custom_limits') else {}
        student_quota = custom.get('students_limit') or get_plan_student_limit(inst.plan) or spec.get('students_default', 100)
        instructor_quota = custom.get('instructors_limit') or spec.get('instructors_limit', 10)

        current_students = User.query.filter_by(institution_id=inst.id, role='student', is_active=True).count()
        current_instructors = User.query.filter_by(institution_id=inst.id, role='instructor', is_active=True).count()

        students_after = current_students + incoming_students
        instructors_after = current_instructors + incoming_instructors
        students_ok = (student_quota is None or student_quota <= 0 or students_after <= int(student_quota))
        instructors_ok = (instructor_quota is None or instructor_quota <= 0 or instructors_after <= int(instructor_quota))

        return {
            'ok': bool(students_ok and instructors_ok),
            'plan': inst.plan or 'free',
            'student_quota': int(student_quota) if student_quota else None,
            'current_students': current_students,
            'incoming_students': incoming_students,
            'students_after': students_after,
            'students_exceeded': not students_ok,
            'instructor_quota': int(instructor_quota) if instructor_quota else None,
            'current_instructors': current_instructors,
            'incoming_instructors': incoming_instructors,
            'instructors_after': instructors_after,
            'instructors_exceeded': not instructors_ok,
        }
    except Exception as exc:
        log.warning('[csv_repair] quota check failed (non-fatal): %s', exc)
        return {'ok': True, 'note': f'Quota check unavailable: {exc}'}


def _synthesize_email_domain(institution_id: str | int) -> str:
    try:
        from app.models.institution import Institution
        inst = Institution.query.get(str(institution_id)) if institution_id else None
        if inst and inst.email_domain:
            return inst.email_domain.strip().lstrip('@').lower()
        if inst and inst.code:
            safe_code = re.sub(r'[^a-z0-9]', '', inst.code.lower()) or 'campus'
            return f'{safe_code}.edu'
    except Exception:
        pass
    return 'campus.nexlab.local'


def inspect_and_repair_spreadsheet(
    raw_bytes: bytes,
    filename: str,
    institution_id: str | int,
    default_role: str = 'student',
) -> dict[str, Any]:
    """
    Inspect, parse, canonicalize headers, repair rows, deduplicate, and check
    institution quotas for a messy CSV/TSV/TXT/XLSX/XLS bulk user upload.
    """
    default_role = _ROLE_MAP.get((default_role or 'student').lower(), 'student')
    try:
        rows, detected_format = parse_spreadsheet_rows(raw_bytes, filename)
    except Exception as exc:
        return {
            'status': 'error',
            'filename': filename,
            'error': f'Failed to parse spreadsheet: {exc}',
            'detected_format': 'unknown',
            'detected_headers': [],
            'mapped_headers': {},
            'total_rows': 0,
            'valid_rows_count': 0,
            'repaired_rows_count': 0,
            'invalid_rows_count': 0,
            'duplicate_rows_count': 0,
            'repairs_applied': [],
            'issues': [{'row': 0, 'error': f'Parse error: {exc}'}],
            'preview_rows': [],
            'cleaned_rows': [],
            'quota_check': {'ok': False, 'note': 'Parse failed'},
        }

    if len(rows) < 2:
        return {
            'status': 'error',
            'filename': filename,
            'error': 'Spreadsheet must contain a header row and at least one data row.',
            'detected_format': detected_format,
            'detected_headers': rows[0] if rows else [],
            'mapped_headers': {},
            'total_rows': 0,
            'valid_rows_count': 0,
            'repaired_rows_count': 0,
            'invalid_rows_count': 0,
            'duplicate_rows_count': 0,
            'repairs_applied': [],
            'issues': [{'row': 1, 'error': 'No data rows found below header row.'}],
            'preview_rows': [],
            'cleaned_rows': [],
            'quota_check': {'ok': True},
        }

    detected_headers = rows[0]
    mapped_headers: dict[str, str] = {}
    col_to_canon: list[str] = []
    for raw_h in detected_headers:
        canon = canonicalize_header(raw_h)
        mapped_headers[raw_h] = canon
        col_to_canon.append(canon)

    synth_domain = _synthesize_email_domain(institution_id)
    repairs_applied: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    cleaned_rows: list[dict[str, Any]] = []
    seen_emails: set[str] = set()
    repaired_row_indices: set[int] = set()
    duplicate_rows_count = 0
    invalid_rows_count = 0

    data_rows = rows[1:]
    for idx, row_vals in enumerate(data_rows, start=2):  # 1-indexed spreadsheet row (header=1)
        record: dict[str, str] = {}
        for col_i, canon_key in enumerate(col_to_canon):
            if not canon_key or col_i >= len(row_vals):
                continue
            val = _clean_ws(row_vals[col_i])
            if canon_key not in record or (not record[canon_key] and val):
                record[canon_key] = val

        # Repair name
        raw_name = record.get('name', '')
        name = _clean_ws(raw_name)
        if name != raw_name and raw_name:
            repairs_applied.append({'row': idx, 'field': 'name', 'before': raw_name, 'after': name, 'reason': 'Normalized whitespace'})
            repaired_row_indices.add(idx)

        roll_number = _clean_ws(record.get('roll_number', '')).upper()
        if roll_number != record.get('roll_number', '') and record.get('roll_number', ''):
            repairs_applied.append({'row': idx, 'field': 'roll_number', 'before': record['roll_number'], 'after': roll_number, 'reason': 'Trimmed and uppercased identifier'})
            repaired_row_indices.add(idx)

        # Repair email (or synthesize if roll_number exists)
        raw_email = record.get('email', '')
        email, email_repairs = repair_email(raw_email)
        for before, after, reason in email_repairs:
            repairs_applied.append({'row': idx, 'field': 'email', 'before': before, 'after': after, 'reason': reason})
            repaired_row_indices.add(idx)

        needs_review = False
        if not email and roll_number:
            safe_local = re.sub(r'[^a-z0-9._-]', '', roll_number.lower())
            if safe_local:
                email = f'{safe_local}@{synth_domain}'
                needs_review = True
                repairs_applied.append({
                    'row': idx,
                    'field': 'email',
                    'before': '',
                    'after': email,
                    'reason': f'Synthesized placeholder email from roll_number ({roll_number}); review before notifying user',
                })
                repaired_row_indices.add(idx)

        # Repair role (block privileged roles!)
        raw_role = record.get('role', '')
        role, role_reason = normalize_role(raw_role, default_role=default_role)
        if role == '__BLOCKED_PRIVILEGED__':
            invalid_rows_count += 1
            issues.append({'row': idx, 'error': role_reason, 'code': 'blocked_privileged_role'})
            continue
        if role_reason:
            repairs_applied.append({'row': idx, 'field': 'role', 'before': raw_role, 'after': role, 'reason': role_reason})
            repaired_row_indices.add(idx)

        # Repair phone
        raw_phone = record.get('phone', '')
        phone = re.sub(r'[^\d+]', '', raw_phone)[:15] if raw_phone else ''
        if raw_phone and phone != raw_phone:
            repairs_applied.append({'row': idx, 'field': 'phone', 'before': raw_phone, 'after': phone, 'reason': 'Stripped formatting characters from phone'})
            repaired_row_indices.add(idx)

        # Validate required fields
        if not name:
            invalid_rows_count += 1
            issues.append({'row': idx, 'error': 'Missing student/user name'})
            continue
        if not email or not _EMAIL_RE.match(email):
            invalid_rows_count += 1
            issues.append({'row': idx, 'error': f"Invalid or missing email: '{raw_email or ''}'"})
            continue

        # Deduplicate by lowercase email
        if email in seen_emails:
            duplicate_rows_count += 1
            issues.append({'row': idx, 'error': f"Duplicate email skipped: '{email}'"})
            continue
        seen_emails.add(email)

        if needs_review:
            issues.append({
                'row': idx,
                'error': f"Quarantined for review: placeholder email '{email}' synthesized from roll_number; supply real email before importing.",
                'code': 'needs_review',
            })

        cleaned_rows.append({
            'row': idx,
            'name': name,
            'email': email,
            'roll_number': roll_number or None,
            'department': _clean_ws(record.get('department', '')) or None,
            'batch': _clean_ws(record.get('batch', '')) or None,
            'section': _clean_ws(record.get('section', '')) or None,
            'role': role,
            'phone': phone or None,
            'needs_review': needs_review,
        })

    committable_rows = [r for r in cleaned_rows if not r.get('needs_review')]
    needs_review_count = len(cleaned_rows) - len(committable_rows)
    incoming_students = sum(1 for r in committable_rows if r.get('role') == 'student')
    incoming_instructors = sum(1 for r in committable_rows if r.get('role') in ('instructor', 'ta'))
    quota_check = _check_institution_quota(institution_id, incoming_students, incoming_instructors)

    return {
        'status': 'ready' if committable_rows else 'no_valid_rows',
        'filename': filename,
        'detected_format': detected_format,
        'detected_headers': detected_headers,
        'mapped_headers': mapped_headers,
        'total_rows': len(data_rows),
        'valid_rows_count': len(committable_rows),
        'needs_review_count': needs_review_count,
        'repaired_rows_count': len(repaired_row_indices),
        'invalid_rows_count': invalid_rows_count,
        'duplicate_rows_count': duplicate_rows_count,
        'repairs_applied': repairs_applied[:100],
        'issues': issues[:100],
        'preview_rows': cleaned_rows[:15],
        'cleaned_rows': cleaned_rows,
        'quota_check': quota_check,
    }


def _get_or_create_department(institution_id: str, dept_name: str):
    from app.extensions import db
    from app.models.academic import Department

    clean_name = _clean_ws(dept_name)
    if not clean_name:
        return None
    existing = Department.query.filter(
        Department.institution_id == institution_id,
        db.or_(
            Department.name.ilike(clean_name),
            Department.code.ilike(clean_name),
        ),
    ).first()
    if existing:
        return existing
    code = re.sub(r'[^A-Za-z0-9]', '', clean_name).upper()[:12] or 'DEPT'
    dept = Department(institution_id=institution_id, name=clean_name, code=code, is_active=True)
    db.session.add(dept)
    db.session.flush()
    return dept


def _get_or_create_active_year(institution_id: str):
    from datetime import datetime
    from app.extensions import db
    from app.models.academic import AcademicYear

    yr = AcademicYear.query.filter_by(institution_id=institution_id, is_active=True).first()
    if yr:
        return yr
    y = datetime.utcnow().year
    yr = AcademicYear(institution_id=institution_id, year_label=f'{y}-{y + 1}', is_active=True)
    db.session.add(yr)
    db.session.flush()
    return yr


def _get_or_create_batch(institution_id: str, batch_name: str, dept_id: str | None = None):
    from app.extensions import db
    from app.models.academic import Batch

    clean_name = _clean_ws(batch_name)
    if not clean_name:
        return None
    existing = Batch.query.filter(
        Batch.institution_id == institution_id,
        Batch.name.ilike(clean_name),
    ).first()
    if existing:
        return existing
    yr = _get_or_create_active_year(institution_id)
    batch = Batch(institution_id=institution_id, year_id=yr.id, name=clean_name, department_id=dept_id)
    db.session.add(batch)
    db.session.flush()
    return batch


def _get_or_create_section(institution_id: str, section_name: str, batch_id: str):
    from app.extensions import db
    from app.models.academic import Section

    clean_name = _clean_ws(section_name)[:10]
    if not clean_name:
        return None
    existing = Section.query.filter(
        Section.institution_id == institution_id,
        Section.batch_id == batch_id,
        Section.name.ilike(clean_name),
    ).first()
    if existing:
        return existing
    sec = Section(institution_id=institution_id, batch_id=batch_id, name=clean_name, is_active=True)
    db.session.add(sec)
    db.session.flush()
    return sec


def commit_cleaned_user_import(
    institution_id: str | int,
    actor_user_id: str | int,
    cleaned_rows: list[dict[str, Any]],
    default_role: str = 'student',
) -> dict[str, Any]:
    """
    Transactionally commit cleaned user rows into the database.
    - Blocks privileged role escalation (only student, instructor, ta allowed).
    - Quarantines rows flagged needs_review=True (never commits placeholder emails).
    - Performs targeted User.email lookup (no full-table scan).
    - Uses per-row SAVEPOINTs (db.session.begin_nested()) so one bad row never poisons the batch.
    - Returns a rollback manifest (batch_id + created_user_ids) and onboarding credential summary.
    - Writes a single canonical AuditLog entry after commit (no plaintext passwords in audit).
    """
    import bcrypt
    from sqlalchemy import func
    from app.extensions import db
    from app.institution.audit import write_audit
    from app.models.academic import SectionStudent
    from app.models.user import User

    inst_id = str(institution_id)
    actor_id = str(actor_user_id) if actor_user_id is not None else ''
    batch_id = f"IMP-{uuid.uuid4().hex[:10].upper()}"
    safe_default_role = _ROLE_MAP.get((default_role or 'student').lower(), 'student')
    if safe_default_role not in ALLOWED_IMPORT_ROLES:
        safe_default_role = 'student'

    if not isinstance(cleaned_rows, list) or not cleaned_rows:
        return {
            'batch_id': batch_id,
            'created_count': 0,
            'skipped_count': 0,
            'skipped_existing_count': 0,
            'skipped_needs_review': [],
            'skipped_privileged': [],
            'created_user_ids': [],
            'errors': ['No cleaned rows provided for import.'],
            'created_users_preview': [],
            'onboarding_credentials': [],
            'onboarding_instructions': '',
        }

    # Targeted email lookup — avoid full-table User.email scan
    batch_emails = sorted({
        _clean_ws(r.get('email')).lower()
        for r in cleaned_rows
        if isinstance(r, dict) and _clean_ws(r.get('email'))
    })
    existing_emails: set[str] = set()
    if batch_emails:
        existing_emails = {
            e[0].lower()
            for e in db.session.query(User.email).filter(
                func.lower(User.email).in_(batch_emails)
            ).all()
            if e[0]
        }

    candidates: list[tuple[dict[str, Any], str]] = []
    skipped_existing = 0
    skipped_needs_review: list[dict[str, Any]] = []
    skipped_privileged: list[dict[str, Any]] = []
    errors: list[str] = []

    for r in cleaned_rows:
        if not isinstance(r, dict):
            errors.append(f"Invalid row payload (expected object): {type(r).__name__}")
            continue
        row_num = r.get('row', '?')
        email = _clean_ws(r.get('email')).lower()
        if not email or not _EMAIL_RE.match(email):
            errors.append(f"Row {row_num}: invalid email '{email}'")
            continue

        # Never commit rows flagged needs_review (e.g. fabricated placeholder emails)
        if r.get('needs_review'):
            skipped_needs_review.append({
                'row': row_num,
                'name': _clean_ws(r.get('name')) or None,
                'email': email,
                'reason': 'Flagged needs_review (synthesized/unverified email); manual verification required before import.',
            })
            continue

        # Enforce role whitelist — never allow privilege escalation via CSV
        raw_role = str(r.get('role') or safe_default_role)
        role, role_reason = normalize_role(raw_role, default_role=safe_default_role)
        if role == '__BLOCKED_PRIVILEGED__' or role not in ALLOWED_IMPORT_ROLES:
            skipped_privileged.append({
                'row': row_num,
                'name': _clean_ws(r.get('name')) or None,
                'email': email,
                'attempted_role': raw_role,
                'reason': role_reason or f'Role "{raw_role}" is not permitted in bulk import.',
            })
            continue

        if email in existing_emails:
            skipped_existing += 1
            continue
        existing_emails.add(email)
        candidates.append((r, role))

    incoming_students = sum(1 for _, role in candidates if role == 'student')
    incoming_instructors = sum(1 for _, role in candidates if role in ('instructor', 'ta'))
    quota_check = _check_institution_quota(inst_id, incoming_students, incoming_instructors)

    created_users_preview: list[dict[str, Any]] = []
    created_user_ids: list[str] = []
    onboarding_credentials: list[dict[str, Any]] = []
    created_count = 0

    student_cap_left = (
        max(0, int(quota_check['student_quota']) - int(quota_check['current_students']))
        if quota_check.get('student_quota') else None
    )
    instructor_cap_left = (
        max(0, int(quota_check['instructor_quota']) - int(quota_check['current_instructors']))
        if quota_check.get('instructor_quota') else None
    )

    for r, role in candidates:
        name = _clean_ws(r.get('name'))
        email = _clean_ws(r.get('email')).lower()
        roll_number = (_clean_ws(r.get('roll_number')) or None)
        phone = (_clean_ws(r.get('phone')) or None)

        if not name:
            errors.append(f"Row {r.get('row', '?')}: missing name for {email}")
            continue
        if role == 'student' and student_cap_left is not None:
            if student_cap_left <= 0:
                errors.append(f"Quota reached: skipped student {email} (plan student limit reached).")
                continue
            student_cap_left -= 1
        elif role in ('instructor', 'ta') and instructor_cap_left is not None:
            if instructor_cap_left <= 0:
                errors.append(f"Quota reached: skipped {role} {email} (plan instructor limit reached).")
                continue
            instructor_cap_left -= 1

        try:
            temp_pw = secrets.token_urlsafe(12)
            pw_hash = bcrypt.hashpw(temp_pw.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            with db.session.begin_nested():
                dept = _get_or_create_department(inst_id, r['department']) if r.get('department') else None
                batch = _get_or_create_batch(inst_id, r['batch'], dept.id if dept else None) if r.get('batch') else None
                section = _get_or_create_section(inst_id, r['section'], batch.id) if (r.get('section') and batch) else None

                user = User(
                    institution_id=inst_id,
                    email=email,
                    password_hash=pw_hash,
                    full_name=name,
                    role=role,
                    roll_number=roll_number if role == 'student' else None,
                    staff_id=roll_number if role != 'student' else None,
                    department_id=dept.id if dept else None,
                    phone=phone[:15] if phone else None,
                    is_active=True,
                    must_change_password=True,
                    status='active',
                )
                db.session.add(user)
                db.session.flush()

                if role == 'student' and section is not None:
                    db.session.add(SectionStudent(section_id=section.id, student_id=user.id))

            created_count += 1
            created_user_ids.append(user.id)
            onboarding_credentials.append({
                'user_id': user.id,
                'email': user.email,
                'name': user.full_name,
                'role': user.role,
                'temp_password': temp_pw,
                'must_change_password': True,
            })
            if len(created_users_preview) < 15:
                created_users_preview.append({
                    'id': user.id,
                    'name': user.full_name,
                    'email': user.email,
                    'role': user.role,
                    'roll_number': user.roll_number or user.staff_id,
                    'department': dept.name if dept else None,
                    'batch': batch.name if batch else None,
                    'section': section.name if section else None,
                })
        except Exception as exc:
            errors.append(f"Row {r.get('row', '?')} ({email}): {exc}")

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        log.error('[csv_repair] commit failed: %s', exc)
        return {
            'batch_id': batch_id,
            'created_count': 0,
            'skipped_count': skipped_existing + len(skipped_needs_review) + len(skipped_privileged),
            'skipped_existing_count': skipped_existing,
            'skipped_needs_review': skipped_needs_review,
            'skipped_privileged': skipped_privileged,
            'created_user_ids': [],
            'errors': [f'Database commit failed: {exc}'],
            'created_users_preview': [],
            'onboarding_credentials': [],
            'onboarding_instructions': '',
        }

    # Single canonical audit log entry written AFTER commit (no plaintext passwords!)
    if created_count > 0 or skipped_privileged:
        write_audit(
            actor_id or None,
            inst_id,
            'bulk_import_users',
            'bulk_import_batch',
            batch_id,
            {
                'batch_id': batch_id,
                'default_role': safe_default_role,
                'created_count': created_count,
                'created_user_ids': created_user_ids,
                'skipped_existing_count': skipped_existing,
                'skipped_needs_review_count': len(skipped_needs_review),
                'skipped_privileged_count': len(skipped_privileged),
                'errors_count': len(errors),
            },
            module='users',
            severity='high',
            commit=True,
        )

    onboarding_instructions = (
        f"Batch {batch_id}: {created_count} accounts created with unique temporary passwords "
        "and must_change_password=True. Distribute the returned onboarding_credentials securely "
        "or instruct users to use the Forgot Password flow. Store batch_id for rollback if needed."
        if created_count > 0
        else 'No new accounts were created.'
    )

    return {
        'batch_id': batch_id,
        'created_count': created_count,
        'skipped_count': skipped_existing + len(skipped_needs_review) + len(skipped_privileged),
        'skipped_existing_count': skipped_existing,
        'skipped_needs_review': skipped_needs_review[:50],
        'skipped_needs_review_count': len(skipped_needs_review),
        'skipped_privileged': skipped_privileged[:50],
        'skipped_privileged_count': len(skipped_privileged),
        'created_user_ids': created_user_ids,
        'errors': errors[:50],
        'created_users_preview': created_users_preview,
        'onboarding_credentials': onboarding_credentials,
        'onboarding_instructions': onboarding_instructions,
        'quota_check': quota_check,
    }
