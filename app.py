import os
import json
import sqlite3
import urllib.request
import urllib.error
from urllib.parse import urlparse, urlencode
import threading
import time
import xml.etree.ElementTree as ET
import base64
import io
import re
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, wait as _wait_futures
from datetime import datetime
from flask import Flask, send_from_directory, jsonify, request, g, has_request_context
from flask_cors import CORS
from tools.claude_cli import ClaudeGateway, get_gateway, set_gateway
from tools.claude_cli.audit import DecisionCache, SqliteAuditSink, init_audit_tables
from tools.claude_cli.context import ExamStore
from tools.claude_cli.handlers import AppHooks
from tools.claude_cli.jobs import init_job_tables
from tools.exam_builder.source_graph import init_source_tables
from tools.single_flight import SingleFlight
from tools.claude_cli.routes import admin_denied, admin_required, create_blueprint
from tools.claude_cli.security import admin_token_required

# =============================================================================
# SQLite storage layer (schema, connection, seed data)
# =============================================================================

DB_FILE = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'govos.db')

# Exam ids written by an earlier build that are known to mean a current exam. Only a
# documented, certain association belongs here — never a guess.
LEGACY_EXAM_ID_ALIASES = {
    'ssc-cgl-2026': 'exam-ssc-cgl-2026',
}

def get_db_connection():
    """Get a connection to the local SQLite database.

    A writer that finds the database locked waits up to 30 s for it (the default is 5 s): the
    hourly refresh, the job queue and request handlers all write, and a brief overlap used to
    surface as a 500 "database is locked" instead of a short wait."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.row_factory = sqlite3.Row
    # A connection opened for a request is closed when the request ends, whatever happened in it
    # (_close_request_connections). A route that raised before its own close() used to keep its write
    # transaction open, so the next write waited out the lock and failed: one re-sent attempt
    # ("UNIQUE constraint failed") turned the following profile save into "database is locked".
    if has_request_context():
        if not hasattr(g, '_govos_conns'):
            g._govos_conns = []
        g._govos_conns.append(conn)
    return conn

def init_database():
    """Create all necessary schema tables in govos.db if they don't already exist."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Users / Candidate Profiles
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT NOT NULL DEFAULT 'Candidate',
            target_post_id TEXT DEFAULT 'post-aso-css',
            target_exam_id TEXT DEFAULT 'exam-ssc-cgl-2026',
            category TEXT DEFAULT 'UR (Unreserved)',
            qualification TEXT DEFAULT 'Graduation Degree',
            dob TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 2. Study Module Progress (Checklist & completion tracking)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS study_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            module_id TEXT NOT NULL,
            post_id TEXT,
            stage TEXT,
            is_completed INTEGER DEFAULT 1,
            completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, module_id)
        )
    ''')

    # 3. CBT Mock Test & Practice Results
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS mock_attempts (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            exam_id TEXT NOT NULL,
            topic_id TEXT,
            subject TEXT,
            score REAL NOT NULL,
            total_marks REAL NOT NULL,
            correct_count INTEGER NOT NULL,
            incorrect_count INTEGER NOT NULL,
            unattempted_count INTEGER NOT NULL,
            time_taken_seconds INTEGER DEFAULT 0,
            attempted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            details_json TEXT
        )
    ''')

    # 4. Bookmarked Resources & Direct Documents
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bookmarked_resources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            resource_id TEXT NOT NULL,
            title TEXT,
            resource_type TEXT,
            url TEXT,
            bookmarked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, resource_id)
        )
    ''')

    # 5. Candidate Study Notes
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS candidate_notes (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            title TEXT,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 6. Audit & Discrepancy Reports
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS audit_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            description TEXT,
            status TEXT DEFAULT 'PENDING_REVIEW',
            submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 7. Candidate Tracked Exams ("My Exam Timeline")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tracked_exams (
            user_id TEXT NOT NULL,
            exam_id TEXT NOT NULL,
            tracked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, exam_id)
        )
    ''')

    # 8. Personalized Notification Preferences
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS notification_preferences (
            user_id TEXT PRIMARY KEY,
            channels_json TEXT NOT NULL,
            contact_json TEXT NOT NULL,
            subscriptions_json TEXT NOT NULL,
            schedule_json TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 9. Candidate Notifications Queue & History
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS candidate_notifications (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            exam_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            channels_json TEXT,
            action_type TEXT,
            action_payload TEXT,
            priority TEXT DEFAULT 'NORMAL',
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 10. Live Source Research — one row per discovery run
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS research_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT 'OFFICIAL',
            exam_id TEXT,
            answer TEXT,
            result_count INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 11. Live Source Research — individual results awaiting human review
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS research_findings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            title TEXT,
            url TEXT NOT NULL,
            snippet TEXT,
            trust_level TEXT NOT NULL DEFAULT 'UNVERIFIED',
            score REAL DEFAULT 0,
            published_date TEXT,
            extracted_text TEXT,
            review_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (run_id) REFERENCES research_runs(id)
        )
    ''')

    # 12. Field-level facts extracted from research_findings (RESEARCH_VALIDATION_DESIGN.md).
    #     One row = one candidate value for one field of one exam, from one source. This is
    #     a validation/evidence layer between discovery findings and the existing human promote
    #     gate -- it never publishes to GovOS on its own. Statuses are the fact lifecycle
    #     (pending|validated|conflicting|rejected|approved), distinct from a finding's
    #     review_status. The shape maps 1:1 to a future Firestore document if ever needed.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS research_facts (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            finding_id      INTEGER NOT NULL,
            run_id          INTEGER,
            exam_id         TEXT,
            exam_name       TEXT,
            field           TEXT NOT NULL,
            raw_value       TEXT,
            value           TEXT,
            value_type      TEXT NOT NULL DEFAULT 'TEXT',
            source_url      TEXT NOT NULL,
            source_title    TEXT,
            source_type     TEXT NOT NULL DEFAULT 'LOW',
            evidence        TEXT,
            extraction_rule TEXT,
            confidence      REAL DEFAULT 0,
            status          TEXT NOT NULL DEFAULT 'pending',
            validation_notes TEXT,
            conflict_group  TEXT,
            retrieved_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reviewed_at     TIMESTAMP,
            FOREIGN KEY (finding_id) REFERENCES research_findings(id),
            FOREIGN KEY (run_id)     REFERENCES research_runs(id)
        )
    ''')
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_research_facts_conflict ON research_facts(conflict_group)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_research_facts_status ON research_facts(status)")

    # Claude CLI integration (CLAUDE_CLI_INTEGRATION.md). A discovery run records the job that made it
    # and the manifest of what Claude proposed and what the server rejected; each finding keeps the
    # deterministic checks that were run on it. Runs made by the search provider that preceded this
    # keep every finding untouched and are labelled LEGACY_SEARCH.
    for _table, _column in (('research_runs', 'engine'), ('research_runs', 'job_id'),
                            ('research_runs', 'manifest_json'), ('research_findings', 'meta_json')):
        if _column not in {r[1] for r in cursor.execute(f'PRAGMA table_info({_table})')}:
            cursor.execute(f'ALTER TABLE {_table} ADD COLUMN {_column} TEXT')
    cursor.execute("UPDATE research_runs SET engine = 'LEGACY_SEARCH' WHERE engine IS NULL")
    init_job_tables(conn)       # claude_jobs, claude_job_events
    init_audit_tables(conn)     # claude_invocations, claude_decision_cache
    init_source_tables(conn)    # source_discovery_runs (authority source discovery, an audit record)

    # Insert default primary user if not exists
    cursor.execute('SELECT id FROM users WHERE id = ?', ('default-candidate',))
    if not cursor.fetchone():
        cursor.execute('''
            INSERT INTO users (id, username, target_post_id, target_exam_id, category, qualification)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', ('default-candidate', 'Candidate', '', '', '', ''))
    # A new database invents nothing about the candidate: no post, exam, category or qualification, and no
    # tracked exam. It used to seed SSC CGL as tracked -- again whenever the candidate had untracked every
    # exam -- and the app adopted that list, so every candidate "tracked" SSC CGL. An existing database
    # keeps the rows it already holds.

    # --- live resources: link health, feed caches, verifier-added entries ---
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS resource_link_health (
            url TEXT PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'PENDING',
            http_code INTEGER DEFAULT 0,
            checked_at TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS live_feed_cache (
            cache_key TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            error TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS syllabus_revisions (
            id TEXT PRIMARY KEY,
            exam_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            topic_id TEXT,
            topic_json TEXT,
            note TEXT,
            notice_title TEXT,
            notice_url TEXT,
            notice_date TEXT,
            applied_at TEXT NOT NULL,
            applied_by TEXT NOT NULL,
            retired INTEGER NOT NULL DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS resource_additions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            subject TEXT NOT NULL,
            resource_format TEXT NOT NULL,
            author TEXT,
            description TEXT,
            added_at TEXT NOT NULL,
            added_from TEXT NOT NULL,
            finding_id INTEGER,
            retired INTEGER NOT NULL DEFAULT 0
        )
    ''')

    # A verifier-added resource belongs to ONE exam. Before this column every addition was shown in every
    # exam's library (a TGPSC link would have appeared under SSC and UPSC). The additions that existed then
    # all concern SSC (the library the feature was built for; three are test entries), so they stay with it.
    if 'exam_id' not in {r[1] for r in cursor.execute('PRAGMA table_info(resource_additions)')}:
        cursor.execute('ALTER TABLE resource_additions ADD COLUMN exam_id TEXT')
    cursor.execute("UPDATE resource_additions SET exam_id = 'exam-ssc-cgl-2026' WHERE exam_id IS NULL")

    # 13. Candidate Behavioral Interactions (Time-Decayed BPR)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_interactions (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            target_type TEXT NOT NULL,
            exam_id TEXT,
            category_tag TEXT,
            timestamp INTEGER NOT NULL,
            metadata_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_user_interactions_user_time 
        ON user_interactions(user_id, timestamp DESC)
    ''')

    # 14. Universal Canonical Exam Fact Overlays (Phase 1)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS exam_fact_overlays (
            id TEXT PRIMARY KEY,
            exam_id TEXT NOT NULL,
            cycle TEXT NOT NULL,
            domain TEXT NOT NULL,
            target_id TEXT,
            target_scope_json TEXT,
            kind TEXT NOT NULL,
            value_json TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            status TEXT NOT NULL,
            supersedes_id TEXT,
            previous_value_json TEXT,
            effective_date TEXT,
            conflict_note TEXT,
            created_at TEXT NOT NULL,
            created_by TEXT NOT NULL,
            retired INTEGER NOT NULL DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_exam_fact_overlays_lookup
        ON exam_fact_overlays(exam_id, cycle, domain, retired)
    ''')

    # 15. Runtime Exam Registry (Phase 3): the runtime home for machine-acquired exams. One row
    #     per (exam_id, cycle); only a gate-PASS, contract-valid exam is ever published here.
    #     Authored exams stay in src/data.ts and are never duplicated or overwritten.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS exam_registry (
            exam_id TEXT NOT NULL,
            cycle TEXT NOT NULL,
            authority_name TEXT NOT NULL,
            authority_domain TEXT NOT NULL,
            official_name TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            gate_decision TEXT NOT NULL,
            published INTEGER NOT NULL DEFAULT 0,
            exam_json TEXT NOT NULL,
            record_json TEXT NOT NULL,
            completeness_json TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            retired INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (exam_id, cycle)
        )
    ''')


    # ---------------------------------------------------------------- exam-id migration
    # Practice history is scoped by exam_id, so an attempt carrying an id that matches no exam
    # would simply disappear from every exam's history. One short id was written by an earlier
    # build of the Application Practice Simulator and the SSC engine; it is a *known* alias for
    # SSC CGL, not a guess, so those rows are corrected in place. Idempotent, nothing deleted.
    # An attempt whose exam cannot be known is never reassigned - it is left alone and reported
    # below for a human to decide.
    for legacy_id, canonical_id in LEGACY_EXAM_ID_ALIASES.items():
        cursor.execute('UPDATE mock_attempts SET exam_id = ? WHERE exam_id = ?', (canonical_id, legacy_id))
        if cursor.rowcount:
            print(f"[SQLite] Practice history: {cursor.rowcount} attempt(s) moved from '{legacy_id}' to '{canonical_id}'.")

    for row in cursor.execute(
        "SELECT exam_id, COUNT(*) FROM mock_attempts WHERE exam_id NOT LIKE 'exam-%' GROUP BY exam_id"
    ).fetchall():
        print(f"[SQLite] REVIEW: {row[1]} practice attempt(s) carry exam_id '{row[0]}', which matches "
              f"no exam in the register. Left unchanged - assign deliberately.")

    conn.commit()
    conn.close()
    print(f"[SQLite] Database initialized at: {DB_FILE}")


# =============================================================================
# Flask application
# =============================================================================

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DIST_DIR = os.path.join(BASE_DIR, 'dist')

# No Flask static folder. It used to be `dist/`, or the repository root when `dist/` was missing (a fresh
# clone: dist/ is gitignored), so /static/.env, /static/govos.db and /static/app.py were downloadable,
# and the catch-all route below did the same at /.env. The built frontend is one self-contained
# dist/index.html; only files inside dist/ are ever served (`_serve_frontend`).
app = Flask(__name__, static_folder=None)


@app.teardown_request
def _close_request_connections(_exc=None):
    """Close -- and so roll back anything uncommitted on -- every connection this request opened."""
    for conn in getattr(g, '_govos_conns', []):
        try:
            conn.close()
        except Exception:
            pass
    g._govos_conns = []
# The API serves GovOS's own pages (same origin in production, the Vite proxy in development). It is
# not a public API, so cross-origin access is limited to this machine: a web page on another origin
# can not make the browser call the admin or Claude endpoints.
CORS(app, origins=[r'^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$'])
# No request body may exceed 16 MB (Flask answers 413). The largest legitimate one is a scorecard of up
# to 8 MB sent as base64 in JSON (~11 MB); with no cap, sync-all and results/parse read any size into memory.
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024


def _int_arg(name, default, lo, hi):
    """A numeric query argument, clamped; a non-number is the default, never a 500."""
    try:
        value = int(request.args.get(name) or default)
    except (TypeError, ValueError):
        value = default
    return max(lo, min(hi, value))

# Ensure database tables exist on server startup
init_database()

# --- Static File Serving ---

@app.route('/')
def serve_index():
    return _serve_frontend('')

# NOTE: GovOS deliberately stores no study material. Every PDF and video in the
# Resource Library is a link to the official publisher's own server, so there is no
# /resources/<file> route to serve. Question banks are the only content GovOS holds,
# and each question cites the official document it was written from.

# --- SQLite REST API Endpoints ---

@app.route('/api/sqlite/status', methods=['GET'])
def get_sqlite_status():
    """Check SQLite database connectivity and row counts across all tables."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM users")
        user_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM study_progress WHERE is_completed = 1")
        progress_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM mock_attempts")
        mock_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM bookmarked_resources")
        bookmark_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM candidate_notes")
        notes_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM tracked_exams")
        tracked_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM candidate_notifications")
        notif_count = cursor.fetchone()[0]
        
        conn.close()
        
        file_size_bytes = os.path.getsize(DB_FILE) if os.path.exists(DB_FILE) else 0
        
        return jsonify({
            "status": "connected",
            "db_type": "SQLite 3",
            "db_file": DB_FILE,
            "db_size_kb": round(file_size_bytes / 1024, 2),
            "stats": {
                "users": user_count,
                "completed_modules": progress_count,
                "mock_attempts": mock_count,
                "bookmarks": bookmark_count,
                "notes": notes_count,
                "tracked_exams": tracked_count,
                "notifications": notif_count
            }
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/sqlite/profile', methods=['GET', 'POST'])
def handle_profile():
    """Get or update candidate profile and target post in SQLite."""
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'GET':
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return jsonify({
                "id": row["id"],
                "username": row["username"],
                "target_post_id": row["target_post_id"],
                "target_exam_id": row["target_exam_id"],
                "category": row["category"],
                "qualification": row["qualification"],
                "dob": row["dob"]
            })
        return jsonify({"id": user_id, "target_post_id": "post-aso-css"}), 404

    elif request.method == 'POST':
        data = request.get_json(silent=True) or {}
        updated = _upsert_profile(cursor, user_id, data)
        conn.commit()
        conn.close()
        return jsonify({"status": "saved", "user_id": user_id, "updated": updated,
                        "target_post_id": data.get('target_post_id')})


#: The profile fields a client may set. A field absent from a request is left as stored.
_PROFILE_FIELDS = ('username', 'target_post_id', 'target_exam_id', 'category', 'qualification', 'dob')


def _upsert_profile(cursor, user_id, data):
    """Write only the profile fields the request carries; return their names.

    Every absent field used to be written as an SSC CGL default: the frontend saves the target post on its
    own and the category and qualification on their own, so choosing a post reset the stored category to
    "UR (Unreserved)" and the qualification to "Bachelor Degree", and saving the profile reset the post to
    "post-aso-css". A legacy exam id is written as its canonical id."""
    present = {k: data[k] for k in _PROFILE_FIELDS if k in data and data[k] is not None}
    if 'target_exam_id' in present:
        present['target_exam_id'] = LEGACY_EXAM_ID_ALIASES.get(present['target_exam_id'], present['target_exam_id'])
    exists = cursor.execute('SELECT 1 FROM users WHERE id = ?', (user_id,)).fetchone()
    if not exists:
        row = {k: '' for k in _PROFILE_FIELDS}
        row['username'] = 'Candidate'
        row.update(present)
        cursor.execute('INSERT INTO users (id, username, target_post_id, target_exam_id, category, qualification, dob, '
                       'updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)',
                       (user_id, *(row[k] for k in _PROFILE_FIELDS)))
    elif present:
        sets = ', '.join(f'{k} = ?' for k in present)
        cursor.execute(f'UPDATE users SET {sets}, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
                       (*present.values(), user_id))
    return sorted(present)

@app.route('/api/sqlite/progress', methods=['GET', 'POST'])
def handle_progress():
    """Get or save completed syllabus/study modules in SQLite."""
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'GET':
        cursor.execute("SELECT module_id, is_completed FROM study_progress WHERE user_id = ?", (user_id,))
        rows = cursor.fetchall()
        conn.close()
        completed = {row["module_id"]: bool(row["is_completed"]) for row in rows}
        return jsonify({"user_id": user_id, "completed_modules": completed})

    elif request.method == 'POST':
        data = request.get_json(silent=True) or {}
        module_id = data.get('module_id')
        is_completed = 1 if data.get('is_completed', True) else 0
        post_id = data.get('post_id', '')
        stage = data.get('stage', '')

        if module_id:
            cursor.execute('''
                INSERT INTO study_progress (user_id, module_id, post_id, stage, is_completed, completed_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id, module_id) DO UPDATE SET
                    is_completed = excluded.is_completed,
                    completed_at = CURRENT_TIMESTAMP
            ''', (user_id, module_id, post_id, stage, is_completed))
            conn.commit()

        conn.close()
        return jsonify({"status": "saved", "module_id": module_id, "is_completed": bool(is_completed)})

@app.route('/api/sqlite/mock-attempts', methods=['GET', 'POST'])
def handle_mock_attempts():
    """Store and retrieve CBT mock exam scores and attempt history in SQLite."""
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'GET':
        # Practice history is per exam: the scope is enforced in the query, so another exam's
        # rows never leave the database, rather than being fetched and filtered in the UI.
        exam_id = (request.args.get('exam_id') or '').strip()
        if exam_id:
            cursor.execute(
                "SELECT * FROM mock_attempts WHERE user_id = ? AND exam_id = ? ORDER BY attempted_at DESC LIMIT 50",
                (user_id, exam_id)
            )
        else:
            cursor.execute("SELECT * FROM mock_attempts WHERE user_id = ? ORDER BY attempted_at DESC LIMIT 50", (user_id,))
        rows = cursor.fetchall()
        conn.close()
        attempts = []
        for r in rows:
            attempts.append({
                "id": r["id"],
                "exam_id": r["exam_id"],
                "topic_id": r["topic_id"],
                "subject": r["subject"],
                "score": r["score"],
                "total_marks": r["total_marks"],
                "correct_count": r["correct_count"],
                "incorrect_count": r["incorrect_count"],
                "unattempted_count": r["unattempted_count"],
                "time_taken_seconds": r["time_taken_seconds"],
                "attempted_at": r["attempted_at"],
                "details": json.loads(r["details_json"]) if r["details_json"] else None
            })
        return jsonify({"user_id": user_id, "attempts": attempts})

    elif request.method == 'POST':
        data = request.get_json(silent=True) or {}
        attempt_id = data.get('id', f"mock-{os.urandom(4).hex()}")
        # An attempt MUST name its exam. This used to default to SSC CGL, which meant any
        # caller that forgot the field silently filed its attempt under another exam - the one
        # failure mode the per-exam architecture exists to prevent. Rejected, never guessed.
        exam_id = (data.get('exam_id') or '').strip()
        if not exam_id:
            conn.close()
            return jsonify({"error": "exam_id is required on a practice attempt; it is never inferred"}), 400
        if exam_id in LEGACY_EXAM_ID_ALIASES:
            exam_id = LEGACY_EXAM_ID_ALIASES[exam_id]
        try:
            outcome = _merge_attempt(cursor, user_id, dict(data, id=attempt_id), exam_id)
        except (TypeError, ValueError) as e:
            conn.close()
            return jsonify({"error": f"invalid attempt: {e}"}), 400
        if outcome == 'CONFLICT':
            conn.close()
            return jsonify({"error": "an attempt with this id is already stored under another exam or user; "
                                     "it was not changed", "attempt_id": attempt_id}), 409
        conn.commit()
        conn.close()
        # Sending the same attempt again (a retry, a double click) merges into the stored one: it used to
        # fail with "UNIQUE constraint failed" and leave the database locked.
        return jsonify({"status": "saved", "attempt_id": attempt_id, "outcome": outcome}), 201 if outcome == 'INSERTED' else 200

#: The score fields of an attempt; one absent from a payload is left as stored (it used to become 0).
_ATTEMPT_NUMBERS = (('score', float), ('total_marks', float), ('correct_count', int), ('incorrect_count', int),
                    ('unattempted_count', int), ('time_taken_seconds', int))


def _present(value):
    """A value that says something: not None and not an empty container or string."""
    return value is not None and not (isinstance(value, (dict, list, str)) and len(value) == 0)


def _attempt_details(m):
    """The details an incoming attempt actually carries, keyed as stored: `details` if present, plus the
    top-level userAnswers / paperData an older client sent. Empty or null entries are dropped -- they
    carry nothing, so they never replace stored data."""
    details = m.get('details') if isinstance(m.get('details'), dict) else {}
    out = {k: v for k, v in details.items() if _present(v)}
    for key in ('userAnswers', 'paperData'):
        if key not in out and _present(m.get(key)):
            out[key] = m[key]
    return out


def _merge_attempt(cursor, user_id, m, exam_id):
    """Insert an attempt, or merge it into the stored one with the same id. Returns INSERTED, MERGED or
    CONFLICT.

    The rule: an attempt id names one submitted attempt, so a later payload for it can add or correct what
    it carries, never erase. Each details entry (the paper, the answers, ...) and each score field is
    replaced only where the incoming payload has a present value; an absent, null or empty one keeps what is
    stored. A payload whose `details` was {} used to store {"userAnswers": null, "paperData": null} over the
    candidate's paper and answers, and one without a score set it to 0. An id already stored under another
    exam or user is a CONFLICT and is left alone -- never re-filed."""
    row = cursor.execute('SELECT user_id, exam_id, details_json FROM mock_attempts WHERE id = ?', (m['id'],)).fetchone()
    incoming = _attempt_details(m)
    numbers = {k: cast(m[k]) for k, cast in _ATTEMPT_NUMBERS if m.get(k) is not None}
    if row is None:
        cursor.execute(
            'INSERT INTO mock_attempts (id, user_id, exam_id, topic_id, subject, score, total_marks, correct_count, '
            'incorrect_count, unattempted_count, time_taken_seconds, details_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (m['id'], user_id, exam_id, m.get('topic_id') or '', m.get('subject') or 'Full Mock',
             numbers.get('score', 0.0), numbers.get('total_marks', 0.0), numbers.get('correct_count', 0),
             numbers.get('incorrect_count', 0), numbers.get('unattempted_count', 0),
             numbers.get('time_taken_seconds', 0), json.dumps(incoming) if incoming else None))
        return 'INSERTED'
    if row['user_id'] != user_id or LEGACY_EXAM_ID_ALIASES.get(row['exam_id'], row['exam_id']) != exam_id:
        return 'CONFLICT'
    try:
        stored = json.loads(row['details_json']) if row['details_json'] else {}
    except ValueError:
        stored = {}
    merged = dict(stored if isinstance(stored, dict) else {}, **incoming)
    sets = {k: v for k, v in numbers.items()}
    for key in ('topic_id', 'subject'):
        if _present(m.get(key)):
            sets[key] = m[key]
    if merged != stored:
        sets['details_json'] = json.dumps(merged)
    if sets:
        cursor.execute(f"UPDATE mock_attempts SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?",
                       (*sets.values(), m['id']))
    return 'MERGED'


@app.route('/api/sqlite/sync-all', methods=['POST'])
def sync_all():
    """Bulk synchronize frontend localStorage state into SQLite in one atomic transaction."""
    payload = request.get_json(silent=True) or {}
    user_id = payload.get('user_id', 'default-candidate')
    profile = payload.get('profile', {})
    completed_modules = payload.get('completed_modules', {})
    mock_attempts = payload.get('mock_attempts', [])
    skipped_attempts = []
    conflicting_attempts = []

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # 1. Profile: only the fields the payload carries (it carries the target post alone)
        if isinstance(profile, dict) and profile:
            _upsert_profile(cursor, user_id, profile)

        # 2. Batch Update Completed Modules
        for mod_id, is_done in completed_modules.items():
            cursor.execute('''
                INSERT INTO study_progress (user_id, module_id, is_completed, completed_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id, module_id) DO UPDATE SET
                    is_completed = excluded.is_completed,
                    completed_at = CURRENT_TIMESTAMP
            ''', (user_id, mod_id, 1 if is_done else 0))

        # 3. Mock attempts, each merged into what is stored by the one rule (_merge_attempt)
        for m in mock_attempts:
            if isinstance(m, dict) and m.get('id'):
                # An attempt must name its exam. This defaulted to 'ssc-cgl-2026', so a payload
                # that omitted the field was filed under SSC - silently, and under a legacy id
                # that matches no registered exam. Skipped and reported instead of guessed.
                attempt_exam_id = (m.get('exam_id') or '').strip()
                attempt_exam_id = LEGACY_EXAM_ID_ALIASES.get(attempt_exam_id, attempt_exam_id)
                if not attempt_exam_id:
                    skipped_attempts.append(m.get('id'))
                    continue
                if _merge_attempt(cursor, user_id, m, attempt_exam_id) == 'CONFLICT':
                    conflicting_attempts.append(m.get('id'))

        conn.commit()
        conn.close()
        if skipped_attempts:
            print(f"[SQLite] sync-all: skipped {len(skipped_attempts)} attempt(s) carrying no exam_id: {skipped_attempts}")
        return jsonify({
            "status": "synchronized",
            "db_type": "SQLite 3",
            "user_id": user_id,
            "skippedAttemptsWithoutExamId": skipped_attempts,
            "conflictingAttempts": conflicting_attempts
        })
    except Exception as e:
        conn.rollback()
        conn.close()
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/reports', methods=['GET'])
def list_reports():
    """Return the queued data-accuracy reports for the admin Trust Panel."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM audit_reports ORDER BY submitted_at DESC LIMIT 100"
    )
    rows = cursor.fetchall()
    conn.close()
    return jsonify({
        "reports": [
            {
                "id": r["id"],
                "entityType": r["entity_type"],
                "entityId": r["entity_id"],
                "description": r["description"],
                "status": r["status"],
                "submittedAt": r["submitted_at"]
            }
            for r in rows
        ]
    })

@app.route('/api/reports/<int:report_id>/status', methods=['POST'])
@admin_required
def update_report_status(report_id):
    """Let a verifier resolve or reject a queued report."""
    data = request.get_json(silent=True) or {}
    status = data.get('status', 'RESOLVED')
    if status not in ('PENDING_REVIEW', 'RESOLVED', 'REJECTED'):
        return jsonify({"error": "invalid status"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE audit_reports SET status = ? WHERE id = ?", (status, report_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "updated", "report_id": report_id, "new_status": status})

@app.route('/api/reports', methods=['POST'])
def submit_report():
    data = request.get_json(silent=True) or {}
    entity_type = data.get('entityType', 'Unknown')
    entity_id = data.get('entityId', '')
    desc = data.get('description', '')

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO audit_reports (entity_type, entity_id, description)
        VALUES (?, ?, ?)
    ''', (entity_type, entity_id, desc))
    conn.commit()
    conn.close()

    return jsonify({
        "status": "success",
        "message": "Report logged into SQLite audit queue",
        "data": data
    }), 201

