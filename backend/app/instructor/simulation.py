"""
Instructor — Simulation Upload & Serve
Instructors upload custom HTML simulations (single or multi-file zip).
These render in a resizable iframe panel inside the student's session.
"""
import os, uuid, zipfile, json, shutil
from flask import Blueprint, request, jsonify, g, send_from_directory, current_app, make_response
from werkzeug.utils import secure_filename
from app.auth.utils import require_role, require_auth
from app.extensions import db
from app.models.experiment import Experiment

simulation_bp = Blueprint('instructor_simulation', __name__)

ALLOWED_EXTENSIONS = {'html', 'css', 'js', 'png', 'jpg', 'svg', 'zip'}
SIMULATION_DIR     = os.path.join(os.path.dirname(__file__), '..', '..', 'simulations')


def _sim_dir(exp_id: str) -> str:
    safe_id = secure_filename(str(exp_id or ''))
    if not safe_id:
        raise ValueError('Invalid experiment id')
    base = os.path.realpath(SIMULATION_DIR)
    os.makedirs(base, exist_ok=True)
    path = os.path.realpath(os.path.join(base, safe_id))
    if os.path.commonpath([base, path]) != base:
        raise ValueError('Invalid simulation directory')
    os.makedirs(path, exist_ok=True)
    return path


def _clear_dir(directory: str) -> None:
    for entry in os.listdir(directory):
        full = os.path.join(directory, entry)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full)
        else:
            os.remove(full)