# --- Notification & Exam Tracking Endpoints ---

@app.route('/api/sqlite/tracked-exams', methods=['GET', 'POST'])
def handle_tracked_exams():
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'GET':
        cursor.execute("SELECT exam_id FROM tracked_exams WHERE user_id = ? ORDER BY tracked_at DESC", (user_id,))
        rows = cursor.fetchall()
        conn.close()
        return jsonify({"user_id": user_id, "tracked_exam_ids": [r["exam_id"] for r in rows]})

    elif request.method == 'POST':
        data = request.get_json(silent=True) or {}
        exam_id = data.get('exam_id')
        is_tracked = data.get('is_tracked', True)
        if not exam_id:
            conn.close()
            return jsonify({"error": "exam_id is required"}), 400

        if is_tracked:
            cursor.execute("INSERT OR IGNORE INTO tracked_exams (user_id, exam_id) VALUES (?, ?)", (user_id, exam_id))
        else:
            cursor.execute("DELETE FROM tracked_exams WHERE user_id = ? AND exam_id = ?", (user_id, exam_id))
        conn.commit()

        cursor.execute("SELECT exam_id FROM tracked_exams WHERE user_id = ? ORDER BY tracked_at DESC", (user_id,))
        rows = cursor.fetchall()
        conn.close()
        return jsonify({"status": "updated", "user_id": user_id, "tracked_exam_ids": [r["exam_id"] for r in rows]})

@app.route('/api/sqlite/notifications/preferences', methods=['GET', 'POST'])
def handle_notification_preferences():
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'GET':
        cursor.execute("SELECT * FROM notification_preferences WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return jsonify({
                "user_id": user_id,
                "channels": json.loads(row["channels_json"]),
                "contactInfo": json.loads(row["contact_json"]),
                "eventSubscriptions": json.loads(row["subscriptions_json"]),
                "reminderSchedule": json.loads(row["schedule_json"])
            })
        # Nothing stored is said as such. This used to answer with the defaults, which the app took as the
        # candidate's saved choice and wrote over the preferences in their browser.
        return jsonify({"user_id": user_id, "stored": False})

    elif request.method == 'POST':
        data = request.get_json(silent=True) or {}
        channels_json = json.dumps(data.get('channels', { "inApp": True, "browserPush": False, "email": False, "whatsapp": False }))
        contact_json = json.dumps(data.get('contactInfo', { "email": "", "phone": "", "whatsappVerified": False }))
        subscriptions_json = json.dumps(data.get('eventSubscriptions', {}))
        schedule_json = json.dumps(data.get('reminderSchedule', {}))

        cursor.execute('''
            INSERT INTO notification_preferences (user_id, channels_json, contact_json, subscriptions_json, schedule_json, updated_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                channels_json = excluded.channels_json,
                contact_json = excluded.contact_json,
                subscriptions_json = excluded.subscriptions_json,
                schedule_json = excluded.schedule_json,
                updated_at = CURRENT_TIMESTAMP
        ''', (user_id, channels_json, contact_json, subscriptions_json, schedule_json))
        conn.commit()
        conn.close()
        return jsonify({"status": "saved", "user_id": user_id})

@app.route('/api/sqlite/notifications', methods=['GET', 'POST', 'DELETE'])
def handle_notifications():
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'GET':
        cursor.execute("SELECT * FROM candidate_notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 100", (user_id,))
        rows = cursor.fetchall()
        conn.close()
        notifs = []
        for r in rows:
            notifs.append({
                "id": r["id"],
                "examId": r["exam_id"],
                "eventType": r["event_type"],
                "title": r["title"],
                "message": r["message"],
                "channelsDelivered": json.loads(r["channels_json"]) if r["channels_json"] else ["IN_APP"],
                "actionType": r["action_type"] or "EXAM_DETAIL",
                "actionPayload": json.loads(r["action_payload"]) if r["action_payload"] else None,
                "priority": r["priority"] or "NORMAL",
                "isRead": bool(r["is_read"]),
                "createdAt": r["created_at"]
            })
        return jsonify({"user_id": user_id, "notifications": notifs})

    elif request.method == 'POST':
        data = request.get_json(silent=True) or {}
        items = data.get('notifications') if isinstance(data.get('notifications'), list) else [data]
        inserted = 0
        for item in items:
            if not item or not item.get('id'):
                continue
            cursor.execute('''
                INSERT OR IGNORE INTO candidate_notifications (id, user_id, exam_id, event_type, title, message, channels_json, action_type, action_payload, priority, is_read, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                item['id'],
                user_id,
                item.get('examId', ''),
                item.get('eventType', 'APPLICATION_DEADLINE'),
                item.get('title', 'Exam Update'),
                item.get('message', ''),
                json.dumps(item.get('channelsDelivered', ['IN_APP'])),
                item.get('actionType', 'EXAM_DETAIL'),
                json.dumps(item.get('actionPayload')) if item.get('actionPayload') else None,
                item.get('priority', 'NORMAL'),
                1 if item.get('isRead') else 0,
                item.get('createdAt', datetime.now().isoformat())
            ))
            inserted += 1
        conn.commit()
        conn.close()
        return jsonify({"status": "saved", "inserted_count": inserted})

    elif request.method == 'DELETE':
        cursor.execute("DELETE FROM candidate_notifications WHERE user_id = ?", (user_id,))
        conn.commit()
        conn.close()
        return jsonify({"status": "cleared", "user_id": user_id})

@app.route('/api/sqlite/bookmarks', methods=['GET', 'POST'])
def handle_bookmarks():
    """Candidate's saved study resources ("Saved for later" shelf)."""
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'GET':
        cursor.execute(
            "SELECT resource_id, title, resource_type, url, bookmarked_at "
            "FROM bookmarked_resources WHERE user_id = ? ORDER BY bookmarked_at DESC",
            (user_id,)
        )
        rows = cursor.fetchall()
        conn.close()
        return jsonify({
            "user_id": user_id,
            "resource_ids": [r["resource_id"] for r in rows],
            "bookmarks": [
                {"resourceId": r["resource_id"], "title": r["title"],
                 "resourceType": r["resource_type"], "url": r["url"],
                 "bookmarkedAt": r["bookmarked_at"]}
                for r in rows
            ]
        })

    data = request.get_json(silent=True) or {}
    resource_id = data.get('resource_id')
    if not resource_id:
        conn.close()
        return jsonify({"error": "resource_id is required"}), 400

    if data.get('is_bookmarked', True):
        cursor.execute(
            "INSERT OR IGNORE INTO bookmarked_resources (user_id, resource_id, title, resource_type, url) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, resource_id, data.get('title', ''), data.get('resource_type', ''), data.get('url', ''))
        )
    else:
        cursor.execute("DELETE FROM bookmarked_resources WHERE user_id = ? AND resource_id = ?",
                       (user_id, resource_id))
    conn.commit()

    cursor.execute("SELECT resource_id FROM bookmarked_resources WHERE user_id = ?", (user_id,))
    ids = [r["resource_id"] for r in cursor.fetchall()]
    conn.close()
    return jsonify({"status": "updated", "user_id": user_id, "resource_ids": ids})


# ---- Link checking, for an unauthenticated caller: every amount bounded ------------------------------
# verify-links, health/sync and health/recheck answer anyone, so one request must never become an
# unbounded -- or cheaply repeatable -- set of outbound fetches. They used to accept 40, 120 and 80 URLs
# on any port, fetch them on a fresh pool of 8 threads per request with no rate limit, and store 120 new
# URLs per call for the hourly sweep to re-check forever.
#: URLs in one request. The largest library (SSC CGL) sends 38, plus any verifier additions.
LINK_MAX_URLS = 60
#: Seconds for each connect / read of a check (HEAD, then GET), and the longest a request waits for its
#: batch: a check still running then is answered "timed out" while its worker finishes in the background.
LINK_TIMEOUT_SECONDS = 6
LINK_REQUEST_DEADLINE_SECONDS = 30
#: Redirect hops followed, each one re-validated (urllib's own default is 10).
LINK_MAX_REDIRECTS = 5
#: All checks share one pool of this many workers, however many requests arrive.
LINK_WORKERS = 8
#: A URL checked this recently is answered from that check, not fetched again.
LINK_REUSE_SECONDS = 300
#: Fresh outbound checks allowed per minute across every caller (a token bucket).
LINK_OUTBOUND_PER_MINUTE = 240
#: Rows resource_link_health may hold; health/sync registers nothing new beyond it (5 libraries hold ~75).
LINK_MAX_TRACKED = 1000
#: Requests per client per minute. A library page load sends one sync, one follow-up 15 s later and one
#: channel request; "Verify all links now" is one recheck.
LINK_RATE = {'verify': 10, 'recheck': 4, 'sync': 20, 'channels': 30, 'scorecard': 10}
_YOUTUBE_CHANNEL_ID = re.compile(r'UC[A-Za-z0-9_-]{22}')


def _public_link(url):
    """(True, '') when `url` is a public web address: GovOS's one URL rule (`validate_url_syntax`: http(s)
    only, no credentials, no IP literal or legacy IPv4 form, no local name, port 80/443 only, at most
    2048 characters) and a host that resolves only to public addresses (`resolves_public`).

    Never raises. A malformed address -- an empty DNS label ("a..com"), an over-long label, a broken
    IPv6 literal ("http://[x/") -- is refused like any other address that is not a public web page.
    urlparse raises ValueError and the resolver UnicodeError for those, and that used to escape the
    checker: verify-links answered 500 and one bad URL sank a whole link-health batch."""
    from tools.claude_cli.discovery import resolves_public, validate_url_syntax
    try:
        ok, why = validate_url_syntax(url)
        if not ok:
            return False, why
        return resolves_public(urlparse(url).hostname)
    except (ValueError, TypeError, OSError) as exc:          # UnicodeError is a ValueError
        return False, f'not a valid web address ({type(exc).__name__})'


class _OutboundBudget:
    """A token bucket: `take(n)` spends n of `per_minute` tokens, refilled continuously; False (and
    nothing spent) when there are not n left."""

    def __init__(self, per_minute, clock=time.monotonic):
        self.capacity = float(per_minute)
        self.tokens = float(per_minute)
        self.clock = clock
        self.stamp = clock()
        self.lock = threading.Lock()

    def take(self, n):
        with self.lock:
            now = self.clock()
            self.tokens = min(self.capacity, self.tokens + (now - self.stamp) * self.capacity / 60.0)
            self.stamp = now
            if n > self.tokens:
                return False
            self.tokens -= n
            return True


_LINK_POOL = ThreadPoolExecutor(max_workers=LINK_WORKERS, thread_name_prefix='govos-linkcheck')
_LINK_FLIGHTS = SingleFlight()
_LINK_BUDGET = _OutboundBudget(LINK_OUTBOUND_PER_MINUTE)
_recent_links = {}
_recent_links_lock = threading.Lock()


def _link_limiter():
    from tools.claude_cli.security import RateLimiter
    global _LINK_LIMITER
    try:
        return _LINK_LIMITER
    except NameError:
        _LINK_LIMITER = RateLimiter()
        return _LINK_LIMITER


def _link_rate_limited(scope):
    """A 429 response when this client has made LINK_RATE[scope] such requests in the last minute; else None."""
    allowed, wait = _link_limiter().allow('%s:%s' % (scope, request.remote_addr), LINK_RATE[scope], 60)
    if allowed:
        return None
    resp = jsonify({"error": "RATE_LIMITED", "retryAfter": wait})
    resp.status_code = 429
    resp.headers['Retry-After'] = str(wait)
    return resp


def _link_urls_from_request():
    """(urls, None) -- the request's http(s) URLs, de-duplicated in order -- or (None, error response)
    when it sends more than LINK_MAX_URLS. Counted before anything is resolved or fetched."""
    data = request.get_json(silent=True) or {}
    raw = data.get('urls')
    if not isinstance(raw, list) or not raw:
        return None, (jsonify({"error": "urls[] is required"}), 400)
    if len(raw) > LINK_MAX_URLS:
        return None, (jsonify({"error": "TOO_MANY_URLS", "limit": LINK_MAX_URLS,
                               "message": f"At most {LINK_MAX_URLS} links per request."}), 413)
    seen, urls = set(), []
    for u in raw:
        if isinstance(u, str) and u.startswith(('http://', 'https://')) and u not in seen:
            seen.add(u)
            urls.append(u)
    if not urls:
        return None, (jsonify({"error": "urls[] is required"}), 400)
    return urls, None


def _recent_link(url):
    with _recent_links_lock:
        hit = _recent_links.get(url)
    return hit[1] if hit and time.monotonic() - hit[0] < LINK_REUSE_SECONDS else None


def _remember_link(result):
    with _recent_links_lock:
        _recent_links[result["url"]] = (time.monotonic(), result)
        while len(_recent_links) > 4 * LINK_MAX_TRACKED:
            _recent_links.pop(next(iter(_recent_links)))
    return result


def _check_link_once(url):
    """One outbound check of `url` however many callers ask at once (they share its result)."""
    return _LINK_FLIGHTS.do(('link', url), lambda: _remember_link(_check_one_link(url)))


def _check_links(urls, spend_budget=True):
    """Results for `urls`, in order: a check made in the last LINK_REUSE_SECONDS is reused, the rest are
    fetched on the shared pool within LINK_REQUEST_DEADLINE_SECONDS. With `spend_budget` the fresh ones
    must fit the outbound budget, else None (nothing is fetched)."""
    results, fresh = {}, []
    for u in urls:
        hit = _recent_link(u)
        if hit is not None:
            results[u] = dict(hit, reused=True)
        else:
            fresh.append(u)
    if fresh and spend_budget and not _LINK_BUDGET.take(len(fresh)):
        return None
    futures = {u: _LINK_POOL.submit(_check_link_once, u) for u in fresh}
    if futures:
        _wait_futures(list(futures.values()), timeout=LINK_REQUEST_DEADLINE_SECONDS)
    stamp = datetime.now().isoformat(timespec='seconds')
    for u, f in futures.items():
        if f.done() and f.exception() is None:
            results[u] = f.result()
        else:
            results[u] = {"url": u, "status": "UNREACHABLE", "httpCode": 0, "checkedAt": stamp, "refused": "timed out"}
    return [results[u] for u in urls]


def _budget_exhausted():
    resp = jsonify({"error": "OUTBOUND_BUDGET", "retryAfter": 60,
                    "message": "GovOS is checking many links right now; try again in a minute."})
    resp.status_code = 429
    resp.headers['Retry-After'] = '60'
    return resp


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to a public address, and only LINK_MAX_REDIRECTS times."""

    max_redirections = LINK_MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        ok, why = _public_link(newurl)
        if not ok:
            raise urllib.error.URLError(f'redirect refused: {why}')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check_one_link(url):
    """HEAD then GET with a browser-like UA and a cookie jar, so sites that bounce
    through a session-cookie redirect (e.g. ASP.NET portals) resolve as a browser would.

    The checker answers any caller (verify-links, health/sync, health/recheck), so it reaches only
    public addresses, on the first hop and on every redirect: it used to fetch whatever it was
    given and report the status of hosts on the server's own network. Only the status line and
    headers are read -- never the body -- so a huge response costs nothing; each socket operation
    has LINK_TIMEOUT_SECONDS."""
    checked_at = datetime.now().isoformat(timespec='seconds')
    ok, why = _public_link(url)
    if not ok:
        return {"url": url, "status": "UNREACHABLE", "httpCode": 0, "checkedAt": checked_at, "refused": why}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36 GovOS-LinkCheck/1.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9"
    }
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(), _PublicRedirects())
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, headers=headers, method=method)
            with opener.open(req, timeout=LINK_TIMEOUT_SECONDS) as resp:
                code = resp.getcode()
                status = "REDIRECT" if resp.geturl() != url and code in (301, 302, 303, 307, 308) else "HEALTHY"
                return {"url": url, "status": status, "httpCode": code, "checkedAt": checked_at}
        except urllib.error.HTTPError as e:
            if method == "HEAD":
                continue  # many portals answer HEAD with 404/405 yet serve GET; only trust GET
            status = "BLOCKED" if e.code in (401, 403, 429) else "BROKEN"
            return {"url": url, "status": status, "httpCode": e.code, "checkedAt": checked_at}
        except Exception:
            if method == "HEAD":
                continue
            return {"url": url, "status": "UNREACHABLE", "httpCode": 0, "checkedAt": checked_at}
    return {"url": url, "status": "UNREACHABLE", "httpCode": 0, "checkedAt": checked_at}


@app.route('/api/resources/verify-links', methods=['POST'])
def verify_resource_links():
    """Live health check for study-resource URLs, run server-side (no browser CORS limits)."""
    limited = _link_rate_limited('verify')
    if limited:
        return limited
    urls, error = _link_urls_from_request()
    if error:
        return error
    results = _check_links(urls)
    if results is None:
        return _budget_exhausted()
    return jsonify({"results": results, "checked": len(results)})


@app.route('/api/sqlite/notifications/read', methods=['POST'])
def mark_notification_read():
    user_id = request.args.get('user_id', 'default-candidate')
    data = request.get_json(silent=True) or {}
    notif_id = data.get('notification_id')

    conn = get_db_connection()
    cursor = conn.cursor()
    if notif_id == 'ALL':
        cursor.execute("UPDATE candidate_notifications SET is_read = 1 WHERE user_id = ?", (user_id,))
    elif notif_id:
        cursor.execute("UPDATE candidate_notifications SET is_read = 1 WHERE user_id = ? AND id = ?", (user_id, notif_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "marked_read", "user_id": user_id, "notification_id": notif_id})


@app.route('/api/sqlite/interactions', methods=['GET'])
def get_user_interactions():
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, user_id, type, target_id, target_type, exam_id, category_tag, timestamp, metadata_json
        FROM user_interactions
        WHERE user_id = ?
        ORDER BY timestamp DESC
        LIMIT 100
    ''', (user_id,))
    rows = cursor.fetchall()
    conn.close()
    items = []
    for r in rows:
        meta = None
        if r['metadata_json']:
            try:
                meta = json.loads(r['metadata_json'])
            except:
                meta = None
        items.append({
            'id': r['id'],
            'type': r['type'],
            'targetId': r['target_id'],
            'targetType': r['target_type'],
            'examId': r['exam_id'],
            'categoryTag': r['category_tag'],
            'timestamp': r['timestamp'],
            'metadata': meta
        })
    return jsonify({'interactions': items})


@app.route('/api/sqlite/interactions', methods=['POST'])
def save_user_interaction():
    data = request.get_json(silent=True) or {}
    user_id = data.get('user_id') or request.args.get('user_id', 'default-candidate')
    event_id = data.get('id') or f"act-{int(time.time()*1000)}"
    ev_type = data.get('type') or 'VIEW'
    target_id = data.get('targetId') or data.get('target_id') or ''
    target_type = data.get('targetType') or data.get('target_type') or 'EXAM'
    exam_id = data.get('examId') or data.get('exam_id')
    category_tag = data.get('categoryTag') or data.get('category_tag')
    timestamp = data.get('timestamp') or int(time.time() * 1000)
    meta_json = json.dumps(data.get('metadata')) if data.get('metadata') else None

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO user_interactions
        (id, user_id, type, target_id, target_type, exam_id, category_tag, timestamp, metadata_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (event_id, user_id, ev_type, target_id, target_type, exam_id, category_tag, timestamp, meta_json))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'id': event_id}), 201


@app.route('/api/sqlite/interactions', methods=['DELETE'])
def clear_user_interactions():
    user_id = request.args.get('user_id', 'default-candidate')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM user_interactions WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'cleared_for': user_id})


# =============================================================================
# Live Source Research pipeline (Claude discovery)
#
#   Claude proposes sources -> the server checks every one (syntax, public address, reachability,
#   redirects, document identity) and classifies it by domain -> store run + findings
#           ->  human review in the Trust Panel   ->  promote / reject
#
# Nothing found here reaches candidates as "verified"; it enters the audit
# queue exactly like a candidate-submitted report would.
# =============================================================================

def _load_dotenv():
    """Minimal .env loader (no dependency): sets GovOS's own settings (GOVOS_*, PORT) that aren't
    already in the environment. Any other line -- another service's secret, say -- is never read
    into the process."""
    path = os.path.join(BASE_DIR, '.env')
    if not os.path.exists(path):
        return
    try:
        # utf-8-sig: a file saved by Windows Notepad starts with a BOM, which would otherwise glue
        # itself to the first key and silently hide it. A file in another encoding (PowerShell's `>`
        # writes UTF-16) is unreadable here, and an unreadable .env must not stop the server starting.
        with open(path, encoding='utf-8-sig') as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                key = key.strip()
                if key.startswith('GOVOS_') or key == 'PORT':
                    os.environ.setdefault(key, value.strip().strip('"').strip("'"))
    except (OSError, UnicodeError):
        pass

_load_dotenv()

# Domains whose content is treated as OFFICIAL. Any *.gov.in / *.nic.in host is
# official by definition; these are the non-obvious statutory bodies.
OFFICIAL_HOSTS = {
    'ssc.gov.in', 'upsc.gov.in', 'ibps.in', 'www.ibps.in', 'rbi.org.in', 'www.rbi.org.in',
    'sebi.gov.in', 'www.sebi.gov.in', 'nabard.org', 'www.nabard.org', 'ncert.nic.in',
    'egazette.gov.in', 'pib.gov.in', 'legislative.gov.in', 'ndl.iitkgp.ac.in',
    'swayam.gov.in', 'nios.ac.in', 'www.nios.ac.in', 'mospi.gov.in', 'censusindia.gov.in',
    'india.gov.in', 'www.india.gov.in', 'niti.gov.in', 'www.niti.gov.in', 'pmindia.gov.in',
    'www.pmindia.gov.in', 'dopt.gov.in', 'cbic.gov.in', 'cag.gov.in', 'mea.gov.in', 'www.mea.gov.in',
    'sscnr.nic.in', 'ssc-cr.org', 'sscwr.net', 'sscer.org', 'sscsr.gov.in', 'ssckkr.kar.nic.in',
    'sscnwr.org', 'sscmpr.org', 'sscner.org.in',
}

# Official domains listed in the Trust Panel. Discovery in OFFICIAL mode keeps only a result whose
# host `_classify_trust` calls OFFICIAL; this list is for display, not for the search itself.
OFFICIAL_SEARCH_DOMAINS = [
    'ssc.gov.in', 'upsc.gov.in', 'ibps.in', 'egazette.gov.in', 'pib.gov.in', 'ncert.nic.in',
    'legislative.gov.in', 'india.gov.in', 'mospi.gov.in', 'rbi.org.in', 'sebi.gov.in',
    'sscnr.nic.in', 'ssc-cr.org', 'sscwr.net', 'sscer.org', 'sscsr.gov.in',
    'ssckkr.kar.nic.in', 'sscnwr.org', 'sscmpr.org', 'sscner.org.in',
]

TRUSTED_PUBLIC_SUFFIXES = ('.ac.in', '.edu', '.edu.in', '.res.in', '.org.in')
TRUSTED_PUBLIC_HOSTS = {'prsindia.org', 'www.prsindia.org', 'archive.org', 'www.archive.org'}


def _classify_trust(url):
    host = (urlparse(url).hostname or '').lower()
    if host.startswith('www.') and host[4:] in OFFICIAL_HOSTS:
        return 'OFFICIAL'
    # `.gov` without `.in` is the United States, not India. It used to be accepted here
    # and in the builder's search, which let a search for an Indian exam return
    # US federal and state agencies badged OFFICIAL.
    if host in OFFICIAL_HOSTS or host.endswith('.gov.in') or host.endswith('.nic.in'):
        return 'OFFICIAL'
    if host in TRUSTED_PUBLIC_HOSTS or host.endswith(TRUSTED_PUBLIC_SUFFIXES):
        return 'TRUSTED_PUBLIC'
    return 'UNVERIFIED'


def _finding_row_to_dict(r):
    return {
        "id": r["id"],
        "runId": r["run_id"],
        "title": r["title"] or r["url"],
        "url": r["url"],
        "snippet": r["snippet"] or "",
        "trustLevel": r["trust_level"],
        "score": r["score"] or 0,
        "publishedDate": r["published_date"],
        "reviewStatus": r["review_status"],
        "hasExtractedText": bool(r["extracted_text"]),
        "createdAt": r["created_at"],
        # What the server itself checked about this candidate source (None for earlier runs).
        "discovery": _loads_or_none(r["meta_json"]),
    }


def _run_row_to_dict(run, findings):
    return {
        "id": run["id"], "query": run["query"], "mode": run["mode"], "examId": run["exam_id"],
        "answer": run["answer"], "resultCount": run["result_count"], "createdAt": run["created_at"],
        "engine": run["engine"], "jobId": run["job_id"], "findings": findings,
    }


_DISCOVERY_ENGINE = 'CLAUDE_DISCOVERY'
_TRUST_RANK = {'OFFICIAL': 0, 'TRUSTED_PUBLIC': 1, 'UNVERIFIED': 2}
MAX_SOURCE_TEXT_CHARS = 60_000


def _claude_unavailable_response(health):
    """Claude being unavailable is an infrastructure state, never a finding about an authority."""
    return jsonify({
        "error": "CLAUDE_UNAVAILABLE",
        "available": False,
        "status": health.get('status'),
        "message": health.get('message') or "Claude is not available on this server.",
        "setup": "Install the Claude CLI, sign in once with `claude auth login`, set GOVOS_CLAUDE_ENABLED=1 "
                 "and restart python app.py. See CLAUDE_CLI_INTEGRATION.md.",
    }), 503


def _admin_rate_limited(scope, limit=20):
    """Even an admin can spend a lot of Claude usage by accident (a script stuck in a retry loop), so the
    expensive admin operations are rate limited per client as well. A 429 response, or None."""
    from tools.claude_cli.routes import LIMITER
    allowed, wait = LIMITER.allow('%s:%s' % (scope, request.remote_addr), limit, 60)
    if allowed:
        return None
    return jsonify({"error": "RATE_LIMITED", "retryAfter": wait}), 429


@app.route('/api/research/status', methods=['GET'])
def research_status():
    health = _claude_gateway().health()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM research_runs")
    run_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM research_findings WHERE review_status = 'PENDING_REVIEW'")
    pending = cursor.fetchone()[0]
    conn.close()
    return jsonify({
        "available": bool(health.get('ready')),
        "engine": _DISCOVERY_ENGINE,
        "claude": health,
        "adminTokenRequired": admin_token_required(),
        "officialDomains": OFFICIAL_SEARCH_DOMAINS,
        "runCount": run_count,
        "pendingReview": pending,
    })


@app.route('/api/research/search', methods=['POST'])
@admin_required
def research_search():
    """Start a discovery job. Claude proposes candidate sources; the server then checks every one
    (syntax, public address, reachability, redirects, document identity) and records a manifest.
    Nothing it finds is official because Claude said so, and nothing reaches candidates from here."""
    data = request.get_json(silent=True) or {}
    query = (data.get('query') or '').strip()
    if not query:
        return jsonify({"error": "query is required"}), 400
    mode = 'OFFICIAL' if data.get('mode', 'OFFICIAL') == 'OFFICIAL' else 'ANY'
    limited = _admin_rate_limited('research-search')
    if limited:
        return limited
    health = _claude_gateway().health()
    if not health.get('ready'):
        return _claude_unavailable_response(health)
    payload = {"query": query, "mode": mode, "maxResults": data.get('max_results', 8)}
    if data.get('exam_id'):
        payload["examId"] = data['exam_id']
    try:
        job, deduplicated, _token = _claude_queue().submit(
            'DISCOVER_SOURCES', payload, exam_id=str(data.get('exam_id') or ''), requested_by='admin', role='admin')
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"jobId": job.id, "status": job.status.value, "deduplicated": deduplicated,
                    "pollUrl": "/api/claude/jobs/" + job.id}), 202