def _allowed(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ══════════════════════════════════════════════════════════════════
# UPLOAD AI PROMPT
# ══════════════════════════════════════════════════════════════════

@simulation_bp.route('/experiments/<exp_id>/simulation/prompt', methods=['GET'])
@require_role('instructor', 'institution_admin')
def get_simulation_prompt(exp_id):
    """
    Returns the pre-written AI prompt that instructors paste into
    ChatGPT/Claude to get a simulation HTML that fits the platform's
    iframe panel (600×400, self-contained, no external deps).
    """
    from app.instructor.routes import _require_instructor_experiment
    exp = _require_instructor_experiment(exp_id)
    if not exp:
        return jsonify({'error': 'Experiment not found'}), 404

    prompt = f"""You are creating a standalone educational simulation for a virtual lab platform.

Experiment: {exp.title}
Problem: {exp.problem_statement or exp.aim or 'General programming experiment'}

REQUIREMENTS (follow exactly):
1. Output a SINGLE self-contained HTML file (or a zip of HTML + CSS + JS)
2. All CSS and JavaScript must be INLINE or in the same zip — NO external CDN links
3. Target viewport: 600px wide × 400px tall — design for this size
4. Must work in an iframe (no window.top access, no alerts/confirm dialogs)
5. Use only vanilla HTML/CSS/JavaScript — NO React, Vue, Angular
6. The simulation must visually demonstrate the experiment concept
7. Include interactive elements if possible (buttons, sliders, step-through)
8. Background color: #0f0f23 (dark), text color: #e2e8f0 (light)
9. Primary accent color: #6366f1 (indigo)
10. If multi-file: include an index.html as the entry point

Upload the output to the platform's simulation uploader.
The simulation will auto-resize to fill the available panel."""

    return jsonify({
        'experiment_title': exp.title,
        'prompt': prompt,
        'instructions': (
            'Copy the prompt above, paste into ChatGPT or Claude, '
            'then upload the returned HTML file (or zip) below.'
        ),
    }), 200


# ══════════════════════════════════════════════════════════════════
# UPLOAD SIMULATION
# ══════════════════════════════════════════════════════════════════

@simulation_bp.route('/experiments/<exp_id>/simulation/upload', methods=['POST'])
@require_role('instructor', 'institution_admin')
def upload_simulation(exp_id):
    """
    Upload a simulation file.
    Accepts: single .html file OR .zip archive.
    The zip must contain index.html at root.
    """
    from app.instructor.routes import _require_instructor_experiment
    exp = _require_instructor_experiment(exp_id)
    if not exp:
        return jsonify({'error': 'Experiment not found'}), 404

    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if not file.filename:
        return jsonify({'error': 'Empty filename'}), 400

    if not _allowed(file.filename):
        return jsonify({'error': f'Only {ALLOWED_EXTENSIONS} are allowed'}), 400

    import uuid as _uuid
    sim_dir = _sim_dir(exp_id)
    filename = secure_filename(file.filename)
    ext      = filename.rsplit('.', 1)[1].lower()

    # Stage and validate in an isolated sibling directory before touching live assets
    parent_dir = os.path.dirname(sim_dir)
    stage_dir = os.path.join(parent_dir, f'.stage_{exp_id}_{_uuid.uuid4().hex}')
    backup_dir = os.path.join(parent_dir, f'.backup_{exp_id}_{_uuid.uuid4().hex}')
    os.makedirs(stage_dir, exist_ok=True)

    try:
        if ext == 'zip':
            # Extract zip safely with Zip Slip, zip-bomb, and nested-zip protection
            zip_path = os.path.join(stage_dir, filename)
            file.save(zip_path)
            MAX_ZIP_FILES = 50
            MAX_ZIP_TOTAL_BYTES = 25 * 1024 * 1024
            ZIP_INNER_ALLOWED = ALLOWED_EXTENSIONS - {'zip'}
            base_real = os.path.realpath(stage_dir)
            try:
                with zipfile.ZipFile(zip_path, 'r') as zf:
                    infos = [i for i in zf.infolist() if not i.is_dir()]
                    if len(infos) > MAX_ZIP_FILES:
                        return jsonify({'error': f'Zip contains too many files (max {MAX_ZIP_FILES})'}), 400
                    total_uncompressed = 0
                    for info in infos:
                        if info.filename.startswith('/') or '..' in info.filename.replace('\\', '/').split('/'):
                            return jsonify({'error': f'Unsafe path in zip: {info.filename}'}), 400
                        member_ext = info.filename.rsplit('.', 1)[-1].lower() if '.' in info.filename else ''
                        if member_ext not in ZIP_INNER_ALLOWED:
                            return jsonify({'error': f'Zip contains disallowed file: {info.filename}'}), 400
                        total_uncompressed += info.file_size
                        if total_uncompressed > MAX_ZIP_TOTAL_BYTES:
                            return jsonify({'error': 'Uncompressed zip size exceeds 25 MB limit'}), 400
                        dest = os.path.realpath(os.path.join(base_real, info.filename))
                        if os.path.commonpath([base_real, dest]) != base_real:
                            return jsonify({'error': f'Unsafe path in zip: {info.filename}'}), 400
                    actual_bytes_written = 0
                    for info in infos:
                        dest = os.path.realpath(os.path.join(base_real, info.filename))
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        with zf.open(info, 'r') as src, open(dest, 'wb') as dst:
                            while True:
                                chunk = src.read(65536)
                                if not chunk:
                                    break
                                actual_bytes_written += len(chunk)
                                if actual_bytes_written > MAX_ZIP_TOTAL_BYTES:
                                    return jsonify({'error': 'Uncompressed zip size exceeds 25 MB limit'}), 400
                                dst.write(chunk)
            except zipfile.BadZipFile:
                return jsonify({'error': 'Invalid zip archive'}), 400
            finally:
                if os.path.exists(zip_path):
                    os.remove(zip_path)

            # Verify index.html exists before swapping
            if not os.path.exists(os.path.join(stage_dir, 'index.html')):
                return jsonify({'error': 'Zip must contain index.html at root'}), 400

            entry = 'index.html'
            files_extracted = sorted(os.listdir(stage_dir))
        else:
            if ext != 'html':
                return jsonify({'error': 'Single-file simulation upload must be an .html file (use .zip for multi-asset bundles).'}), 400
            file.save(os.path.join(stage_dir, 'index.html'))
            entry  = 'index.html'
            files_extracted = ['index.html']

        # Atomic swap + DB metadata commit before removing backup_dir
        had_previous = os.path.exists(sim_dir)
        try:
            if had_previous:
                os.replace(sim_dir, backup_dir)
            os.replace(stage_dir, sim_dir)
            exp.simulation_entry  = entry
            exp.simulation_files  = json.dumps(files_extracted)
            db.session.commit()
        except Exception:
            db.session.rollback()
            if os.path.exists(sim_dir) and had_previous and os.path.exists(backup_dir):
                shutil.rmtree(sim_dir, ignore_errors=True)
            if had_previous and os.path.exists(backup_dir) and not os.path.exists(sim_dir):
                os.replace(backup_dir, sim_dir)
            raise
        else:
            if os.path.exists(backup_dir):
                shutil.rmtree(backup_dir, ignore_errors=True)
    finally:
        if os.path.exists(stage_dir):
            shutil.rmtree(stage_dir, ignore_errors=True)

    return jsonify({
        'message':         'Simulation uploaded successfully',
        'entry_point':     entry,
        'files_extracted': files_extracted,
        'preview_url':     f'/api/instructor/experiments/{exp_id}/simulation/preview',
    }), 201


# ══════════════════════════════════════════════════════════════════
# SERVE / PREVIEW
# ══════════════════════════════════════════════════════════════════

@simulation_bp.route('/experiments/<exp_id>/simulation/preview', methods=['GET'])
@require_role('instructor', 'institution_admin')
def preview_simulation(exp_id):
    """Serve the simulation's index.html for instructor preview."""
    from app.instructor.routes import _require_instructor_experiment
    if not _require_instructor_experiment(exp_id):
        return jsonify({'error': 'Experiment not found'}), 404
    sim_dir = _sim_dir(exp_id)
    if not os.path.exists(os.path.join(sim_dir, 'index.html')):
        return jsonify({'error': 'No simulation uploaded for this experiment'}), 404
    resp = make_response(send_from_directory(sim_dir, 'index.html'))
    resp.headers['Content-Security-Policy'] = "sandbox allow-scripts; default-src 'self' 'unsafe-inline' data: blob:;"
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


@simulation_bp.route('/experiments/<exp_id>/simulation/asset/<path:filename>', methods=['GET'])
@require_auth
def serve_simulation_asset(exp_id, filename):
    """Serve simulation assets (CSS, JS, images) to authorized users."""
    exp = Experiment.query.get_or_404(exp_id)
    if g.role != 'platform_admin':
        if not g.institution_id or exp.institution_id != g.institution_id:
            return jsonify({'error': 'Access denied'}), 403
        if g.role == 'instructor':
            from app.instructor.routes import _require_instructor_experiment
            if not _require_instructor_experiment(exp_id):
                return jsonify({'error': 'Access denied'}), 403
        elif g.role == 'student':
            if not exp.is_published:
                return jsonify({'error': 'Access denied'}), 403
            from app.models.academic import SectionStudent, SectionSubject
            enrolled = (
                db.session.query(SectionStudent.id)
                .join(SectionSubject, SectionSubject.section_id == SectionStudent.section_id)
                .filter(
                    SectionStudent.student_id == g.user_id,
                    SectionSubject.subject_id == exp.subject_id,
                    SectionSubject.institution_id == g.institution_id,
                )
                .first()
            )
            if not enrolled:
                return jsonify({'error': 'Access denied'}), 403
        elif g.role != 'institution_admin':
            return jsonify({'error': 'Access denied'}), 403

    if not filename or '\x00' in filename or '\\' in filename or filename.startswith('/'):
        return jsonify({'error': 'Asset not found'}), 404
    parts = [p for p in filename.split('/') if p]
    if not parts or any(p in ('.', '..') for p in parts):
        return jsonify({'error': 'Asset not found'}), 404
    rel_path = '/'.join(parts)
    sim_dir = os.path.realpath(_sim_dir(exp_id))
    target = os.path.realpath(os.path.join(sim_dir, rel_path))
    if not os.path.isdir(sim_dir) or os.path.commonpath([sim_dir, target]) != sim_dir or not os.path.isfile(target):
        return jsonify({'error': 'Asset not found'}), 404
    resp = make_response(send_from_directory(sim_dir, rel_path))
    resp.headers['Content-Security-Policy'] = "sandbox allow-scripts; default-src 'self' 'unsafe-inline' data: blob:;"
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


@simulation_bp.route('/experiments/<exp_id>/simulation', methods=['GET'])
@require_role('instructor', 'institution_admin')
def simulation_info(exp_id):
    """Get simulation status for an experiment."""
    from app.instructor.routes import _require_instructor_experiment
    exp = _require_instructor_experiment(exp_id)
    if not exp:
        return jsonify({'error': 'Experiment not found'}), 404
    sim_dir = _sim_dir(exp_id)
    has_sim = os.path.exists(os.path.join(sim_dir, 'index.html'))

    return jsonify({
        'has_simulation':  has_sim,
        'entry_point':     exp.simulation_entry if has_sim else None,
        'files':           json.loads(exp.simulation_files) if exp.simulation_files else [],
        'preview_url':     f'/api/instructor/experiments/{exp_id}/simulation/preview' if has_sim else None,
    }), 200


@simulation_bp.route('/experiments/<exp_id>/simulation', methods=['DELETE'])
@require_role('instructor', 'institution_admin')
def delete_simulation(exp_id):
    """Remove uploaded simulation."""
    from app.instructor.routes import _require_instructor_experiment
    exp = _require_instructor_experiment(exp_id)
    if not exp:
        return jsonify({'error': 'Experiment not found'}), 404
    sim_dir = _sim_dir(exp_id)

    _clear_dir(sim_dir)

    exp.simulation_entry = None
    exp.simulation_files = None
    db.session.commit()
    return jsonify({'message': 'Simulation deleted'}), 200