@app.route('/api/research/runs/<int:run_id>', methods=['GET'])
def research_run_detail(run_id):
    """One run with its stored findings (what a finished discovery job produced)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM research_runs WHERE id = ?", (run_id,))
    run = cursor.fetchone()
    if not run:
        conn.close()
        return jsonify({"error": "not found"}), 404
    cursor.execute("SELECT * FROM research_findings WHERE run_id = ? ORDER BY id", (run_id,))
    findings = [_finding_row_to_dict(r) for r in cursor.fetchall()]
    conn.close()
    findings.sort(key=lambda f: _TRUST_RANK.get(f['trustLevel'], 3))
    return jsonify({"run": _run_row_to_dict(run, findings)})


def _fetch_source_text(url):
    """Deterministic page text for one stored finding. No Claude call.

    The page is fetched exactly once, through the guarded fetch (every redirect hop validated and resolved
    to a public address before connecting, TLS verified, at most SOURCE_MAX_BYTES within
    SOURCE_MAX_SECONDS), and the bytes it returned are parsed locally. It used to check the URL with that
    fetch, throw the body away and hand the URL to the document loader, which fetched it a second time
    with certificate checks off, any redirect followed and no size limit -- so the check guarded nothing.
    """
    from tools.claude_cli.discovery import fetch_checked
    from tools.exam_authoring.sources import SOURCE_MAX_BYTES, SOURCE_MAX_SECONDS, document_from_bytes
    probe = fetch_checked(url, max_bytes=SOURCE_MAX_BYTES, keep_body=True, max_seconds=SOURCE_MAX_SECONDS)
    if not probe.ok:
        if probe.error_kind == 'TLS':
            return None, 'SOURCE_FETCH_FAILURE', f"the site's TLS certificate could not be verified ({probe.error})"
        return None, 'SOURCE_FETCH_FAILURE', probe.error or ('HTTP %s' % probe.status)
    if probe.truncated:
        return None, 'SOURCE_FETCH_FAILURE', f'the document is larger than {SOURCE_MAX_BYTES // (1024 * 1024)} MB, so it was not read'
    body = probe.body or b''
    ctype = probe.content_type or ''
    if body[:5] != b'%PDF-' and not (ctype.startswith('text/') or 'html' in ctype or 'xml' in ctype):
        return None, 'SOURCE_FETCH_FAILURE', f'the server sent {ctype or "an unknown type"}, not a PDF or a web page'
    try:
        doc = document_from_bytes(probe.final_url or url, body)
    except Exception as exc:                                                   # noqa: BLE001
        return None, 'SOURCE_FETCH_FAILURE', f'the document could not be read ({type(exc).__name__})'
    if getattr(doc, 'is_scanned', False):
        return None, 'SCANNED_DOCUMENT', 'the document is a scan with no text layer; it was not read'
    return doc.all_text()[:MAX_SOURCE_TEXT_CHARS], None, None


@app.route('/api/research/extract', methods=['POST'])
@admin_required
def research_extract():
    """Fetch and store the readable text of a stored finding so a verifier (and, on request, Claude
    extraction) can read the primary source. Only a finding's own URL is fetched -- the caller can
    not point the server at an arbitrary address."""
    data = request.get_json(silent=True) or {}
    try:
        finding_id = int(data.get('finding_id'))
    except (TypeError, ValueError):
        return jsonify({"error": "finding_id is required"}), 400
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT url FROM research_findings WHERE id = ?", (finding_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "not found"}), 404
    text, failure, reason = _fetch_source_text(row['url'])
    if failure:
        conn.close()
        return jsonify({"results": [{"url": row['url'], "rawContent": "", "chars": 0, "failed": True,
                                     "failure": failure, "reason": reason}]})
    cursor.execute("UPDATE research_findings SET extracted_text = ? WHERE id = ?", (text, finding_id))
    conn.commit()
    conn.close()
    return jsonify({"results": [{"url": row['url'], "rawContent": text[:20000], "chars": len(text), "failed": False}]})


@app.route('/api/research/history', methods=['GET'])
def research_history():
    try:
        limit = max(1, min(int(request.args.get('limit', 15)), 50))
    except (TypeError, ValueError):
        limit = 15
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM research_runs ORDER BY created_at DESC, id DESC LIMIT ?", (limit,))
    runs = cursor.fetchall()
    out = []
    for run in runs:
        cursor.execute("SELECT * FROM research_findings WHERE run_id = ? ORDER BY id", (run["id"],))
        findings = [_finding_row_to_dict(r) for r in cursor.fetchall()]
        out.append(_run_row_to_dict(run, findings))
    conn.close()
    return jsonify({"runs": out})


@app.route('/api/research/findings/<int:finding_id>', methods=['GET'])
def research_finding_detail(finding_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM research_findings WHERE id = ?", (finding_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "not found"}), 404
    d = _finding_row_to_dict(row)
    d["extractedText"] = row["extracted_text"] or ""
    return jsonify(d)


@app.route('/api/research/findings/<int:finding_id>/status', methods=['POST'])
@admin_required
def research_finding_status(finding_id):
    data = request.get_json(silent=True) or {}
    status = data.get('status', 'REVIEWED')
    if status not in ('PENDING_REVIEW', 'REVIEWED', 'PROMOTED', 'REJECTED'):
        return jsonify({"error": "invalid status"}), 400
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE research_findings SET review_status = ? WHERE id = ?", (status, finding_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "updated", "finding_id": finding_id, "new_status": status})


@app.route('/api/llm/health', methods=['GET'])
def llm_health_removed():
    """The local-model health endpoint no longer exists; GovOS has no local model. Answered with a
    deprecation response (not a 404) so a stale monitor learns where to look."""
    return jsonify({"error": "REMOVED", "replacement": "/api/claude/health",
                    "message": "GovOS no longer runs a local model. Use /api/claude/health."}), 410


# =============================================================================
# Field-level research validation layer  (RESEARCH_VALIDATION_DESIGN.md)
#
#   discovery -> research_findings -> [reader] -> research_facts -> human review -> promote gate
#
# This layer turns a stored finding (a whole web document) into typed, validated, evidence-backed
# facts. Two readers feed it and both write through the same seven validation rules:
#   * a deterministic cue-and-pattern reader (`_extract_facts`) -- no model, no generation;
#   * Claude (the EXTRACT_FIELDS job), which may only PROPOSE a value together with a quotation. The
#     server keeps a proposal only if the quotation is printed verbatim in the page text it fetched
#     itself and the quotation states the value (tools/claude_cli/handlers.py).
# Every fact enters as `pending` or `validated`, never approved, and a human still approves before it
# can reach the existing promotion flow -- this module writes to `research_facts` and nothing else.
# =============================================================================

# The 18 GovOS fields, each with its value type and the label cues a reader looks for.
# A fact is emitted only where a cue fires AND a value of the field's type is found; an
# unknown label is never guessed at.
_FACT_FIELDS = [
    ('exam_name',              'TEXT',    [r'name of (?:the )?exam', r'examination name']),
    ('conducting_authority',   'TEXT',    [r'conducted by', r'conducting (?:authority|body)', r'\bauthority\b', r'\bcommission\b', r'recruitment board']),
    ('official_website',       'URL',     [r'official website', r'apply online at', r'website\s*[:\-]']),
    ('notification',           'URL',     [r'notification', r'advertisement no', r'notice no']),
    ('eligibility',            'TEXT',    [r'eligibility', r'eligible candidates']),
    ('age_limit',              'TEXT',    [r'age limit', r'(?:minimum|maximum) age', r'age (?:as on|between)']),
    ('qualification',          'TEXT',    [r'educational qualification', r'qualification', r'must (?:hold|possess)', r'degree in']),
    ('vacancies',              'INTEGER', [r'vacanc(?:y|ies)', r'number of posts', r'total posts', r'tentative vacanc']),
    ('application_start_date',  'DATE',    [r'application start', r'applications? open', r'commencement of (?:online )?application', r'start date', r'apply(?:ing)? from']),
    ('application_last_date',   'DATE',    [r'last date', r'closing date', r'last day', r'application (?:end|close)', r'up ?to']),
    ('correction_window',       'DATE',    [r'correction window', r'edit(?:/| )window', r'modify (?:the )?application', r'window for correction']),
    ('exam_date',              'DATE',    [r'date of (?:the )?exam', r'exam(?:ination)? (?:date|scheduled)', r'held on', r'scheduled (?:on|for)']),
    ('admit_card',             'DATE',    [r'admit card', r'call letter', r'hall ticket']),
    ('result',                 'DATE',    [r'\bresult\b', r'declared on']),
    ('syllabus',               'TEXT',    [r'syllabus', r'scheme of exam']),
    ('exam_pattern',           'TEXT',    [r'exam(?:ination)? pattern', r'scheme of the exam', r'marking scheme']),
    ('application_fee',        'TEXT',    [r'application fee', r'examination fee', r'fee (?:of|is)']),
    ('previous_papers',        'URL',     [r'previous (?:year )?(?:question )?paper', r'past papers', r'pyq']),
]

_MONTHS = {m: i for i, m in enumerate(
    ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
_URL_RE = re.compile(r'https?://[^\s<>"\')\]]+', re.I)
_INT_RE = re.compile(r'\b(\d[\d,]{0,9})\b')


def _to_iso(day, mon, year):
    try:
        if year < 100:
            year += 2000
        return datetime(year, mon, day).date().isoformat()
    except ValueError:
        return None


def _extract_date(text):
    """The first well-formed date in a passage, ISO-normalised, or (None, None).

    Rule-based only. Indian dd/mm/yyyy is assumed for numeric dates, matching the notices."""
    m = re.search(r'\b(\d{1,2})[./\-](\d{1,2})[./\-](\d{2,4})\b', text)
    if m:
        iso = _to_iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if iso:
            return iso, m.group(0)
    m = re.search(r'\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b', text)
    if m and m.group(2)[:3].lower() in _MONTHS:
        iso = _to_iso(int(m.group(1)), _MONTHS[m.group(2)[:3].lower()], int(m.group(3)))
        if iso:
            return iso, m.group(0)
    m = re.search(r'\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b', text)
    if m and m.group(1)[:3].lower() in _MONTHS:
        iso = _to_iso(int(m.group(2)), _MONTHS[m.group(1)[:3].lower()], int(m.group(3)))
        if iso:
            return iso, m.group(0)
    return None, None


def _valid_url(url):
    try:
        p = urlparse(url or '')
        return p.scheme in ('http', 'https') and bool(p.netloc)
    except ValueError:
        return False


def _extract_facts(finding):
    """Turn one finding into candidate facts, rule-based. Never guesses a value.

    A fact is produced only when a field's label cue fires and a value of that field's type
    is found near it. Where a cue fires but no confident value can be read, no fact is
    emitted (a gap is not a fact); the value that IS read may still be low-confidence, in
    which case validation leaves it `pending` rather than `validated`.
    """
    text = ((finding.get('snippet') or '') + ' ' + (finding.get('extracted_text') or '')).strip()
    low = text.lower()
    out = []
    seen = set()
    for field, vtype, cues in _FACT_FIELDS:
        for cue in cues:
            cm = re.search(cue, low)
            if not cm:
                continue
            window = text[cm.start():cm.start() + 200]
            value = raw = None
            if vtype == 'DATE':
                value, raw = _extract_date(window)
            elif vtype == 'URL':
                um = _URL_RE.search(window) or _URL_RE.search(text)
                if um:
                    value = raw = um.group(0).rstrip('.,);')
                elif field in ('official_website', 'notification', 'previous_papers') and finding.get('url'):
                    value = raw = finding['url']  # the finding's own official page is the source
            elif vtype == 'INTEGER':
                im = _INT_RE.search(window)
                if im:
                    raw = im.group(0)
                    value = str(int(raw.replace(',', '')))
            else:  # TEXT: the clause around the cue, trimmed at a sentence boundary
                clause = re.split(r'(?<=[.;])\s', window, 1)[0].strip()
                if len(clause) >= 8:
                    value = raw = clause[:200]
            if not value:
                continue
            key = (field, str(value).strip().lower())
            if key in seen:
                continue
            seen.add(key)
            conf = 0.4
            if vtype in ('DATE', 'URL', 'INTEGER'):
                conf += 0.2  # a typed value parsed cleanly
            if ' ' in cue:
                conf += 0.1  # a specific multi-word cue
            out.append({
                'field': field, 'value_type': vtype, 'value': value, 'raw_value': raw,
                'evidence': window.strip(), 'extraction_rule': 'cue:' + cue,
                'confidence': round(min(conf, 0.95), 2),
            })
            break  # one fact per field per finding; the first (most specific) cue wins
    return out


def _fact_source_type(trust):
    """Map the existing trust tiers onto the design's four (task 6, one source of truth)."""
    return {'OFFICIAL': 'OFFICIAL', 'TRUSTED_PUBLIC': 'HIGH'}.get(trust, 'LOW')


def _validate_fact(cursor, fact, exam_key, reachable_cache):
    """Run the seven rules; return (status, notes). Never selects a winner on conflict."""
    notes = []
    # 1. required
    if not fact.get('field') or not fact.get('source_url') or not str(fact.get('value') or '').strip():
        return 'rejected', ['missing required field/value/source']
    # 2. valid URL (the source, and a URL-typed value)
    if not _valid_url(fact['source_url']):
        return 'rejected', ['source URL is not a valid http(s) URL']
    if fact['value_type'] == 'URL' and not _valid_url(fact['value']):
        return 'rejected', ['extracted URL value is not valid']
    # 3. valid date
    if fact['value_type'] == 'DATE':
        try:
            datetime.fromisoformat(fact['value'])
            notes.append('date parsed')
        except ValueError:
            return 'rejected', ['date value did not parse']
    # 5. duplicate: same exam+field+value+source already stored -> caller skips
    cursor.execute(
        "SELECT id FROM research_facts WHERE COALESCE(exam_id, exam_name)=? AND field=? "
        "AND value=? AND source_url=?",
        (exam_key, fact['field'], str(fact['value']), fact['source_url']))
    if cursor.fetchone():
        return 'duplicate', ['identical fact from this source already stored']
    # 6. conflict: same exam+field, different value, different source
    cursor.execute(
        "SELECT id, value, source_url FROM research_facts WHERE COALESCE(exam_id, exam_name)=? "
        "AND field=? AND status IN ('pending','validated','conflicting')",
        (exam_key, fact['field']))
    rivals = [r for r in cursor.fetchall()
              if str(r['value']).strip().lower() != str(fact['value']).strip().lower()
              and r['source_url'] != fact['source_url']]
    conflict = bool(rivals)
    if conflict:
        notes.append('conflicts with %d existing fact(s); both kept, none chosen' % len(rivals))
    # 7. reachability (cached per URL so a batch does not re-check one source repeatedly)
    url = fact['source_url']
    if url not in reachable_cache:
        try:
            reachable_cache[url] = _check_one_link(url)['status'] in ('HEALTHY', 'REDIRECT')
        except Exception:  # noqa: BLE001
            reachable_cache[url] = False
    reachable = reachable_cache[url]
    notes.append('source reachable' if reachable else 'source not reachable at check time')
    if conflict:
        return 'conflicting', notes
    # `validated` needs a well-formed value, a reachable source, and enough confidence;
    # anything short of that stays `pending` rather than being asserted (task 16).
    if reachable and fact['confidence'] >= 0.6:
        return 'validated', notes
    return 'pending', notes


def _fact_row(r):
    import json as _json
    notes = []
    if r['validation_notes']:
        try:
            notes = _json.loads(r['validation_notes'])
        except Exception:  # noqa: BLE001
            notes = [r['validation_notes']]
    return {
        'id': r['id'], 'findingId': r['finding_id'], 'runId': r['run_id'],
        'examId': r['exam_id'], 'examName': r['exam_name'], 'field': r['field'],
        'rawValue': r['raw_value'], 'value': r['value'], 'valueType': r['value_type'],
        'sourceUrl': r['source_url'], 'sourceTitle': r['source_title'],
        'sourceType': r['source_type'], 'evidence': r['evidence'],
        'extractionRule': r['extraction_rule'], 'confidence': r['confidence'],
        'status': r['status'], 'validationNotes': notes,
        'conflictGroup': r['conflict_group'], 'retrievedAt': r['retrieved_at'],
        'reviewedAt': r['reviewed_at'],
    }


def _reachability(urls):
    """{url: reachable} for every url, checked in parallel -- before any write. The first INSERT of a
    fact batch opens SQLite's write transaction; checking sources inside it (up to 20 s each) kept every
    other writer waiting until it failed with "database is locked"."""
    urls = sorted({u for u in urls if u})
    if not urls:
        return {}

    def one(url):
        try:
            return url, _check_one_link(url)['status'] in ('HEALTHY', 'REDIRECT')
        except Exception:  # noqa: BLE001
            return url, False
    with ThreadPoolExecutor(max_workers=min(8, len(urls))) as pool:
        return dict(pool.map(one, urls))


def _store_candidates(cursor, finding, exam_id, exam_name, candidates, reachable_cache, stored, summary):
    """Validate each candidate fact with the seven rules and store it for human review.

    Both readers (the deterministic one and Claude's verified proposals) come through here, so a
    fact is judged the same way whoever proposed it. Never selects a winner on conflict."""
    exam_key = exam_id or exam_name or 'unknown'
    source_type = _fact_source_type(finding.get('trust_level'))
    for c in candidates:
        c['source_url'] = finding['url']
        status, notes = _validate_fact(cursor, c, exam_key, reachable_cache)
        print("[research-fact] field=%s rule=%s -> %s (%s source %s)"
              % (c['field'], c['extraction_rule'], status, source_type, urlparse(finding['url']).hostname))
        if status == 'duplicate':
            summary['duplicate'] += 1
            continue
        conflict_group = None
        if status == 'conflicting':
            conflict_group = '%s:%s' % (exam_key, c['field'])
            # mark existing rivals conflicting too -- never silently choose one
            cursor.execute(
                "UPDATE research_facts SET status='conflicting', conflict_group=? "
                "WHERE COALESCE(exam_id, exam_name)=? AND field=? AND status IN ('pending','validated')",
                (conflict_group, exam_key, c['field']))
        cursor.execute(
            "INSERT INTO research_facts (finding_id, run_id, exam_id, exam_name, field, "
            "raw_value, value, value_type, source_url, source_title, source_type, evidence, "
            "extraction_rule, confidence, status, validation_notes, conflict_group) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (finding['id'], finding['run_id'], exam_id, exam_name, c['field'],
             c['raw_value'], str(c['value']), c['value_type'], finding['url'],
             finding.get('title'), source_type, c['evidence'], c['extraction_rule'],
             c['confidence'], status, json.dumps(notes), conflict_group))
        stored.append(cursor.lastrowid)


def _read_back_facts(cursor, stored, summary):
    """Re-read the inserted rows so the response reflects final status -- a conflict flips an
    earlier row from validated to conflicting, and the payload must show that, not the pre-flip
    value."""
    facts = []
    for fid in stored:
        cursor.execute("SELECT * FROM research_facts WHERE id = ?", (fid,))
        row = cursor.fetchone()
        if row:
            fr = _fact_row(row)
            facts.append(fr)
            summary[fr['status']] = summary.get(fr['status'], 0) + 1
    return facts


# Claude's field names (tools/claude_cli/schemas.py) -> the stored field and its value type.
_CLAUDE_FIELD_MAP = {
    'application_start': ('application_start_date', 'DATE'),
    'application_last_date': ('application_last_date', 'DATE'),
    'exam_date': ('exam_date', 'DATE'),
    'admit_card_date': ('admit_card', 'DATE'),
    'result_date': ('result', 'DATE'),
    'vacancies_total': ('vacancies', 'INTEGER'),
    'application_fee': ('application_fee', 'TEXT'),
    'minimum_age': ('minimum_age', 'TEXT'),
    'maximum_age': ('maximum_age', 'TEXT'),
    'educational_qualification': ('qualification', 'TEXT'),
    'number_of_attempts': ('number_of_attempts', 'TEXT'),
    'exam_stage_name': ('exam_stage_name', 'TEXT'),
    'official_portal': ('official_website', 'URL'),
}


def _claude_candidate(proposal):
    """One verified Claude proposal as a fact dict, or None when its value cannot be typed.

    The quotation has already been matched verbatim against the page text by the job handler. Here
    the value is parsed deterministically into the field's type; a value that will not parse is
    dropped, never repaired. Confidence is deliberately modest: Claude read it, no rule did."""
    mapped = _CLAUDE_FIELD_MAP.get(proposal.get('field'))
    raw = str(proposal.get('value') or '').strip()
    if not mapped or not raw:
        return None
    field, vtype = mapped
    value = raw
    if vtype == 'DATE':
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw):
            try:
                datetime.fromisoformat(raw)
            except ValueError:
                return None
        else:
            value, _ = _extract_date(raw)
    elif vtype == 'INTEGER':
        m = _INT_RE.search(raw)
        value = str(int(m.group(1).replace(',', ''))) if m else None
    elif vtype == 'URL':
        value = raw.rstrip('.,);')
    if not value:
        return None
    location = (proposal.get('location') or '').strip()
    return {'field': field, 'value_type': vtype, 'value': value, 'raw_value': raw,
            'evidence': proposal.get('quote') or '',
            'extraction_rule': 'claude:EXTRACT_FIELDS' + ((' @ ' + location[:80]) if location else ''),
            'confidence': 0.6 if vtype in ('DATE', 'INTEGER', 'URL') else 0.5}


def _ingest_claude_facts(finding_id, accepted):
    """Job hook: store Claude's quotation-verified proposals through the normal validation."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM research_findings WHERE id = ?", (finding_id,))
        row = cursor.fetchone()
        if not row:
            return {"stored": 0}
        finding = dict(row)
        cursor.execute("SELECT exam_id, query FROM research_runs WHERE id = ?", (finding['run_id'],))
        run = cursor.fetchone()
        candidates = [c for c in (_claude_candidate(p) for p in accepted) if c]
        stored, summary = [], {'validated': 0, 'pending': 0, 'conflicting': 0, 'rejected': 0, 'duplicate': 0}
        reachable_cache = _reachability([finding['url']] if candidates else [])
        _store_candidates(cursor, finding, run['exam_id'] if run else None, run['query'] if run else None,
                          candidates, reachable_cache, stored, summary)
        conn.commit()
        _read_back_facts(cursor, stored, summary)
        return {"stored": len(stored), "summary": summary, "factIds": stored}
    finally:
        conn.close()


@app.route('/api/research/facts/extract', methods=['POST'])
@admin_required
def research_facts_extract():
    """Extract + validate typed facts from already-stored findings. Publishes nothing -- it fills
    research_facts for human review.

    By default the deterministic cue-and-pattern reader runs (no model). With `"claude": true` a
    single finding's page text is read by Claude as a background job: Claude proposes values with
    quotations and the server keeps only those whose quotation is printed in the page."""
    data = request.get_json(silent=True) or {}
    finding_id = data.get('finding_id')
    run_id = data.get('run_id')
    if not finding_id and not run_id:
        return jsonify({"error": "finding_id or run_id is required"}), 400

    if data.get('claude'):
        if not finding_id:
            return jsonify({"error": "finding_id is required for Claude extraction"}), 400
        limited = _admin_rate_limited('research-extract')
        if limited:
            return limited
        health = _claude_gateway().health()
        if not health.get('ready'):
            return _claude_unavailable_response(health)
        try:
            job, deduplicated, _token = _claude_queue().submit(
                'EXTRACT_FIELDS', {"findingId": finding_id, "fields": data.get('fields') or []},
                requested_by='admin', role='admin')
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"jobId": job.id, "status": job.status.value, "deduplicated": deduplicated,
                        "pollUrl": "/api/claude/jobs/" + job.id}), 202

    conn = get_db_connection()
    cursor = conn.cursor()
    if finding_id:
        cursor.execute("SELECT * FROM research_findings WHERE id = ?", (finding_id,))
    else:
        cursor.execute("SELECT * FROM research_findings WHERE run_id = ?", (run_id,))
    findings = cursor.fetchall()
    if not findings:
        conn.close()
        return jsonify({"error": "no findings for that id"}), 404

    stored, summary = [], {'validated': 0, 'pending': 0, 'conflicting': 0, 'rejected': 0, 'duplicate': 0}
    planned = [(dict(f), _extract_facts(dict(f))) for f in findings]
    reachable_cache = _reachability([finding['url'] for finding, candidates in planned if candidates])
    for finding, candidates in planned:
        cursor.execute("SELECT exam_id, query FROM research_runs WHERE id = ?", (finding['run_id'],))
        run = cursor.fetchone()
        _store_candidates(cursor, finding, run['exam_id'] if run else None, run['query'] if run else None,
                          candidates, reachable_cache, stored, summary)
    conn.commit()
    facts = _read_back_facts(cursor, stored, summary)
    conn.close()
    return jsonify({"facts": facts, "summary": summary, "count": len(facts)})


@app.route('/api/research/facts', methods=['GET'])
def research_facts_list():
    """List extracted facts for the Trust Panel, filtered by run/status/exam."""
    conn = get_db_connection()
    cursor = conn.cursor()
    clauses, params = [], []
    for col, arg in (('run_id', 'run_id'), ('status', 'status'),
                     ('exam_id', 'exam_id'), ('finding_id', 'finding_id')):
        v = request.args.get(arg)
        if v:
            clauses.append("%s = ?" % col)
            params.append(v)
    where = (' WHERE ' + ' AND '.join(clauses)) if clauses else ''
    cursor.execute("SELECT * FROM research_facts%s ORDER BY conflict_group IS NULL, "
                   "conflict_group, field, id" % where, params)
    facts = [_fact_row(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify({"facts": facts, "count": len(facts)})


@app.route('/api/research/facts/<int:fact_id>/status', methods=['POST'])
@admin_required
def research_facts_status(fact_id):
    """Human review of a fact. `approved` is the only state that makes a fact eligible for
    the EXISTING promote gate -- this route never publishes anything itself."""
    data = request.get_json(silent=True) or {}
    status = data.get('status', 'approved')
    if status not in ('pending', 'validated', 'conflicting', 'rejected', 'approved'):
        return jsonify({"error": "invalid status"}), 400
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM research_facts WHERE id = ?", (fact_id,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"error": "no such fact"}), 404
    cursor.execute("UPDATE research_facts SET status = ?, reviewed_at = ? WHERE id = ?",
                   (status, datetime.now().isoformat(timespec='seconds'), fact_id))
    conn.commit()
    conn.close()
    print("[research-fact] review id=%s -> %s" % (fact_id, status))
    return jsonify({"status": "updated", "factId": fact_id, "newStatus": status})



# =============================================================================
# Claude CLI integration  (tools/claude_cli, CLAUDE_CLI_INTEGRATION.md)
#
# The only AI in GovOS is the installed Claude CLI, run server-side behind one gateway and one
# persistent job queue. The app supplies the pieces that need its database (hooks below); the
# package never imports this file. Candidates never reach the CLI directly: every request is an
# allow-listed operation filled into a server-owned template, and nothing Claude returns is
# published without the deterministic checks and the publication gate.
# =============================================================================

def _claude_gateway():
    return get_gateway()


def _loads_or_none(text):
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def _persist_discovery(manifest, mode, exam_id, job_id):
    """Job hook: record a finished discovery manifest as a research run with its findings. The
    finding's trust is the WEAKER of the proposed host and the host it finally redirected to -- a
    redirect can lower trust but never raise it."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        candidates = manifest.get('candidates') or []
        cursor.execute(
            "INSERT INTO research_runs (query, mode, exam_id, answer, result_count, engine, job_id, manifest_json) "
            "VALUES (?, ?, ?, NULL, ?, ?, ?, ?)",
            (manifest.get('query') or '', mode, exam_id or None, len(candidates), _DISCOVERY_ENGINE, job_id,
             json.dumps(manifest)))
        run_id = cursor.lastrowid
        for c in candidates:
            if not c.get('url'):
                continue
            ranks = [_TRUST_RANK.get(t, 2) for t in (c.get('trust'), c.get('finalTrust') or c.get('trust'))]
            trust = [k for k, v in _TRUST_RANK.items() if v == max(ranks)][0]
            meta = {k: c.get(k) for k in ('authorityName', 'documentKind', 'whyRelevant', 'reachable', 'httpStatus',
                                          'finalUrl', 'finalTrust', 'identity', 'reasons')}
            cursor.execute(
                "INSERT INTO research_findings (run_id, title, url, snippet, trust_level, score, published_date, meta_json) "
                "VALUES (?, ?, ?, ?, ?, 0, NULL, ?)",
                (run_id, c.get('title') or c['url'], c['url'], (c.get('snippet') or '')[:1200], trust,
                 json.dumps(meta)))
        conn.commit()
        return run_id
    finally:
        conn.close()


def _load_finding(finding_id):
    """Job hook: a stored finding and the page text the server itself fetched (never Claude's)."""
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT f.id, f.url, f.title, f.extracted_text, f.trust_level, r.exam_id AS exam_id, r.query AS query "
            "FROM research_findings f LEFT JOIN research_runs r ON r.id = f.run_id WHERE f.id = ?",
            (finding_id,)).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    return {"id": row["id"], "url": row["url"], "title": row["title"], "text": row["extracted_text"] or "",
            "trust": row["trust_level"], "examId": row["exam_id"], "examName": row["query"]}


set_gateway(ClaudeGateway(audit=SqliteAuditSink(DB_FILE), cache=DecisionCache(DB_FILE)))
_CLAUDE_HOOKS = AppHooks(exam_store=ExamStore(DB_FILE), classify_trust=_classify_trust,
                         persist_discovery=_persist_discovery, load_finding=_load_finding,
                         ingest_facts=_ingest_claude_facts)
_CLAUDE_BLUEPRINT, _CLAUDE_QUEUE = create_blueprint(DB_FILE, _CLAUDE_HOOKS)
app.register_blueprint(_CLAUDE_BLUEPRINT)


def _claude_queue():
    return _CLAUDE_QUEUE


# =============================================================================
# Live resources
#
# The Resource Library must not be a static list. Three things keep it current:
#   1. SSC's own notice board, read from the portal's public API (official by construction);
#   2. each YouTube channel's public upload feed (no API key);
#   3. a scheduled re-check of every resource link, so health badges are always recent.
# Plus verifier-added entries, so a promoted research finding can reach candidates without
# a code edit. Everything is cached in SQLite and refreshed on a timer, so page loads are
# fast and the upstream sites are not hammered.
# =============================================================================

FEED_MAX_AGE_SECONDS = 6 * 3600      # SSC notices and channel uploads
HEALTH_MAX_AGE_SECONDS = 12 * 3600   # link re-check
SSC_NOTICE_API = 'https://ssc.gov.in/api/general-website/portal/notice-boards'
SSC_ATTACHMENT_BASE = 'https://ssc.gov.in/api/attachment/'
_LIVE_UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36 GovOS-LiveFeed/1.0",
    "Accept": "application/json, application/xml, text/xml, */*"
}
_health_lock = threading.Lock()
_health_running = False
#: After a failed refresh a feed is not fetched again for this long (unless forced): while an
#: upstream was down, every request used to retry it and wait out its 25 s timeout.
FEED_RETRY_AFTER_FAILURE_SECONDS = 15 * 60
#: A forced refresh (?refresh=1) of a copy younger than this serves the copy: no upstream hammering.
FEED_MIN_FORCED_INTERVAL_SECONDS = 60
#: One upstream fetch in flight per feed; requests that arrive while it runs share its outcome.
_feed_flights = SingleFlight()
_feed_failures: dict = {}          # cache key -> (epoch of the failed refresh, its error)


def _now_iso():
    return datetime.now().isoformat(timespec='seconds')


def _age_seconds(iso_str):
    try:
        return (datetime.now() - datetime.fromisoformat(iso_str)).total_seconds()
    except Exception:
        return float('inf')


def _cache_get(key, max_age):
    conn = get_db_connection()
    row = conn.execute('SELECT payload_json, fetched_at, error FROM live_feed_cache WHERE cache_key = ?', (key,)).fetchone()
    conn.close()
    if not row:
        return None
    return {"payload": json.loads(row["payload_json"]), "fetchedAt": row["fetched_at"], "error": row["error"],
            "stale": _age_seconds(row["fetched_at"]) > max_age}


def _cache_put(key, payload, error=None):
    conn = get_db_connection()
    conn.execute('INSERT OR REPLACE INTO live_feed_cache (cache_key, payload_json, fetched_at, error) VALUES (?, ?, ?, ?)',
                 (key, json.dumps(payload), _now_iso(), error))
    conn.commit()
    conn.close()


def _fetch_ssc_notices():
    """Latest page of SSC's notice board, newest first, with each attachment as an absolute URL."""
    params = {'page': 1, 'limit': 40, 'key': 'createdAt', 'order': 'DESC', 'isPaginationRequired': 'true',
              'isAttachment': 'true', 'language': 'english',
              'attributes': 'id,headline,examId,contentType,startDate,endDate,language,createdAt'}
    req = urllib.request.Request(SSC_NOTICE_API + '?' + urlencode(params), headers=_LIVE_UA)
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode('utf-8', 'ignore'))
    # Only a reply that carries the board's own list can say the board is empty. Anything else (an error
    # body, a changed API) is a failed refresh, so the last good copy is kept: it used to be read as an
    # empty board and stored over it.
    rows = data.get('data') if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError('notice board reply carries no list of notices')
    items = []
    for row in rows:
        headline = ' '.join((row.get('headline') or '').split())
        files = []
        for att in row.get('attachments') or []:
            path = (att.get('path') or '').replace('\\', '/')
            if not path:
                continue
            files.append({"name": att.get('fileName') or path.rsplit('/', 1)[-1],
                          "url": SSC_ATTACHMENT_BASE + path,
                          "sizeKb": int((att.get('size') or 0) / 1024)})
        low = headline.lower()
        items.append({"id": row.get('id'), "headline": headline, "createdAt": (row.get('createdAt') or '')[:10],
                      "files": files,
                      "isCgl": 'combined graduate level' in low or 'cgl' in low})
    return items


def _fetch_channel_uploads(channel_id):
    """Newest uploads from a YouTube channel's public Atom feed."""
    req = urllib.request.Request(f'https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}', headers=_LIVE_UA)
    with urllib.request.urlopen(req, timeout=20) as resp:
        root = ET.fromstring(resp.read())
    # A feed with no entries is a channel with no uploads; a reply that is not an Atom feed says nothing.
    if root.tag != '{http://www.w3.org/2005/Atom}feed':
        raise ValueError(f'channel reply is not an Atom feed ({root.tag})')
    ns = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
    out = []
    for entry in root.findall('a:entry', ns)[:4]:
        vid = entry.findtext('yt:videoId', default='', namespaces=ns)
        if not vid:
            continue
        out.append({"videoId": vid,
                    "title": entry.findtext('a:title', default='', namespaces=ns),
                    "published": entry.findtext('a:published', default='', namespaces=ns)[:10],
                    "url": f'https://www.youtube.com/watch?v={vid}'})
    return out


def _feed_failed(cached, error):
    """The last good copy, saying its refresh failed; or nothing, saying why."""
    if cached:
        cached["error"] = f'refresh failed: {error}'
        return cached
    return {"payload": [], "fetchedAt": None, "error": str(error), "stale": True}


def _feed_record_failure(key, error):
    """Start the back-off for `key`; failures whose back-off is over are dropped, so the table stays
    bounded by the feeds failing now."""
    now = time.time()
    for k, (failed_at, _) in list(_feed_failures.items()):
        if now - failed_at >= FEED_RETRY_AFTER_FAILURE_SECONDS:
            _feed_failures.pop(k, None)
    _feed_failures[key] = (now, str(error))


def _feed_fetch(key, fetch, cached):
    """Fetch one feed upstream now and store it; a failure is recorded for the back-off and answered
    with the last good copy, or with nothing, saying why."""
    latest = _cache_get(key, FEED_MAX_AGE_SECONDS)
    if latest and not latest["stale"] and (not cached or latest["fetchedAt"] != cached["fetchedAt"]):
        return latest                          # refreshed by a fetch that finished a moment ago
    try:
        items = fetch(cached["payload"] if cached else [])
    except Exception as e:
        _feed_record_failure(key, e)
        return _feed_failed(cached, e)
    _cache_put(key, items)
    _feed_failures.pop(key, None)
    return {"payload": items, "fetchedAt": _now_iso(), "error": None, "stale": False}


def _feed_refresh(key, fetch, cached):
    """One upstream fetch per feed at a time. A request that arrives while it runs waits for it and
    gets its outcome -- a failure too -- instead of waiting its turn to fetch again: with the upstream
    down and nothing cached, queued requests used to retry it one after another (up to 60 s of waiting
    plus another 25 s fetch each). The wait is bounded by the one fetch's own timeout."""
    return _feed_flights.do(key, lambda: _feed_fetch(key, fetch, cached))


def _feed_refresh_behind(key, fetch, cached):
    """Refresh a stale feed in the background, unless a fetch for it is already in flight."""
    if not _feed_flights.in_flight(key):
        threading.Thread(target=_feed_refresh, args=(key, fetch, cached), name=f'govos-feed-{key}',
                         daemon=True).start()


def _feed_cached(key, fetch, *, force=False, in_request=True):
    """One upstream feed through its cache.

    Fresh: served. Stale, in a request: the last good copy is served at once (marked stale, with
    its fetch time) and refreshed behind it -- a request used to wait up to 25 s on the upstream.
    No copy yet, forced, or the background loop: fetched now. A feed whose refresh failed recently
    is not fetched again until FEED_RETRY_AFTER_FAILURE_SECONDS have passed."""
    cached = _cache_get(key, FEED_MAX_AGE_SECONDS)
    if cached and not cached["stale"] and not force:
        return cached
    if force and cached and _age_seconds(cached["fetchedAt"]) < FEED_MIN_FORCED_INTERVAL_SECONDS:
        return cached
    failed_at, error = _feed_failures.get(key, (0.0, ''))
    if not force and time.time() - failed_at < FEED_RETRY_AFTER_FAILURE_SECONDS:
        return _feed_failed(cached, error)
    if cached and in_request and not force:
        _feed_refresh_behind(key, fetch, cached)
        return cached
    return _feed_refresh(key, fetch, cached)


def _ssc_notices_cached(force=False, in_request=True):
    return _feed_cached('ssc-notices', lambda previous: _fetch_ssc_notices(), force=force, in_request=in_request)


#: UPSC's live board. upsc.gov.in was rebuilt on 19 Nov 2026: the old What's New page (`/whats-new`,
#: undated Drupal rows) is gone and its "Latest Updates" are built in the browser by script. Each active
#: examination's own page is server-rendered and lists every document with UPSC's upload date, so the
#: board is read from there: the Active Examinations list, then each examination's page.
UPSC_ROOT = 'https://www.upsc.gov.in'
UPSC_ACTIVE_EXAMS_URL = UPSC_ROOT + '/active-examinations/'
UPSC_MAX_EXAM_PAGES = 15


def _upsc_get(url):
    req = urllib.request.Request(url, headers={**_LIVE_UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read(4_000_000).decode('utf-8', 'ignore')


def _upsc_active_exams(page):
    """(name, absolute URL) of each examination the Active Examinations page links to, in page order."""
    from html import unescape
    exams = {}
    for m in re.finditer(r'<a[^>]+href="(/active-examinations/[a-z0-9][a-z0-9-]*/)"[^>]*>(.*?)</a>', page, re.S):
        label = re.search(r'aria-label="View details for ([^"]+)"', m.group(0))
        name = unescape(label.group(1)) if label else ' '.join(unescape(re.sub(r'<[^>]+>', ' ', m.group(2))).split())
        exams.setdefault(UPSC_ROOT + m.group(1), name.strip()[:200])
    return [(name, url) for url, name in exams.items() if name]


def _upsc_exam_documents(page):
    """Every document record an examination page carries in its embedded page data:
    [{type, title, url, date (ISO, or '' where UPSC printed none)}]. The visible table names each file
    only on a button; its address is in this data, which is UPSC's own."""
    text = page.replace('\\"', '"').replace('\\/', '/')
    months = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
    docs, seen = [], set()
    for obj in re.findall(r'\{[^{}]*"url":"https://www\.upsc\.gov\.in/uploads/[^"]+"[^{}]*\}', text):
        field = dict(re.findall(r'"(id|type|title|url|uploadDate|dateOfUpload)":"([^"]*)"', obj))
        url = field.get('url', '')
        # a document record names its type; the site's logo and images carry none. The Hindi copy of a
        # notification is its own record ("0-hin"); the English one stands for both.
        if not url or url in seen or not field.get('type') or field.get('id', '').endswith('-hin'):
            continue
        seen.add(url)
        raw = (field.get('uploadDate') or field.get('dateOfUpload') or '').strip()
        date = ''
        m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', raw)                   # 19/08/2026
        if m:
            date = f'{m.group(3)}-{m.group(2)}-{m.group(1)}'
        m = re.fullmatch(r'(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{4})', raw)    # 16 Sep 2026
        if m and m.group(2).lower() in months:
            date = f'{m.group(3)}-{months[m.group(2).lower()]:02d}-{int(m.group(1)):02d}'
        docs.append({"type": field['type'], "title": field.get('title') or '', "url": url.replace(' ', '%20'), "date": date})
    return docs


def _fetch_upsc_notices(previous):
    """UPSC's live board, newest first: one item per examination, document type and upload date (a day's
    fifty optional-subject question papers are one item, linked to the examination's page). Items carry
    UPSC's own upload date; `firstSeen` (when GovOS first saw the item) is kept for items UPSC left undated.

    A read that finds no examinations, or examination pages with no document data (a maintenance page,
    another redesign), is a failed refresh, never an empty board, so the last good copy stays."""
    import hashlib
    first_seen = {item["id"]: item.get("firstSeen") for item in (previous or []) if item.get("firstSeen")}
    today = _now_iso()[:10]
    exams = _upsc_active_exams(_upsc_get(UPSC_ACTIVE_EXAMS_URL))
    if not exams:
        raise ValueError("Active Examinations page lists no examinations")
    groups, pages_read = {}, 0
    for name, page_url in exams[:UPSC_MAX_EXAM_PAGES]:
        try:
            docs = _upsc_exam_documents(_upsc_get(page_url))
        except Exception:                                                 # noqa: BLE001 -- one page failing is not the board failing
            continue
        if docs:
            pages_read += 1
        for doc in docs:
            key = (page_url, doc["type"], doc["date"])
            group = groups.setdefault(key, {"name": name, "page": page_url, "type": doc["type"], "date": doc["date"], "docs": []})
            group["docs"].append(doc)
    if not pages_read:
        raise ValueError("no examination page carries document data")
    items = []
    for (page_url, kind, date), group in groups.items():
        docs = group["docs"]
        url = docs[0]["url"] if len(docs) == 1 else page_url
        headline = f'{kind}: {group["name"]}' + (f' ({len(docs)} documents)' if len(docs) > 1 else '')
        item_id = hashlib.sha1(f'{page_url}|{kind}|{date}|{url}'.encode('utf-8')).hexdigest()[:16]
        items.append({
            "id": item_id,
            "headline": headline[:300],
            "kind": kind[:80],
            "examName": group["name"],
            "examPage": page_url,
            "url": url,
            "documents": len(docs),
            "publishedDate": date or None,
            "isCse": bool(re.search(r'civil services', group["name"], re.I)),
            "firstSeen": first_seen.get(item_id, today)
        })
    items.sort(key=lambda i: (i["publishedDate"] or i["firstSeen"], i["examName"]), reverse=True)
    return items


def _upsc_notices_cached(force=False, in_request=True):
    return _feed_cached('upsc-notices', _fetch_upsc_notices, force=force, in_request=in_request)


def _channel_uploads_cached(channel_ids, force=False, in_request=True):
    """Each channel through its own cache entry (the same stale-while-refresh rules as the boards)."""
    def one(cid):
        got = _feed_cached(f'yt-{cid}', lambda previous, c=cid: _fetch_channel_uploads(c),
                           force=force, in_request=in_request)
        out = {"items": got["payload"], "fetchedAt": got["fetchedAt"]}
        if got.get("error"):
            out["error"] = got["error"]
        return cid, out
    if len(channel_ids) <= 1:
        return dict(one(cid) for cid in channel_ids)
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(one, channel_ids))


def _health_rows(urls=None):
    conn = get_db_connection()
    if urls:
        marks = ','.join('?' * len(urls))
        rows = conn.execute(f'SELECT url, status, http_code, checked_at FROM resource_link_health WHERE url IN ({marks})', urls).fetchall()
    else:
        rows = conn.execute('SELECT url, status, http_code, checked_at FROM resource_link_health').fetchall()
    conn.close()
    return [{"url": r["url"], "status": r["status"], "httpCode": r["http_code"], "checkedAt": r["checked_at"]} for r in rows]


def _store_health(results):
    conn = get_db_connection()
    for r in results:
        conn.execute('INSERT OR REPLACE INTO resource_link_health (url, status, http_code, checked_at) VALUES (?, ?, ?, ?)',
                     (r["url"], r["status"], r["httpCode"], r["checkedAt"]))
    conn.commit()
    conn.close()


def _recheck_links(urls):
    """Check a list of URLs and persist the results; guarded so only one sweep runs at a time."""
    global _health_running
    with _health_lock:
        if _health_running:
            return False
        _health_running = True
    try:
        results = _check_links(urls, spend_budget=False)
        _store_health(results)
        print(f"[LiveResources] link health: {len(results)} checked at {_now_iso()}")
        return True
    finally:
        with _health_lock:
            _health_running = False


def _health_due():
    """URLs never checked, or checked longer ago than the interval."""
    rows = _health_rows()
    return [r["url"] for r in rows if not r["checkedAt"] or _age_seconds(r["checkedAt"]) > HEALTH_MAX_AGE_SECONDS]


def _background_channel_refresh():
    conn = get_db_connection()
    keys = [r["cache_key"][3:] for r in conn.execute("SELECT cache_key FROM live_feed_cache WHERE cache_key LIKE 'yt-%'").fetchall()]
    conn.close()
    if keys:
        _channel_uploads_cached(keys, in_request=False)


def _background_refresh_loop():
    time.sleep(20)  # let the server come up first
    # Each step on its own: one failure (a locked database, an upstream down) used to skip every
    # later step for the hour.
    steps = (('link health', lambda: (lambda due: _recheck_links(due[:80]) if due else None)(_health_due())),
             ('SSC notices', lambda: _ssc_notices_cached(in_request=False)),
             ('UPSC examination pages', lambda: _upsc_notices_cached(in_request=False)),
             ('channel uploads', _background_channel_refresh))
    while True:
        for name, step in steps:
            try:
                step()
            except Exception as e:
                print(f"[LiveResources] background refresh error ({name}): {e}")
        time.sleep(3600)  # re-evaluate hourly; each feed refreshes only once its own interval has passed


def _start_background_refresh():
    t = threading.Thread(target=_background_refresh_loop, name='govos-live-refresh', daemon=True)
    t.start()


@app.route('/api/resources/live/status', methods=['GET'])
def live_resources_status():
    ssc = _cache_get('ssc-notices', FEED_MAX_AGE_SECONDS)
    rows = _health_rows()
    checked = [r["checkedAt"] for r in rows if r["checkedAt"]]
    return jsonify({
        "sscFetchedAt": ssc["fetchedAt"] if ssc else None,
        "upscFetchedAt": (_cache_get('upsc-notices', FEED_MAX_AGE_SECONDS) or {}).get("fetchedAt"),
        "healthLastRun": max(checked) if checked else None,
        "healthTracked": len(rows),
        "healthPending": len([r for r in rows if not r["checkedAt"]]),
        "feedIntervalHours": FEED_MAX_AGE_SECONDS // 3600,
        "healthIntervalHours": HEALTH_MAX_AGE_SECONDS // 3600
    })


@app.route('/api/resources/health/sync', methods=['POST'])
def resource_health_sync():
    """Register the library's URLs for scheduled checking and return what is known now.
    New URLs are checked in the background; the client polls again shortly after.

    Only URLs that pass the URL rule are registered (a refused one would be re-checked hourly for
    nothing), and none beyond LINK_MAX_TRACKED rows; the background check of new ones spends the
    outbound budget like any other request, and waits for the hourly sweep when it is spent."""
    from tools.claude_cli.discovery import validate_url_syntax
    limited = _link_rate_limited('sync')
    if limited:
        return limited
    urls, error = _link_urls_from_request()
    if error:
        return error
    conn = get_db_connection()
    tracked = conn.execute('SELECT COUNT(*) FROM resource_link_health').fetchone()[0]
    known = {r[0] for r in conn.execute('SELECT url FROM resource_link_health WHERE url IN (%s)' % ','.join('?' * len(urls)), urls)}
    for u in urls:
        if u in known or tracked >= LINK_MAX_TRACKED or not validate_url_syntax(u)[0]:
            continue
        conn.execute('INSERT OR IGNORE INTO resource_link_health (url, status, http_code, checked_at) VALUES (?, ?, ?, ?)', (u, 'PENDING', 0, None))
        tracked += 1
    conn.commit()
    conn.close()
    rows = _health_rows(urls)
    pending = [r["url"] for r in rows if not r["checkedAt"]]
    if pending and not _health_running and _LINK_BUDGET.take(len(pending)):
        threading.Thread(target=_recheck_links, args=(pending,), daemon=True).start()
    checked = [r["checkedAt"] for r in rows if r["checkedAt"]]
    return jsonify({"results": [r for r in rows if r["checkedAt"]], "pending": len(pending),
                    "lastRun": max(checked) if checked else None, "intervalHours": HEALTH_MAX_AGE_SECONDS // 3600})


@app.route('/api/resources/health/recheck', methods=['POST'])
def resource_health_recheck():
    """Force an immediate sweep of the given URLs (the library's "Verify all links now"). A URL checked in
    the last LINK_REUSE_SECONDS is answered from that check."""
    limited = _link_rate_limited('recheck')
    if limited:
        return limited
    urls, error = _link_urls_from_request()
    if error:
        return error
    results = _check_links(urls)
    if results is None:
        return _budget_exhausted()
    _store_health([r for r in results if not r.get("refused")])
    return jsonify({"results": results, "checked": len(results)})


@app.route('/api/resources/live/ssc-notices', methods=['GET'])
def live_ssc_notices():
    scope = (request.args.get('scope') or 'cgl').lower()
    limit = _int_arg('limit', 8, 1, 40)
    force = request.args.get('refresh') == '1'
    cached = _ssc_notices_cached(force=force)
    items = cached["payload"]
    if scope == 'cgl':
        items = [i for i in items if i["isCgl"]]
    return jsonify({"items": items[:limit], "total": len(cached["payload"]), "scope": scope,
                    "fetchedAt": cached["fetchedAt"], "stale": cached["stale"], "error": cached["error"],
                    "source": "https://ssc.gov.in/notice-board", "intervalHours": FEED_MAX_AGE_SECONDS // 3600})


@app.route('/api/resources/live/upsc-notices', methods=['GET'])
def live_upsc_notices():
    scope = (request.args.get('scope') or 'cse').lower()
    limit = _int_arg('limit', 8, 1, 40)
    cached = _upsc_notices_cached(force=request.args.get('refresh') == '1')
    items = cached["payload"]
    if scope == 'cse':
        items = [i for i in items if i["isCse"]]
    return jsonify({"items": items[:limit], "total": len(cached["payload"]), "scope": scope,
                    "fetchedAt": cached["fetchedAt"], "stale": cached["stale"], "error": cached["error"],
                    "source": UPSC_ACTIVE_EXAMS_URL, "intervalHours": FEED_MAX_AGE_SECONDS // 3600,
                    "note": "Read from each active examination's page on upsc.gov.in; publishedDate is UPSC's own "
                            "upload date, and firstSeen is when GovOS first saw the item."})


@app.route('/api/resources/live/channel-uploads', methods=['GET'])
def live_channel_uploads():
    limited = _link_rate_limited('channels')
    if limited:
        return limited
    requested = [i.strip() for i in (request.args.get('ids') or '').split(',') if i.strip()]
    if len(requested) > 16:
        return jsonify({"error": "TOO_MANY_CHANNELS", "limit": 16}), 413
    # A real channel id only: each distinct id is one YouTube fetch and one failure-cache entry.
    ids = list(dict.fromkeys(i for i in requested if _YOUTUBE_CHANNEL_ID.fullmatch(i)))
    if not ids:
        return jsonify({"channels": {}})
    return jsonify({"channels": _channel_uploads_cached(ids, force=request.args.get('refresh') == '1'),
                    "intervalHours": FEED_MAX_AGE_SECONDS // 3600})


_ADDITION_SOURCE_KIND = {'OFFICIAL': 'OFFICIAL', 'TRUSTED_PUBLIC': 'TRUSTED_PUBLIC', 'UNVERIFIED': 'THIRD_PARTY'}


def _addition_source_kind(url, exam_id=''):
    """OFFICIAL, GOVERNMENT_SITE, TRUSTED_PUBLIC or THIRD_PARTY, by the server's own rule. It is computed on every
    read and never stored or taken from a request, so a coaching site can not be added as official.

    Officiality is ownership: OFFICIAL only for a link on the estate of the exam's own authority (its
    officialDomain's registered domain). Any other Indian government host is GOVERNMENT_SITE -- a ministry's or
    another commission's page is not this authority's statement. It used to be OFFICIAL for any .gov.in/.nic.in."""
    from tools.exam_authoring.sources import estate_of
    from tools.exam_builder.source_trust import bare_host
    host_kind = _classify_trust(url)
    exam = _sources_exam_store().get(exam_id) if exam_id else None
    estate = _exam_estate(exam) if exam else ''
    if estate and estate_of(bare_host(url)) == estate:
        return 'OFFICIAL'
    if host_kind == 'OFFICIAL':
        return 'GOVERNMENT_SITE'
    return _ADDITION_SOURCE_KIND[host_kind]


def _addition_row(r):
    return {"id": r["id"], "title": r["title"], "url": r["url"], "subject": r["subject"],
            "resourceFormat": r["resource_format"], "author": r["author"], "description": r["description"],
            "addedAt": r["added_at"], "addedFrom": r["added_from"], "findingId": r["finding_id"],
            "examId": r["exam_id"], "sourceKind": _addition_source_kind(r["url"], r["exam_id"] or '')}


@app.route('/api/resources/additions', methods=['GET', 'POST'])
def resource_additions():
    if request.method == 'POST':
        denied = admin_denied()
        if denied is not None:
            return denied
    if request.method == 'GET':
        # `exam_id` returns only that exam's additions; without it, all of them (the Trust Panel's own view).
        exam_id = (request.args.get('exam_id') or '').strip()
        conn = get_db_connection()
        if exam_id:
            rows = conn.execute('SELECT * FROM resource_additions WHERE retired = 0 AND exam_id = ? '
                                'ORDER BY added_at DESC', (exam_id,)).fetchall()
        else:
            rows = conn.execute('SELECT * FROM resource_additions WHERE retired = 0 ORDER BY added_at DESC').fetchall()
        conn.close()
        return jsonify({"additions": [_addition_row(r) for r in rows]})
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    url = (data.get('url') or '').strip()
    if not title or not url.startswith(('http://', 'https://')):
        return jsonify({"error": "title and an http(s) url are required"}), 400
    exam_id = (data.get('examId') or '').strip()
    if not exam_id:
        return jsonify({"error": "examId is required: a resource belongs to one exam's library"}), 400
    if not re.fullmatch(r'[A-Za-z0-9._:-]{1,120}', exam_id):
        return jsonify({"error": "examId must be a plain exam identifier"}), 400
    # An addition that says it comes from research must come from a finding a person promoted, and
    # carry that finding's own link. The Trust Panel only offers the button for PROMOTED findings,
    # but the server took any findingId -- or a different URL under a promoted one's number.
    finding_id = data.get('findingId')
    if finding_id is not None:
        try:
            finding_id = int(finding_id)
        except (TypeError, ValueError):
            return jsonify({"error": "findingId must be a research finding's number"}), 400
        conn = get_db_connection()
        finding = conn.execute('SELECT url, review_status FROM research_findings WHERE id = ?',
                               (finding_id,)).fetchone()
        conn.close()
        if finding is None:
            return jsonify({"error": f"there is no research finding #{finding_id}"}), 400
        if finding["review_status"] != 'PROMOTED':
            return jsonify({"error": "a research finding reaches candidates only after a person promotes it",
                            "reviewStatus": finding["review_status"]}), 409
        if (finding["url"] or '').strip() != url:
            return jsonify({"error": "an addition from a finding must carry that finding's own link"}), 409
    kind = _addition_source_kind(url, exam_id)
    lower = url.lower()
    # Only an official host may be filed as an official portal; anything else is an external page.
    fmt = data.get('resourceFormat') or ('DIRECT_PDF' if lower.endswith('.pdf')
                                         else 'OFFICIAL_PORTAL' if kind == 'OFFICIAL' else 'EXTERNAL_PAGE')
    if kind != 'OFFICIAL' and fmt == 'OFFICIAL_PORTAL':
        fmt = 'EXTERNAL_PAGE'
    row = {
        "id": f"add-{int(time.time() * 1000)}",
        "title": title[:200],
        "url": url,
        "subject": data.get('subject') or 'Official Gazette',
        "resource_format": fmt,
        "author": (data.get('author') or urlparse(url).netloc)[:160],
        "description": (data.get('description') or (
            f'Added by the GovOS verifier from a live official-domain search on {_now_iso()[:10]}.' if kind == 'OFFICIAL'
            else f'A government website added by the GovOS verifier on {_now_iso()[:10]}. It is not this exam\'s '
                 f'authority\'s own site, so it is not the authority\'s statement, and GovOS has not fact-checked it.'
            if kind == 'GOVERNMENT_SITE'
            else f'A third-party page added by the GovOS verifier on {_now_iso()[:10]}. It is not an official source '
                 f'and GovOS has not fact-checked what it publishes.'))[:1200],
        "added_at": _now_iso(),
        "added_from": data.get('addedFrom') or 'TRUST_PANEL',
        "finding_id": finding_id,
        "exam_id": exam_id
    }
    row["id"] = f"{row['id']}-{os.urandom(2).hex()}"     # two adds in one millisecond collided on the id
    conn = get_db_connection()
    # The same link added to the same exam twice (a double click, a retried request) is one addition: the
    # check and the insert share one write transaction, so two requests at once cannot both pass the check.
    conn.execute('BEGIN IMMEDIATE')
    same = conn.execute('SELECT * FROM resource_additions WHERE retired = 0 AND exam_id = ? AND url = ?',
                        (exam_id, url)).fetchone()
    if same is not None:
        conn.rollback()
        conn.close()
        return jsonify({"addition": _addition_row(same), "deduplicated": True, "health": _health_rows([url])})
    conn.execute("""INSERT INTO resource_additions (id, title, url, subject, resource_format, author, description, added_at, added_from, finding_id, exam_id)
                    VALUES (:id, :title, :url, :subject, :resource_format, :author, :description, :added_at, :added_from, :finding_id, :exam_id)""", row)
    conn.commit()
    conn.close()
    _store_health([_check_one_link(url)])
    conn = get_db_connection()
    saved = conn.execute('SELECT * FROM resource_additions WHERE id = ?', (row["id"],)).fetchone()
    conn.close()
    return jsonify({"addition": _addition_row(saved), "health": _health_rows([url])})


@app.route('/api/resources/additions/<addition_id>/retire', methods=['POST'])
@admin_required
def retire_resource_addition(addition_id):
    conn = get_db_connection()
    cur = conn.execute('UPDATE resource_additions SET retired = 1 WHERE id = ?', (addition_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        return jsonify({"error": "not found"}), 404
    return jsonify({"retired": addition_id})


# =============================================================================
# Syllabus: watched on the notice board, revised only by a verifier
#
# The syllabus in the register carries the date it was verified. SSC's notice board is
# already cached here; the notices that can change a syllabus are the exam's own notice and
# any corrigendum, addendum or revision to it. `watch` lists those dated after the verified
# date. `revisions` stores what a verifier decided after reading one, citing it. The
# frontend merges active revisions over the seed - the board itself never edits the syllabus.
# =============================================================================

SYLLABUS_CHANGE_WORDS = re.compile(r'corrigend|addend|revis|amend|modif|syllab|scheme of exam|pattern|notice of', re.I)


def _syllabus_watch_items(exam_id, since):
    """Notices on the cached official board that may change this exam's syllabus, newest first.
    Both boards carry the authority's own date (SSC's publication date, UPSC's upload date); a UPSC item
    UPSC left undated is judged by the date GovOS first saw it."""
    if exam_id.startswith('exam-ssc'):
        cached = _ssc_notices_cached(force=False)
        hits = []
        for item in cached["payload"]:
            if not item["isCgl"]:
                continue
            if since and item["createdAt"] <= since:
                continue
            if not SYLLABUS_CHANGE_WORDS.search(item["headline"]):
                continue
            hits.append(item)
        return {"items": hits, "fetchedAt": cached["fetchedAt"], "stale": cached["stale"], "error": cached["error"],
                "source": "https://ssc.gov.in/notice-board"}
    if exam_id.startswith('exam-upsc'):
        cached = _upsc_notices_cached(force=False)
        hits = []
        for item in cached["payload"]:
            if not item["isCse"]:
                continue
            dated = item.get("publishedDate") or item["firstSeen"]
            if since and dated <= since:
                continue
            if not SYLLABUS_CHANGE_WORDS.search(item["headline"]):
                continue
            # the Syllabus section renders SSC-shaped items: give it the same fields
            hits.append({"id": item["id"], "headline": item["headline"], "createdAt": dated,
                         "files": [{"name": item["kind"] or "Open", "url": item["url"], "sizeKb": 0}], "isCgl": False})
        return {"items": hits, "fetchedAt": cached["fetchedAt"], "stale": cached["stale"], "error": cached["error"],
                "source": UPSC_ACTIVE_EXAMS_URL,
                "note": "Read from each active examination's page on upsc.gov.in; each item carries UPSC's upload date."}
    return None


@app.route('/api/syllabus/watch', methods=['GET'])
def syllabus_watch():
    exam_id = request.args.get('exam_id') or ''
    since = request.args.get('since') or ''
    found = _syllabus_watch_items(exam_id, since)
    if found is None:
        return jsonify({"items": [], "fetchedAt": None, "stale": False, "error": None, "source": None,
                        "note": "No live notice board is wired for this exam yet."})
    return jsonify(found)


def _revision_row(r):
    return {"id": r["id"], "examId": r["exam_id"], "kind": r["kind"], "topicId": r["topic_id"],
            "topic": json.loads(r["topic_json"]) if r["topic_json"] else None, "note": r["note"],
            "noticeTitle": r["notice_title"], "noticeUrl": r["notice_url"], "noticeDate": r["notice_date"],
            "appliedAt": r["applied_at"], "appliedBy": r["applied_by"]}


@app.route('/api/syllabus/revisions', methods=['GET', 'POST'])
def syllabus_revisions():
    if request.method == 'POST':
        denied = admin_denied()
        if denied is not None:
            return denied
    if request.method == 'GET':
        exam_id = request.args.get('exam_id') or ''
        conn = get_db_connection()
        if exam_id:
            rows = conn.execute('SELECT * FROM syllabus_revisions WHERE retired = 0 AND exam_id = ? ORDER BY applied_at ASC', (exam_id,)).fetchall()
        else:
            rows = conn.execute('SELECT * FROM syllabus_revisions WHERE retired = 0 ORDER BY applied_at ASC').fetchall()
        conn.close()
        return jsonify({"revisions": [_revision_row(r) for r in rows]})

    data = request.get_json(silent=True) or {}
    exam_id = (data.get('examId') or '').strip()
    kind = (data.get('kind') or '').strip().upper()
    topic_id = (data.get('topicId') or '').strip() or None
    topic = data.get('topic') if isinstance(data.get('topic'), dict) else None
    notice_url = (data.get('noticeUrl') or '').strip()
    if not exam_id or kind not in ('ADD', 'AMEND', 'RETIRE'):
        return jsonify({"error": "examId and a kind of ADD, AMEND or RETIRE are required"}), 400
    if kind in ('AMEND', 'RETIRE') and not topic_id:
        return jsonify({"error": "topicId is required to amend or retire a topic"}), 400
    if kind in ('ADD', 'AMEND') and not topic:
        return jsonify({"error": "topic fields are required to add or amend"}), 400
    if kind == 'ADD' and not (topic.get('topicName') and topic.get('subject')):
        return jsonify({"error": "a new topic needs at least a subject and a topicName"}), 400
    if notice_url and not notice_url.startswith(('http://', 'https://')):
        return jsonify({"error": "noticeUrl must be http(s)"}), 400
    if not notice_url and not (data.get('note') or '').strip():
        return jsonify({"error": "cite the notice (noticeUrl) or say why (note); a change needs a basis"}), 400

    clean_topic = None
    if topic:
        clean_topic = {
            "subject": topic.get('subject'),
            "tier": topic.get('tier') or 'BOTH',
            "topicName": (topic.get('topicName') or '')[:200],
            "subtopics": [str(x)[:120] for x in (topic.get('subtopics') or []) if str(x).strip()][:20],
            "weightagePercentage": topic.get('weightagePercentage'),
            "avgQuestions": topic.get('avgQuestions'),
            "isHighYield": bool(topic.get('isHighYield')) if topic.get('isHighYield') is not None else None
        }
    row = {
        "id": f"rev-{int(time.time() * 1000)}-{os.urandom(2).hex()}",
        "exam_id": exam_id,
        "kind": kind,
        "topic_id": topic_id if kind != 'ADD' else None,
        "topic_json": json.dumps(clean_topic) if clean_topic else None,
        "note": (data.get('note') or '')[:1000] or None,
        "notice_title": (data.get('noticeTitle') or '')[:300] or None,
        "notice_url": notice_url or None,
        "notice_date": (data.get('noticeDate') or '')[:10] or None,
        "applied_at": _now_iso(),
        "applied_by": (data.get('appliedBy') or 'GovOS verifier')[:120]
    }
    conn = get_db_connection()
    # An identical active revision is the same revision: a second ADD used to put the topic on the syllabus twice.
    conn.execute('BEGIN IMMEDIATE')
    same = conn.execute('SELECT * FROM syllabus_revisions WHERE retired = 0 AND exam_id = ? AND kind = ? '
                        'AND topic_id IS ? AND topic_json IS ? AND notice_url IS ? AND note IS ?',
                        (row["exam_id"], row["kind"], row["topic_id"], row["topic_json"], row["notice_url"],
                         row["note"])).fetchone()
    if same is not None:
        conn.rollback()
        conn.close()
        return jsonify({"revision": _revision_row(same), "deduplicated": True})
    conn.execute("""INSERT INTO syllabus_revisions (id, exam_id, kind, topic_id, topic_json, note, notice_title, notice_url, notice_date, applied_at, applied_by)
                    VALUES (:id, :exam_id, :kind, :topic_id, :topic_json, :note, :notice_title, :notice_url, :notice_date, :applied_at, :applied_by)""", row)
    conn.commit()
    saved = conn.execute('SELECT * FROM syllabus_revisions WHERE id = ?', (row["id"],)).fetchone()
    conn.close()
    return jsonify({"revision": _revision_row(saved)})


@app.route('/api/syllabus/revisions/<revision_id>/retire', methods=['POST'])
@admin_required
def retire_syllabus_revision(revision_id):
    conn = get_db_connection()
    cur = conn.execute('UPDATE syllabus_revisions SET retired = 1 WHERE id = ?', (revision_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        return jsonify({"error": "not found"}), 404
    return jsonify({"retired": revision_id})


# =============================================================================
# Universal Canonical Exam Fact Overlays API (Phase 1)
# =============================================================================

def _overlay_row(r):
    scope_d = json.loads(r['target_scope_json']) if r['target_scope_json'] else None
    prev_v = json.loads(r['previous_value_json']) if r['previous_value_json'] else None
    return {
        'id': r['id'],
        'examId': r['exam_id'],
        'cycle': r['cycle'],
        'domain': r['domain'],
        'targetId': r['target_id'],
        'targetScope': scope_d,
        'kind': r['kind'],
        'value': json.loads(r['value_json']),
        'provenance': json.loads(r['provenance_json']),
        'status': r['status'],
        'supersedesId': r['supersedes_id'],
        'previousValue': prev_v,
        'effectiveDate': r['effective_date'],
        'conflictNote': r['conflict_note'],
        'createdAt': r['created_at'],
        'createdBy': r['created_by'],
        'retired': bool(r['retired'])
    }


@app.route('/api/exams/<exam_id>/overlays', methods=['GET', 'POST'])
def exam_overlays(exam_id):
    if request.method == 'POST':
        denied = admin_denied()
        if denied is not None:
            return denied
    if request.method == 'GET':
        cycle = request.args.get('cycle')
        domain = request.args.get('domain')
        conn = get_db_connection()
        query = "SELECT * FROM exam_fact_overlays WHERE exam_id = ? AND retired = 0 AND status IN ('VERIFIED', 'NOT_PUBLISHED') AND kind != 'CONFLICT'"
        params = [exam_id]
        if cycle:
            query += " AND cycle = ?"
            params.append(cycle)
        if domain:
            query += " AND domain = ?"
            params.append(domain)
        query += " ORDER BY created_at ASC"
        rows = conn.execute(query, params).fetchall()
        conn.close()
        return jsonify({"overlays": [_overlay_row(r) for r in rows]})

    # POST: Strictly validated machine overlay (server-side verification enforcement)
    data = request.get_json(silent=True) or {}
    data['examId'] = exam_id
    from tools.exam_builder.overlay import ExamFactOverlay, OverlayStore, validate_overlay
    try:
        overlay = ExamFactOverlay.from_dict(data)
    except Exception as exc:
        return jsonify({"error": f"Malformed overlay payload: {exc}"}), 400

    errors = validate_overlay(overlay)
    if errors:
        return jsonify({"error": "Validation failed", "details": errors}), 400

    # Ensure client cannot bypass verification
    if overlay.status not in ('VERIFIED', 'NOT_PUBLISHED'):
        return jsonify({"error": f"Only VERIFIED or NOT_PUBLISHED facts can be registered as active overlays (got {overlay.status})"}), 400

    store = OverlayStore(DB_FILE)
    saved = store.record(overlay)
    return jsonify({"overlay": saved.to_dict()}), 201


@app.route('/api/exams/overlays/<overlay_id>/retire', methods=['POST'])
@admin_required
def retire_exam_overlay(overlay_id):
    from tools.exam_builder.overlay import OverlayStore
    store = OverlayStore(DB_FILE)
    success = store.retire(overlay_id)
    if not success:
        return jsonify({"error": "overlay not found"}), 404
    return jsonify({"retired": overlay_id})


# =============================================================================
# Runtime Exam Registry API (Phase 3) — the runtime home for machine-acquired exams.
#
# The frontend's exam universe is authored ALL_EXAMS (compiled from src/data.ts) UNION the
# published runtime exams served here; overlays then apply exactly as for authored exams.
# There is deliberately NO client-side insert: a runtime exam can only enter the registry
# through the server-side engine (build_exam), which runs the existing publication gate.
# =============================================================================

_exam_registries: dict = {}


def _exam_registry():
    """One registry object per database: constructing one runs its table DDL and a commit, which every
    GET of the exam list used to do."""
    from tools.exam_builder.materialize import ExamRegistry
    registry = _exam_registries.get(DB_FILE)
    if registry is None:
        registry = _exam_registries[DB_FILE] = ExamRegistry(DB_FILE)
    return registry


@app.route('/api/exams', methods=['GET'])
def list_runtime_exams():
    records = _exam_registry().list_published()
    return jsonify({"exams": [r.exam for r in records], "origin": "MACHINE_ACQUIRED",
                    "count": len(records)})


@app.route('/api/exams/<exam_id>', methods=['GET'])
def get_runtime_exam(exam_id):
    cycle = request.args.get('cycle')
    rec = _exam_registry().get(exam_id, cycle)
    if rec is None:
        return jsonify({"error": "no published runtime exam with that id" + (f" for cycle {cycle}" if cycle else ""),
                        "examId": exam_id}), 404
    return jsonify({"exam": rec.exam, "origin": "MACHINE_ACQUIRED", "registry": rec.meta()})


@app.route('/api/exams/build', methods=['POST'])
@admin_required
def build_runtime_exam():
    """Queue a server-side, gate-controlled build of one exam into the runtime registry.

    The client supplies only a name and a cycle (and whether Claude may review what the rules left
    undecided). Every fact comes from the authority's own documents through the universal pipeline,
    nothing is published unless the existing publication gate returns PASS, and the client can never
    declare VERIFIED or PUBLISHED itself. The build runs as a background job; poll the returned URL."""
    data = request.get_json(silent=True) or {}
    query = (data.get('query') or data.get('exam') or '').strip()
    year = str(data.get('year') or data.get('cycle') or '').strip()
    if not query:
        return jsonify({"error": "query (the exam name) is required"}), 400
    use_claude = bool(data.get('claude', data.get('useClaude', False)))
    limited = _admin_rate_limited('exam-build', limit=6)
    if limited:
        return limited
    if use_claude:
        health = _claude_gateway().health()
        if not health.get('ready'):
            return _claude_unavailable_response(health)
    try:
        job, deduplicated, _token = _claude_queue().submit(
            'BUILD_EXAM', {"query": query, "year": year, "useClaude": use_claude},
            cycle=year, requested_by='admin', role='admin')
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"jobId": job.id, "status": job.status.value, "deduplicated": deduplicated,
                    "pollUrl": "/api/claude/jobs/" + job.id}), 202



# =============================================================================
# Authority source discovery
#
# A bounded walk of an exam's authority from that exam's verified official address
# (tools/exam_builder/authority_discovery.py). The walk is a job; the stored run is an audit
# record of what one traversal saw, never a fact. What an exam's page may show is projected
# from the latest run on read, so a classification fix applies without walking again.
# =============================================================================

def _sources_exam_store():
    # The queue's own store (the same one the job reads), so the routes and the job agree on what
    # an exam is -- and a test that points the queue at a temporary database moves both.
    return _claude_queue().hooks.exam_store


def _exam_estate(exam):
    from tools.exam_authoring.sources import estate_of
    from tools.exam_builder.source_trust import bare_host
    domain = str((exam or {}).get('officialDomain') or '')
    return estate_of(bare_host(domain)) if domain else ''


@app.route('/api/sources/discover', methods=['POST'])
@admin_required
def queue_authority_discovery():
    data = request.get_json(silent=True) or {}
    exam_id = str(data.get('examId') or data.get('exam_id') or '').strip()
    use_claude = bool(data.get('useClaude', data.get('claude', False)))
    if not exam_id:
        return jsonify({"error": "examId is required"}), 400
    if _sources_exam_store().get(exam_id) is None:
        return jsonify({"error": "no such exam", "examId": exam_id}), 404
    limited = _admin_rate_limited('source-discovery', limit=6)
    if limited:
        return limited
    if use_claude:
        health = _claude_gateway().health()
        if not health.get('ready'):
            return _claude_unavailable_response(health)
    payload = {"examId": exam_id}
    if use_claude:
        payload["useClaude"] = True
    try:
        job, deduplicated, _token = _claude_queue().submit('DISCOVER_AUTHORITY', payload, exam_id=exam_id,
                                                           requested_by='admin', role='admin')
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"jobId": job.id, "status": job.status.value, "deduplicated": deduplicated,
                    "pollUrl": "/api/claude/jobs/" + job.id}), 202


_source_stores: dict = {}
#: Projections of stored walks, keyed by (database, exam, run id, the exam inputs the projection reads).
#: A run is never overwritten, so a key's projection never changes; a new walk is a new run id, and a
#: restart (a classification fix) clears the memo. Every section of an exam page asks for this, and
#: each request used to load and re-project the whole walk (~600 nodes for one commission).
_projection_memo: "OrderedDict[tuple, dict]" = OrderedDict()
_projection_memo_lock = threading.Lock()
PROJECTION_MEMO_SIZE = 32


def _source_store():
    """One store per database: constructing one runs its table DDL and a commit."""
    from tools.exam_builder.source_graph import SourceGraphStore
    store = _source_stores.get(DB_FILE)
    if store is None:
        store = _source_stores[DB_FILE] = SourceGraphStore(DB_FILE)
    return store


@app.route('/api/sources/exam/<exam_id>', methods=['GET'])
def exam_discovered_sources(exam_id):
    """What the latest walk of this exam's authority offers its sections, or an honest "not walked"."""
    from tools.exam_builder.authority_discovery import project_for_exam
    import re as _re
    exam = _sources_exam_store().get(exam_id)
    if exam is None:
        return jsonify({"error": "no such exam", "examId": exam_id}), 404
    estate = _exam_estate(exam)
    store = _source_store()
    run_id = store.latest_id(estate) if estate else None
    if run_id is None:
        return jsonify({"examId": exam_id, "state": "NOT_DISCOVERED", "estate": estate,
                        "note": "GovOS has not walked this authority's site yet. That is a gap here, "
                                "not a statement about what the authority publishes."})
    m = _re.search(r'-(20[0-9]{2})(?:-[0-9]{2,4})?$', exam_id)
    inputs = (str(exam.get('title') or ''), str(exam.get('authorityName') or ''),
              str(exam.get('officialDomain') or ''), str(exam.get('cycle') or (m.group(1) if m else '')))
    key = (DB_FILE, exam_id, run_id, estate) + inputs
    with _projection_memo_lock:
        projection = _projection_memo.get(key)
        if projection is not None:
            _projection_memo.move_to_end(key)
    if projection is None:
        run = store.get(run_id)
        if run is None:
            return jsonify({"examId": exam_id, "state": "NOT_DISCOVERED", "estate": estate,
                            "note": "GovOS has not walked this authority's site yet. That is a gap here, "
                                    "not a statement about what the authority publishes."})
        projection = project_for_exam(run, exam_id=exam_id, title=inputs[0], authority_name=inputs[1],
                                      authority_domain=inputs[2], cycle=inputs[3])
        projection.update({"state": "DISCOVERED", "estate": estate})
        with _projection_memo_lock:
            _projection_memo[key] = projection
            while len(_projection_memo) > PROJECTION_MEMO_SIZE:
                _projection_memo.popitem(last=False)
    return jsonify(projection)


@app.route('/api/sources/runs', methods=['GET'])
@admin_required
def list_source_runs():
    from tools.exam_builder.source_graph import SourceGraphStore
    try:
        limit = int(request.args.get('limit', 20))
    except ValueError:
        limit = 20
    return jsonify({"runs": SourceGraphStore(DB_FILE).list(limit=limit)})


@app.route('/api/sources/runs/<run_id>/coverage', methods=['GET'])
@admin_required
def source_run_coverage(run_id):
    from tools.exam_builder.source_graph import SourceGraphStore, coverage_report
    run = SourceGraphStore(DB_FILE).get(run_id)
    if run is None:
        return jsonify({"error": "no such run"}), 404
    return jsonify(coverage_report(run))


# =============================================================================
# Reading a candidate's scorecard
#
# SSC publishes scorecards as generated PDFs, which carry real text: it can be pulled out
# with zlib and a regex, so GovOS reads the marks rather than asking the candidate to work
# out their own status. The file is parsed in memory and never written anywhere.
#
# Text in these PDFs is laid out character by character ("M a r k s   O b t a i ned"), so
# every match has to tolerate spaces inside words. Whatever is read is sent back for the
# candidate to confirm — a misread number must never silently become their result.
# =============================================================================

MAX_UPLOAD_BYTES = 8 * 1024 * 1024

# Decoding an upload -- PDF text, OCR of a scan or a photo -- lives in tools/scorecard_decode.py: every
# attacker-controlled size is bounded there (streamed, capped inflate; image dimensions checked before
# any decode or upscale) and the third-party decoders run in a memory-capped, time-limited child process,
# so no upload can exhaust this server's memory. Its module docstring has the limits and why.
from tools.scorecard_decode import (UploadRejected, check_image_size, decode_isolated, image_header_size,
                                    ocr_available as _ocr_available, preflight_pdf)


OCR_INSTALL_HINT = "pip install rapidocr-onnxruntime pymupdf pillow numpy, then restart python app.py"


def _clean_ocr_text(text):
    """Normalize OCR text, typos, commas in decimals, and kerning."""
    t = text
    # Fix common OCR typos in keywords
    t = re.sub(r'\bseore\b', 'score', t, flags=re.I)
    t = re.sub(r'\bcatl\b', 'cat1', t, flags=re.I)
    # Replace commas or colons between digits with dots: 158,75 -> 158.75, 158:75 -> 158.75
    t = re.sub(r'(?<=\d)[,:](?=\d)', '.', t)
    # Spaces around decimal dots: 158 . 75 -> 158.75
    t = re.sub(r'(?<=\d)\s*\.\s*(?=\d)', '.', t)
    # Join isolated single digits: '1 5 8 . 7 5' -> '158.75'
    for _ in range(3):
        t = re.sub(r'(?<=\b\d)\s+(?=\d\b)', '', t)
    t = re.sub(r'(?<=\d)\s*\.\s*(?=\d)', '.', t)
    return t


def _parse_scorecard(text, exam_id=''):
    """
    Rigorously parses government exam scorecards according to each exam's specific structure
    (UPSC Civil Services, SSC CGL, IBPS PO, APPSC, etc.).
    Extracts marks, category, roll number, qualification status, and stage-specific scores.
    """
    cleaned = _clean_ocr_text(text)
    lines = [line.strip() for line in cleaned.split('\n') if line.strip()]
    full_text = ' '.join(lines)
    fields = {}
    notes = []

    # Detect exam authority from exam_id hint or document text
    is_upsc = ('upsc' in exam_id or 'cse' in exam_id) or bool(re.search(r'\b(?:upsc|union\s+public\s+service|civil\s+services|dholpur\s+house|cs\s*\((?:p|main|prelim)\))\b', full_text, re.I))
    is_ibps = ('ibps' in exam_id) or bool(re.search(r'\b(?:ibps|institute\s+of\s+banking|probationary\s+officer)\b', full_text, re.I))
    is_appsc = ('appsc' in exam_id) or bool(re.search(r'\b(?:appsc|andhra\s+pradesh\s+public\s+service)\b', full_text, re.I))

    # 1. Roll Number & Registration Number
    roll_match = re.search(r'(?:roll\s*(?:no|number)|rollno|ticket\s*no)\s*[:\-]?\s*(\d{6,12})', full_text, re.I)
    if not roll_match:
        roll_match = re.search(r'\b(\d{7,11})\b', full_text)
    if roll_match:
        roll_str = roll_match.group(1)
        fields['rollNumber'] = roll_str

    ignored_numbers = set()
    if 'rollNumber' in fields:
        try:
            ignored_numbers.add(float(fields['rollNumber']))
            ignored_numbers.add(float(fields['rollNumber'][:3]))
        except Exception:
            pass
    for yr in [2020.0, 2021.0, 2022.0, 2023.0, 2024.0, 2025.0, 2026.0, 2027.0]:
        ignored_numbers.add(yr)

    # 2. Category Detection
    cat_code_map = {'0': 'EWS', '1': 'SC', '2': 'ST', '3': 'ESM', '4': 'PwBD', '5': 'PwBD', '6': 'OBC', '7': 'PwBD', '8': 'PwBD', '9': 'UR'}
    cat_found = None
    
    # Priority A: Check lines near category headers (Cat1, Cat, Category, Community)
    for i, l in enumerate(lines):
        if re.search(r'\b(?:cat(?:egory|1|l)?|community)\b', l, re.I):
            window = ' '.join(lines[max(0, i-1):min(len(lines), i+2)])
            ews_m = re.search(r'\bews\s*[\(\[]?\s*[0o]?\s*[\)\]]?', window, re.I)
            if ews_m:
                cat_found = 'EWS'
                break
            obc_m = re.search(r'\bobc(?:-ncl)?\s*[\(\[]?\s*6?\s*[\)\]]?', window, re.I)
            if obc_m:
                cat_found = 'OBC'
                break
            sc_m = re.search(r'\bsc\s*[\(\[]?\s*1?\s*[\)\]]?', window, re.I)
            if sc_m:
                cat_found = 'SC'
                break
            st_m = re.search(r'\bst\s*[\(\[]?\s*2?\s*[\)\]]?', window, re.I)
            if st_m:
                cat_found = 'ST'
                break
            pwbd_m = re.search(r'\b(?:pwbd[- ]?[1-5]?|pwd|divyang)\b', window, re.I)
            if pwbd_m:
                cat_found = 'PwBD'
                break
            esm_m = re.search(r'\b(?:esm|ex-servicemen)\b', window, re.I)
            if esm_m:
                cat_found = 'ESM'
                break
            ur_m = re.search(r'\b(?:ur|unreserved)\b|\bgeneral\b(?!\s+(?:intelligence|awareness|studies|science|english|ability|knowledge|\d))', window, re.I)
            if ur_m:
                cat_found = 'General' if is_upsc else 'UR'
                break
            code_m = re.search(r'\b([0-9])\b', l)
            if code_m and code_m.group(1) in cat_code_map:
                cat_found = cat_code_map[code_m.group(1)]
                break

    # Priority B: Whole document search
    if not cat_found:
        if re.search(r'\bews\b', full_text, re.I):
            cat_found = 'EWS'
        elif re.search(r'\bobc(?:-ncl)?\b', full_text, re.I):
            cat_found = 'OBC'
        elif re.search(r'\bsc\b(?!\s*score)', full_text, re.I):
            cat_found = 'SC'
        elif re.search(r'\bst\b', full_text, re.I):
            cat_found = 'ST'
        elif re.search(r'\b(?:pwbd[- ]?[1-5]?|pwd|divyang)\b', full_text, re.I):
            cat_found = 'PwBD'
        elif re.search(r'\b(?:esm|ex-servicemen)\b', full_text, re.I):
            cat_found = 'ESM'
        elif re.search(r'\b(?:unreserved|\bur\b)\b|\bgeneral\b(?!\s+(?:intelligence|awareness|studies|science|english|ability|knowledge|\d))', full_text, re.I):
            cat_found = 'General' if is_upsc else 'UR'

    if cat_found:
        fields['category'] = cat_found

    # Common Candidate Metadata: Name & Exam Year
    name_m = re.search(r'\bname\s*[:\-]?\s*([a-zA-Z\s]{3,35})(?=\s+(?:father|mother|gender|dob|cat|community|roll))', full_text, re.I)
    if name_m:
        fields['candidateName'] = re.sub(r'\s+', ' ', name_m.group(1)).strip()

    yr_m = re.search(r'\b(202[0-9])\b', full_text)
    if yr_m:
        fields['examYear'] = int(yr_m.group(1))

    # 3. Status declaration
    if re.search(r'\b(?:not\s*qualified|not\s*shortlisted|not\s*recommended|rejected|disqualified)\b', full_text, re.I):
        fields['declared'] = 'NOT_QUALIFIED'
    elif re.search(r'\b(?:recommended\s*for\s*appointment|qualified(?:\s+for\s+(?:cs\(main\)|tier[- ]?(?:2|ii)|mains?))?|shortlisted|eligible|provisionally\s+selected)\b', full_text, re.I):
        fields['declared'] = 'QUALIFIED'

    # =========================================================================
    # BRANCH A: UPSC CIVIL SERVICES EXAMINATION SCORECARD
    # =========================================================================
    if is_upsc:
        fields['examType'] = 'UPSC_CSE'
        notes.append("Evaluated according to UPSC Civil Services Examination evaluation scheme.")

        # Prelims GS Paper-I (Screening Merit out of 200)
        gs1_m = re.search(r'(?:paper[- ]?i\b|general\s+studies[- ]?(?:i|1)\b|gs[- ]?i\b|gs\s*1\b)[^0-9\n]{0,35}\b(\d{1,3}(?:\.\d{1,5})?)\b', full_text, re.I)
        if gs1_m:
            v = float(gs1_m.group(1))
            if 20.0 <= v <= 200.0:
                fields['upscPrelimsGs1Marks'] = round(v, 2)
                fields['marks'] = round(v, 2)
                fields['marksLabel'] = 'Prelims GS Paper-I Marks'

        # Prelims CSAT Paper-II (Qualifying 33% = 66.66 Marks out of 200)
        csat_m = re.search(r'(?:paper[- ]?ii\b|csat\b|general\s+studies[- ]?(?:ii|2)\b|gs[- ]?ii\b)[^0-9\n]{0,35}\b(\d{1,3}(?:\.\d{1,5})?)\b', full_text, re.I)
        if csat_m:
            v = float(csat_m.group(1))
            if 0.0 <= v <= 200.0:
                fields['upscPrelimsCsatMarks'] = round(v, 2)

        # Mains Written Total (7 Papers out of 1750)
        written_m = re.search(r'(?:written\s*total|written\s*marks|cs\s*\(main\)\s*marks?|mains?\s*written|total\s*written)[^0-9\n]{0,35}\b(\d{3,4}(?:\.\d{1,2})?)\b', full_text, re.I)
        if written_m:
            v = float(written_m.group(1))
            if 300.0 <= v <= 1750.0:
                fields['upscMainsWrittenMarks'] = round(v, 2)

        # Personality Test / Interview (out of 275)
        pt_m = re.search(r'(?:personality\s*test|interview|pt\s*marks?)[^0-9\n]{0,35}\b(\d{2,3}(?:\.\d{1,2})?)\b', full_text, re.I)
        if pt_m:
            v = float(pt_m.group(1))
            if 50.0 <= v <= 275.0:
                fields['upscInterviewMarks'] = round(v, 2)

        # Final Grand Total (Written + Interview out of 2025)
        final_m = re.search(r'(?:final\s*total|grand\s*total|total\s*marks)[^0-9\n]{0,35}\b(\d{3,4}(?:\.\d{1,2})?)\b', full_text, re.I)
        if final_m:
            v = float(final_m.group(1))
            if 400.0 <= v <= 2025.0:
                fields['upscFinalTotalMarks'] = round(v, 2)

        # Service Allocated (IAS, IPS, IFS, IRS, etc.)
        service_m = re.search(r'\b(ias|ips|ifs|irs(?:\s*\(?[a-z]+\)?)?|iaas|idas|ipos)\b', full_text, re.I)
        if service_m:
            fields['allocatedPost'] = service_m.group(1).upper()
            fields['allocatedService'] = service_m.group(1).upper()
        else:
            fields['allocatedPost'] = 'NOT_RECOMMENDED' if fields.get('declared') == 'NOT_QUALIFIED' else 'AWAITING_ALLOCATION'

        confidence = 'HIGH' if 'upscPrelimsGs1Marks' in fields or 'upscMainsWrittenMarks' in fields else 'LOW'
        return fields, confidence, notes

    # =========================================================================
    # BRANCH B: IBPS PO / BANKING EXAM SCORECARD
    # =========================================================================
    if is_ibps:
        fields['examType'] = 'IBPS_PO'
        notes.append("Evaluated according to IBPS CRP PO/MT examination scheme.")

        pre_m = re.search(r'(?:preliminary|prelims?|cbt[- ]?1)(?:\s+[a-z]+){0,3}\s*(?:marks?|score?)[^0-9\n]{0,35}\b(\d{1,3}(?:\.\d{1,2})?)\b', full_text, re.I)
        if pre_m:
            v = float(pre_m.group(1))
            if 10.0 <= v <= 100.0:
                fields['ibpsPrelimsMarks'] = round(v, 2)
                fields['marks'] = round(v, 2)
                fields['marksLabel'] = 'IBPS Prelims Marks'

        main_m = re.search(r'(?:mains?|main)(?:\s+[a-z]+){0,3}\s*(?:marks?|score?)[^0-9\n]{0,35}\b(\d{1,3}(?:\.\d{1,2})?)\b', full_text, re.I)
        if main_m:
            v = float(main_m.group(1))
            if 20.0 <= v <= 225.0:
                fields['ibpsMainsMarks'] = round(v, 2)

        int_m = re.search(r'(?:interview)(?:\s+[a-z]+){0,3}\s*(?:marks?|score?)[^0-9\n]{0,35}\b(\d{1,3}(?:\.\d{1,2})?)\b', full_text, re.I)
        if int_m:
            v = float(int_m.group(1))
            if 10.0 <= v <= 100.0:
                fields['ibpsInterviewMarks'] = round(v, 2)

        conf = 'HIGH' if 'ibpsPrelimsMarks' in fields else 'LOW'
        return fields, conf, notes

    # =========================================================================
    # BRANCH C: SSC CGL & STATE SELECTION COMMISSIONS (MULTI-TIER)
    # =========================================================================
    fields['examType'] = 'SSC_CGL'
    # Clean examination section before score analysis
    # Discard Skill Test / DEST / Typing Test / Computer Knowledge Module
    cbt_text = re.split(r'\b(?:performance\s+in\s+skill\s+test|skill\s*test|dest\b|typing\s*test|computer\s*knowledge\s*module)\b', full_text, flags=re.I)[0]
    
    # Discard Allocation Details / Post Preference block (e.g. A01, B23, C34, D59...)
    alloc_m = re.search(r'\b(?:allocation\s*details|post\s*preference)\b.*?(?=(?:score|tier|paper|computer\s*based|\Z))', cbt_text, re.I)
    if alloc_m:
        cbt_text = cbt_text[:alloc_m.start()] + ' ' + cbt_text[alloc_m.end():]

    def extract_scores(s):
        res = []
        for n in re.findall(r'\b(\d{1,3}(?:\.\d{1,5})?)\b', s):
            try:
                v = float(n)
                if 20.0 <= v <= 700.0 and v not in ignored_numbers:
                    res.append((v, n))
            except Exception:
                pass
        return res

    # 5. Extract CBT Exam Scores
    # Priority A: Check for Tier-I CBT score (e.g. 'Score in Computer Based Examination (Tier-I/ Paper-I) Paper 1 113.11524' or 'Tier-1 Normalised Marks: 113.12')
    tier1_m = re.search(r'(?:computer\s*based\s*examination|cbe)\s*\([^\)]*tier[- ]?[1iI][^\)]*\)(?:[^0-9]|paper\s*\d)*\b(\d{2,3}(?:\.\d{1,5})?)\b', cbt_text, re.I)
    if not tier1_m:
        tier1_m = re.search(r'tier[- ]?(?:1|i)\s*(?:[a-z]+\s*)*(?:marks?|score?)\s*[:\-]?[^0-9]{0,30}\b(\d{1,3}(?:\.\d{1,5})?)\b', cbt_text, re.I)
    if tier1_m:
        v = float(tier1_m.group(1))
        if 20.0 <= v <= 700.0 and v not in ignored_numbers:
            fields['tier1Marks'] = round(v, 2)
            fields['marks'] = round(v, 2)
            fields['marksLabel'] = 'Tier-1 CBT Marks'
            fields['marksRaw'] = tier1_m.group(1)

    # Priority B: Line-by-line Table Header Matching (Handles column tables)
    if 'marks' not in fields:
        for idx, line in enumerate(lines):
            l_lower = line.lower()
            if 'normali' in l_lower:
                scs = extract_scores(line)
                if scs:
                    v, r = scs[-1]
                    fields['marks'] = round(v, 2)
                    fields['marksLabel'] = 'Normalized Marks'
                    fields['marksRaw'] = r
                    break
                elif idx + 1 < len(lines):
                    next_scs = extract_scores(lines[idx + 1])
                    if next_scs:
                        v, r = next_scs[-1]
                        fields['marks'] = round(v, 2)
                        fields['marksLabel'] = 'Normalized Marks'
                        fields['marksRaw'] = r
                        break

    # Priority C: Standard explicit Normalized Marks regex
    if 'marks' not in fields:
        norm_m = re.search(r'(?:final\s+)?normali[sz]ed\s*(?:cbe\s*)?(?:marks?|score?)\s*[:\-]?[^0-9]{0,60}\b(\d{1,3}(?:\.\d{1,5})?)\b', cbt_text, re.I)
        if norm_m:
            v = float(norm_m.group(1))
            if 20.0 <= v <= 700.0 and v not in ignored_numbers:
                fields['marks'] = round(v, 2)
                fields['marksLabel'] = 'Normalized Marks'
                fields['marksRaw'] = norm_m.group(1)

    # Priority D: Explicit Raw / Total Marks
    if 'marks' not in fields:
        raw_m = re.search(r'(?:raw|total|aggregate)\s*(?:marks?|score?)\s*(?:obtained|secured)?\s*[:\-]?[^0-9]{0,60}\b(\d{1,3}(?:\.\d{1,5})?)\b', cbt_text, re.I)
        if raw_m:
            v = float(raw_m.group(1))
            if 20.0 <= v <= 700.0 and v not in ignored_numbers:
                fields['marks'] = round(v, 2)
                fields['marksLabel'] = 'Raw / Total Marks'
                fields['marksRaw'] = raw_m.group(1)

    # Priority E: Direct Tier-2 CBT score regex
    tier2_m = re.search(r'tier[- ]?(?:2|ii)\s*(?:[a-z0-9\-\(\)\/]+\s*)*(?:marks?|score?)\s*[:\-]?[^0-9]{0,30}\b(\d{1,3}(?:\.\d{1,5})?)\b', cbt_text, re.I)
    if tier2_m:
        fields['tier2Marks'] = round(float(tier2_m.group(1)), 2)

    # 6. Candidate scores from CBT section
    scores = extract_scores(cbt_text)
    
    # Tier-2 Normalized Section Totals if present
    if 'tier2Marks' not in fields:
        t2_norms = [float(x) for x in re.findall(r'\b(\d{2,3}\.\d{3,5})\b', cbt_text[tier1_m.end():] if tier1_m else cbt_text)]
        if len(t2_norms) >= 2:
            tier2_total = round(sum(t2_norms[:2]), 2)
            fields['tier2Marks'] = tier2_total

    plausible = []
    if 'tier1Marks' in fields:
        plausible.append(fields['tier1Marks'])
    if 'tier2Marks' in fields:
        plausible.append(fields['tier2Marks'])
    for v, s in scores:
        if v not in [100.0, 200.0, 300.0, 50.0]:
            plausible.append(round(v, 2))
    
    plausible = sorted(list(dict.fromkeys(plausible)), reverse=True)
    if plausible:
        fields['marksCandidates'] = plausible[:8]

    if 'marks' not in fields and plausible:
        fields['marks'] = plausible[0]
        fields['marksLabel'] = 'Candidate Mark'

    alloc_m = re.search(r'allocated\s*post\s*[:\-]?\s*([a-zA-Z0-9]+)', full_text, re.I)
    if alloc_m and alloc_m.group(1).upper() not in ['ALLOCATED', 'CATEGORY', 'NONE', 'NIL', 'NA', 'POST']:
        fields['allocatedPost'] = alloc_m.group(1).upper()
    else:
        fields['allocatedPost'] = 'NOT_ALLOCATED'

    # 8. Skill Test & Computer Knowledge Module Extraction (DEST, CKT)
    ckt_m = re.search(r'(?:computer\s*knowledge\s*(?:module)?|ckt)[^0-9\n]{0,35}\b(\d{1,2}(?:\.\d{1,5})?)\b', full_text, re.I)
    if ckt_m:
        v = float(ckt_m.group(1))
        if 0.0 <= v <= 60.0:
            fields['computerKnowledgeMarks'] = round(v, 2)

    dest_m = re.search(r'(?:dest|mistakes\s*(?:in\s*dest)?|typing\s*mistakes?|error\s*(?:in\s*dest)?)[^0-9\n]{0,35}\b(\d{1,2}(?:\.\d{1,5})?)\b', full_text, re.I)
    if dest_m:
        v = float(dest_m.group(1))
        if 0.0 <= v <= 50.0:
            fields['destMistakesPercent'] = round(v, 2)

    if 'computerKnowledgeMarks' not in fields or 'destMistakesPercent' not in fields:
        skill_start = re.search(r'(?:perform[a-z]*\s*in\s*skill\s*test|skill\s*test|dest\b|typing\s*test|computer\s*knowledge)', full_text, re.I)
        if skill_start:
            skill_text = full_text[skill_start.start():]
            nums = re.findall(r'\b(\d{1,3}(?:\.\d{1,5})?)\b', skill_text)
            if 'destMistakesPercent' not in fields:
                dest_val = next((float(x) for x in nums if '.' in x and len(x.split('.')[-1]) <= 2 and float(x) <= 50.0), None)
                if dest_val is not None:
                    fields['destMistakesPercent'] = round(dest_val, 2)
            if 'computerKnowledgeMarks' not in fields:
                ckt_norm = next((float(x) for x in nums if '.' in x and len(x.split('.')[-1]) > 2 and float(x) <= 60.0), None)
                ckt_raw = next((float(x) for x in nums if '.' not in x and 0.0 <= float(x) <= 60.0), None)
                if ckt_norm is not None:
                    fields['computerKnowledgeMarks'] = round(ckt_norm, 2)
                elif ckt_raw is not None:
                    fields['computerKnowledgeMarks'] = round(ckt_raw, 2)

    confidence = 'HIGH' if 'marks' in fields and 'category' in fields else ('MEDIUM' if 'marks' in fields else 'LOW')
    return fields, confidence, notes


@app.route('/api/results/parse', methods=['POST'])
def parse_result_document():
    """Read an uploaded scorecard. Parsed in memory, never stored, always sent back to confirm."""
    # Anonymous and CPU-heavy (the pre-flight runs in this process): a client may send a few a minute.
    limited = _link_rate_limited('scorecard')
    if limited:
        return limited
    data = request.get_json(silent=True) or {}
    content = data.get('contentBase64') or ''
    filename = (data.get('filename') or 'upload').lower()
    exam_id = (data.get('examId') or '').lower()
    try:
        raw = base64.b64decode(content, validate=False)
    except Exception:
        return jsonify({"ok": False, "reason": "UNREADABLE", "message": "That file could not be decoded."}), 400
    if not raw:
        return jsonify({"ok": False, "reason": "EMPTY", "message": "The file was empty."}), 400
    if len(raw) > MAX_UPLOAD_BYTES:
        return jsonify({"ok": False, "reason": "TOO_LARGE", "message": "Scorecards are small files; this one is over 8 MB."}), 400

    def refused(answer):
        return jsonify({"ok": False, "reason": answer.get('reason') or 'UNREADABLE',
                        "message": answer.get('message') or 'That file could not be read.'}), int(answer.get('status') or 422)

    try:
        if raw[:4] != b'%PDF':
            is_image = raw[:3] == b'\xff\xd8\xff' or raw[:8] == b'\x89PNG\r\n\x1a\n' or raw[:4] == b'RIFF' or filename.endswith(('.png', '.jpg', '.jpeg', '.webp'))
            if not is_image:
                return jsonify({"ok": False, "reason": "NOT_A_PDF",
                                "message": "That is not a PDF or an image. Upload the scorecard PDF from the SSC portal, a photo of it, or type your marks in."}), 200
            if not _ocr_available():
                return jsonify({"ok": False, "reason": "OCR_NOT_INSTALLED",
                                "message": f"This is a photo or screenshot, and the OCR engine is not installed on this GovOS server, so it cannot be read yet. To enable it: {OCR_INSTALL_HINT}. Until then, type your marks in."}), 200
            # Dimensions from the header, before a pixel is decoded: refuse what OCR would have to
            # allocate an unreasonable image for (the 10 x 20000 strip, upscaled 160x).
            width, height, _ = image_header_size(raw)
            check_image_size(width, height)
            answer = decode_isolated('image', raw, ocr=True)
        else:
            # Every compressed stream measured, with a capped streaming inflater, before any reader decodes it.
            preflight_pdf(raw)
            ocr = _ocr_available()
            answer = decode_isolated('pdf', raw, ocr=ocr)
            if answer.get('ok') and answer.get('method') == 'TEXT_LAYER' and len((answer.get('text') or '').strip()) < 30 and not ocr:
                return jsonify({"ok": False, "reason": "OCR_NOT_INSTALLED",
                                "message": f"This PDF holds no text — it is a scan or an image inside a PDF wrapper — and the OCR engine is not installed on this GovOS server. To enable it: {OCR_INSTALL_HINT}. Until then, type your marks in."}), 200
    except UploadRejected as rej:
        return jsonify({"ok": False, "reason": rej.reason, "message": rej.message}), rej.status
    if not answer.get('ok'):
        return refused(answer)
    text = answer.get('text') or ''
    method = answer.get('method') or 'TEXT_LAYER'

    if len(text.strip()) < 8:
        return jsonify({"ok": False, "reason": "NO_TEXT_FOUND",
                        "message": "Nothing readable was found in that file — the scan may be too blurry or too dark. Try a clearer copy, or type your marks in."}), 200

    fields, confidence, notes = _parse_scorecard(text, exam_id=exam_id)
    if method == "OCR":
        notes.append("Read by OCR from the image, so a digit can be misread — check the marks against your scorecard before using them.")
    excerpt = ' '.join(text.split())[:600]
    return jsonify({
        "ok": True,
        "method": method,
        "fields": fields,
        "confidence": confidence,
        "notes": notes,
        "excerpt": excerpt,
        "storedOnServer": False
    })

def _serve_frontend(path):
    """The built frontend, and nothing else.

    A file is served only from inside dist/ (`send_from_directory` refuses traversal). A path with no
    file extension is a page of the app and gets index.html. Anything else -- /app.py, /govos.db, /.env,
    a dotted segment, a file dist/ does not hold -- is a 404, never a file from the repository. With no
    build, every page is a 503 saying so: it used to fall back to the repository root.
    """
    if not os.path.isfile(os.path.join(DIST_DIR, 'index.html')):
        return jsonify({"error": "FRONTEND_NOT_BUILT",
                        "message": "The GovOS frontend has not been built on this server. Run `npm run build`, "
                                   "or use `npm run dev` for development; the API under /api/ is unaffected."}), 503
    parts = [p for p in path.replace('\\', '/').split('/') if p]
    if any(p.startswith('.') or ':' in p for p in parts):
        return jsonify({"error": "NOT_FOUND"}), 404
    if parts and os.path.isfile(os.path.join(DIST_DIR, *parts)):
        return send_from_directory(DIST_DIR, '/'.join(parts))
    if parts and '.' in parts[-1]:
        return jsonify({"error": "NOT_FOUND"}), 404
    return send_from_directory(DIST_DIR, 'index.html')


@app.route('/<path:path>')
def serve_static_or_fallback(path):
    return _serve_frontend(path)


_LOOPBACK_HOSTS = ('127.0.0.1', 'localhost', '::1')


def _bind_host(env=None):
    """The address `python app.py` listens on: this machine only (127.0.0.1) unless GOVOS_HOST says
    otherwise. It used to be 0.0.0.0, which put every unauthenticated route -- candidate data, the link
    checker, Claude ask -- on the LAN. A deployment that must listen publicly sets GOVOS_HOST=0.0.0.0 (in
    .env or the environment) and should also set GOVOS_CLAUDE_ADMIN_TOKEN."""
    env = os.environ if env is None else env
    return (env.get('GOVOS_HOST') or '').strip() or '127.0.0.1'


if __name__ == '__main__':
    # 5000 matches the /api proxy target in vite.config.ts (127.0.0.1:5000) and avoids colliding
    # with the Vite dev server, which also listens on 3000.
    port = int(os.environ.get('PORT', 5000))
    host = _bind_host()
    print(f"GovOS Unified Server + SQLite starting at http://{'localhost' if host in _LOOPBACK_HOSTS else host}:{port}")
    if host not in _LOOPBACK_HOSTS:
        print(f"[security] Listening on {host}: reachable from other machines. The candidate API has no "
              "authentication; set GOVOS_CLAUDE_ADMIN_TOKEN and put it behind a proxy you control.")
    _start_background_refresh()
    _claude_queue().ensure_started()      # recovers jobs a previous process left RUNNING
    app.run(host=host, port=port, debug=False)
