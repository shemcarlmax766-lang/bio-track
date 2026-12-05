"""BioTrack database layer: schema, connection handling, and demo seeding.

Storage is a single SQLite file (WAL mode) at ``data/biotrack.sqlite3`` by
default. Every operational table carries a ``hospital_id`` so that tenants are
isolated from one another at the query layer.
"""

import datetime as dt
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager

from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("BIOTRACK_DATA_DIR", os.path.join(BASE_DIR, "data"))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.environ.get("BIOTRACK_DB", os.path.join(DATA_DIR, "biotrack.sqlite3"))

DEMO_PASSWORD = "BioTrack2026!"

# Departments commonly found in Ugandan health facilities, used when a hospital
# is first provisioned. Administrators may add or rename departments afterwards.
DEFAULT_DEPARTMENTS = [
    "Accident & Emergency",
    "Outpatient Department (OPD)",
    "Intensive Care Unit (ICU)",
    "Neonatal Intensive Care Unit (NICU)",
    "Theatre / Surgery",
    "Maternity",
    "Paediatrics",
    "Radiology",
    "Laboratory",
    "Pharmacy",
    "Renal / Dialysis",
    "Dental",
    "Physiotherapy",
    "Central Sterile Services (CSSD)",
    "Biomedical Engineering Workshop",
]

DEFAULT_CATEGORIES = [
    "Patient monitors",
    "Infusion pumps",
    "Defibrillators",
    "ECG machines",
    "Ultrasound machines",
    "MRI scanners",
    "CT scanners",
    "X-ray machines",
    "Laboratory equipment",
    "Anaesthesia machines",
    "Ventilators",
    "Sterilisation equipment",
]

ROLES = [
    ("administrator", "Hospital Administrator"),
    ("engineer", "Biomedical Engineer"),
    ("staff", "Hospital Staff"),
]

EQUIPMENT_STATUSES = [
    "operational",
    "faulty",
    "under_repair",
    "awaiting_parts",
    "out_of_service",
    "retired",
]

FAULT_STATUSES = [
    "reported",
    "under_review",
    "assigned",
    "under_repair",
    "awaiting_spare_parts",
    "resolved",
    "closed",
]

SEVERITIES = ["low", "medium", "high", "critical"]

OBSTRUCTIVE_FAULT_STATUSES = ("reported", "under_review", "assigned", "under_repair", "awaiting_spare_parts")


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS hospitals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    district TEXT,
    timezone TEXT NOT NULL DEFAULT 'Africa/Kampala',
    currency TEXT NOT NULL DEFAULT 'UGX',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (hospital_id, name)
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    phone TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    session_epoch INTEGER NOT NULL DEFAULT 1,
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    last_login_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS equipment_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (hospital_id, name)
);

CREATE TABLE IF NOT EXISTS equipment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    category_id INTEGER REFERENCES equipment_categories(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    manufacturer TEXT,
    model_number TEXT,
    serial_number TEXT,
    asset_number TEXT,
    location TEXT,
    installation_date TEXT,
    purchase_date TEXT,
    warranty_expiry TEXT,
    purchase_cost_ugx REAL,
    status TEXT NOT NULL DEFAULT 'operational',
    assigned_engineer_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    last_maintenance_date TEXT,
    next_maintenance_date TEXT,
    image_path TEXT,
    notes TEXT,
    qr_token TEXT NOT NULL UNIQUE,
    clinical_use_blocked INTEGER NOT NULL DEFAULT 0,
    blocked_reason TEXT,
    blocked_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    blocked_at TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fault_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    equipment_id INTEGER NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    reported_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    reporter_name TEXT,
    description TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'medium',
    photo_path TEXT,
    reported_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'reported',
    assigned_engineer_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    preliminary_findings TEXT,
    diagnosis TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    equipment_id INTEGER NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    fault_id INTEGER REFERENCES fault_reports(id) ON DELETE SET NULL,
    assigned_to INTEGER REFERENCES users(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'open',
    priority TEXT NOT NULL DEFAULT 'medium',
    summary TEXT,
    opened_at TEXT NOT NULL,
    started_at TEXT,
    closed_at TEXT,
    closed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    downtime_minutes INTEGER,
    safety_flag TEXT
);

CREATE TABLE IF NOT EXISTS repair_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    work_order_id INTEGER REFERENCES work_orders(id) ON DELETE SET NULL,
    equipment_id INTEGER NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    engineer_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    diagnosis TEXT,
    repair_performed TEXT,
    components_replaced TEXT,
    spare_parts_used TEXT,
    repair_date TEXT NOT NULL,
    duration_minutes INTEGER,
    downtime_minutes INTEGER,
    verification_notes TEXT,
    verified_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    verified_at TEXT,
    returned_to_service_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS maintenance_schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    equipment_id INTEGER NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    frequency_days INTEGER NOT NULL,
    reference_type TEXT NOT NULL,
    reference TEXT NOT NULL,
    checklist TEXT,
    last_completed_date TEXT,
    next_due_date TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS maintenance_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    equipment_id INTEGER NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    schedule_id INTEGER REFERENCES maintenance_schedules(id) ON DELETE SET NULL,
    performed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    performed_at TEXT NOT NULL,
    checklist_results TEXT,
    notes TEXT,
    verified_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    verified_at TEXT,
    returned_to_service INTEGER NOT NULL DEFAULT 0,
    return_to_service_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS spare_parts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    part_number TEXT NOT NULL,
    manufacturer TEXT,
    compatible_equipment TEXT,
    quantity INTEGER NOT NULL DEFAULT 0,
    min_stock INTEGER NOT NULL DEFAULT 0,
    supplier TEXT,
    purchase_date TEXT,
    storage_location TEXT,
    unit_cost_ugx REAL,
    created_at TEXT NOT NULL,
    UNIQUE (hospital_id, part_number)
);

CREATE TABLE IF NOT EXISTS spare_part_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    part_id INTEGER NOT NULL REFERENCES spare_parts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    quantity_delta INTEGER NOT NULL,
    balance_after INTEGER NOT NULL,
    reason TEXT,
    work_order_id INTEGER REFERENCES work_orders(id) ON DELETE SET NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS service_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    equipment_id INTEGER REFERENCES equipment(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    filename TEXT NOT NULL,
    stored_name TEXT NOT NULL,
    mime TEXT,
    page_count INTEGER NOT NULL DEFAULT 0,
    uploaded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    uploaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES service_documents(id) ON DELETE CASCADE,
    page_no INTEGER NOT NULL,
    text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    link TEXT,
    dedupe_key TEXT,
    read_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER REFERENCES hospitals(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_email TEXT,
    action TEXT NOT NULL,
    entity TEXT,
    entity_id INTEGER,
    detail TEXT,
    ip TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_equipment_hospital ON equipment(hospital_id);
CREATE INDEX IF NOT EXISTS idx_faults_hospital ON fault_reports(hospital_id, status);
CREATE INDEX IF NOT EXISTS idx_wo_hospital ON work_orders(hospital_id, status);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(hospital_id, user_id, read_at);
CREATE INDEX IF NOT EXISTS idx_audit_hospital ON audit_logs(hospital_id, created_at);
CREATE INDEX IF NOT EXISTS idx_pages_doc ON document_pages(document_id);
"""


def now_iso():
    """Current UTC timestamp (naive ISO, seconds precision)."""
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None).isoformat()


def today_iso():
    return dt.date.today().isoformat()


def new_token():
    return secrets.token_urlsafe(24)


def get_connection():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


@contextmanager
def transaction():
    """Serialised write transaction. Use for multi-statement invariants."""
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def init_db(seed=True):
    conn = get_connection()
    try:
        conn.executescript(SCHEMA)
        for code, name in ROLES:
            conn.execute(
                "INSERT OR IGNORE INTO roles (code, name) VALUES (?, ?)", (code, name)
            )
        existing = conn.execute("SELECT COUNT(*) AS n FROM hospitals").fetchone()["n"]
    finally:
        conn.close()
    if seed and existing == 0:
        seed_demo()


def _hospital(conn, name, code, district):
    cur = conn.execute(
        "INSERT INTO hospitals (name, code, district, created_at) VALUES (?, ?, ?, ?)",
        (name, code, district, now_iso()),
    )
    return cur.lastrowid


def provision_hospital(conn, name, code, district=None):
    """Create a hospital with default departments and categories."""
    hid = _hospital(conn, name, code, district)
    for dept in DEFAULT_DEPARTMENTS:
        conn.execute(
            "INSERT INTO departments (hospital_id, name, created_at) VALUES (?, ?, ?)",
            (hid, dept, now_iso()),
        )
    for cat in DEFAULT_CATEGORIES:
        conn.execute(
            "INSERT INTO equipment_categories (hospital_id, name, created_at) VALUES (?, ?, ?)",
            (hid, cat, now_iso()),
        )
    return hid


def _user(conn, hospital_id, role, name, email, department=None, password=DEMO_PASSWORD):
    role_id = conn.execute("SELECT id FROM roles WHERE code = ?", (role,)).fetchone()["id"]
    dept_id = None
    if department:
        row = conn.execute(
            "SELECT id FROM departments WHERE hospital_id = ? AND name = ?",
            (hospital_id, department),
        ).fetchone()
        dept_id = row["id"] if row else None
    cur = conn.execute(
        """INSERT INTO users (hospital_id, department_id, role_id, full_name, email,
                              password_hash, is_active, created_at)
           VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
        (hospital_id, dept_id, role_id, name, email,
         generate_password_hash(password, method="pbkdf2:sha256"), now_iso()),
    )
    return cur.lastrowid


def seed_demo():
    """Create a demonstration tenant with sample equipment, faults and parts."""
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        hid = provision_hospital(
            conn, "Demo National Referral Hospital", "DEMO-NRH", "Kampala"
        )

        dept = {
            r["name"]: r["id"]
            for r in conn.execute(
                "SELECT id, name FROM departments WHERE hospital_id = ?", (hid,)
            )
        }
        cat = {
            r["name"]: r["id"]
            for r in conn.execute(
                "SELECT id, name FROM equipment_categories WHERE hospital_id = ?", (hid,)
            )
        }
        admin = _user(conn, hid, "administrator", "Sarah Nabukeera", "admin@biotrack.ug")
        eng = _user(conn, hid, "engineer", "Daniel Okello", "engineer@biotrack.ug",
                    "Biomedical Engineering Workshop")
        eng2 = _user(conn, hid, "engineer", "Grace Atim", "engineer2@biotrack.ug",
                     "Biomedical Engineering Workshop")
        staff = _user(conn, hid, "staff", "Peter Mugisha", "staff@biotrack.ug",
                      "Intensive Care Unit (ICU)")

        today = dt.date.today()
        equip_rows = [
            ("Infusion Pump", "Infusion pumps", "B. Braun", "Perfusor Space", "BB-IP-1042",
             "ICU-IP-014", "Intensive Care Unit (ICU)", "ICU Bay 3", "operational",
             -30, 180),
            ("Patient Monitor", "Patient monitors", "Mindray", "uMEC12", "MR-PM-7781",
             "ICU-PM-007", "Intensive Care Unit (ICU)", "ICU Bed 2", "faulty",
             -20, 12),
            ("Defibrillator", "Defibrillators", "Zoll", "R Series", "ZL-DF-3320",
             "A&E-DF-002", "Accident & Emergency", "Resus Room", "operational",
             -45, 240),
            ("Ventilator", "Ventilators", "Dräger", "Savina 300", "DR-VN-9011",
             "ICU-VN-001", "Intensive Care Unit (ICU)", "ICU Bed 1", "under_repair",
             -10, 5),
            ("Ultrasound Machine", "Ultrasound machines", "GE", "Voluson P8", "GE-US-5521",
             "RAD-US-003", "Radiology", "Ultrasound Room 1", "operational", -60, 90),
            ("X-ray Machine", "X-ray machines", "Siemens", "Multix Impact", "SM-XR-2201",
             "RAD-XR-001", "Radiology", "X-ray Room", "operational", -90, 30),
            ("Haematology Analyser", "Laboratory equipment", "Sysmex", "XN-550", "SY-LB-4410",
             "LAB-LB-004", "Laboratory", "Main Lab Bench 2", "awaiting_parts", -15, 7),
            ("Anaesthesia Machine", "Anaesthesia machines", "Dräger", "Fabius Plus", "DR-AN-1180",
             "THE-AN-001", "Theatre / Surgery", "Theatre 2", "operational", -40, 120),
            ("Autoclave", "Sterilisation equipment", "Tuttnauer", "3870EA", "TT-ST-6650",
             "CSSD-ST-003", "Central Sterile Services (CSSD)", "CSSD Bay 1", "operational",
             -25, 60),
            ("ECG Machine", "ECG machines", "Schiller", "Cardiovit AT-1", "SC-EC-7788",
             "OPD-EC-005", "Outpatient Department (OPD)", "OPD Room 4", "operational",
             -35, 200),
        ]
        equip_ids = {}
        for (name, category, mfr, model, serial, asset, dept_name, location,
             status, installed_days_ago, next_maint_days) in equip_rows:
            installed = (today + dt.timedelta(days=installed_days_ago)).isoformat()
            cur = conn.execute(
                """INSERT INTO equipment (hospital_id, department_id, category_id, name,
                        manufacturer, model_number, serial_number, asset_number, location,
                        installation_date, purchase_date, warranty_expiry, status,
                        assigned_engineer_id, last_maintenance_date, next_maintenance_date,
                        qr_token, notes, created_by, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                           ?, ?, ?, ?)""",
                (hid, dept.get(dept_name), cat.get(category), name, mfr, model, serial,
                 asset, location, installed, installed,
                 (today + dt.timedelta(days=365)).isoformat(), status,
                 eng if status != "operational" else eng,
                 (today - dt.timedelta(days=30)).isoformat(),
                 (today + dt.timedelta(days=next_maint_days)).isoformat(),
                 new_token(),
                 "Demonstration record. Not for clinical use.",
                 admin, now_iso(), now_iso()),
            )
            equip_ids[name] = cur.lastrowid

        # Fault history for the demo tenant.
        faults = [
            ("Patient Monitor", staff, "Screen flickers and SpO2 readings drop out "
             "intermittently during monitoring.", "high", "under_repair", eng),
            ("Ventilator", staff, "Ventilator alarms 'O2 supply failure' after 10 minutes "
             "of use. Removed from clinical use.", "critical", "assigned", eng),
            ("Haematology Analyser", staff, "Reagent aspiration error on startup; "
             "sampling probe suspected.", "medium", "awaiting_spare_parts", eng2),
        ]
        for name, reporter, desc, severity, status, engineer in faults:
            eid = equip_ids[name]
            row = conn.execute(
                "SELECT department_id FROM equipment WHERE id = ?", (eid,)
            ).fetchone()
            cur = conn.execute(
                """INSERT INTO fault_reports (hospital_id, equipment_id, department_id,
                        reported_by, reporter_name, description, severity, reported_at,
                        status, assigned_engineer_id, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (hid, eid, row["department_id"], reporter,
                 "Peter Mugisha" if reporter == staff else "Staff",
                 desc, severity,
                 (today - dt.timedelta(days=3)).isoformat() + "T09:15:00",
                 status, engineer, now_iso()),
            )
            fid = cur.lastrowid
            wo_status = "in_progress" if status == "under_repair" else "open"
            conn.execute(
                """INSERT INTO work_orders (hospital_id, equipment_id, fault_id,
                        assigned_to, status, priority, summary, opened_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (hid, eid, fid, engineer, wo_status, severity,
                 f"Repair work order for {name}",
                 (today - dt.timedelta(days=3)).isoformat() + "T10:00:00"),
            )

        # Preventive maintenance schedule with an explicit reference.
        conn.execute(
            """INSERT INTO maintenance_schedules (hospital_id, equipment_id, name,
                    frequency_days, reference_type, reference, checklist, next_due_date,
                    created_by, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (hid, equip_ids["Ventilator"], "Quarterly performance verification", 90,
             "manufacturer_manual",
             "Dräger Savina 300 Service Manual, section 7.2 (demo reference)",
             json.dumps(["Check O2 sensor calibration",
                         "Verify alarm limits",
                         "Inspect breathing circuit",
                         "Run leak test"]),
             (today + dt.timedelta(days=5)).isoformat(), eng, now_iso()),
        )

        parts = [
            ("SpO2 Sensor (adult)", "SPO2-ADT-01", "Mindray", "Patient monitors",
             4, 2, "Mediquip Uganda", "Shelf A2", 850000),
            ("Reagent Probe Assembly", "RGT-PRB-77", "Sysmex",
             "Haematology analysers", 0, 1, "Lab Supply EA", "Shelf C1", 2400000),
            ("O2 Sensor Cell", "O2-CELL-300", "Dräger", "Ventilators / Anaesthesia",
             1, 2, "Mediquip Uganda", "Shelf B3", 1200000),
            ("Infusion Pump Battery Pack", "BAT-IP-02", "B. Braun", "Infusion pumps",
             6, 3, "Biomedical Workshop", "Shelf D4", 320000),
        ]
        for (name, pn, mfr, compatible, qty, min_stock, supplier, loc, cost) in parts:
            cur = conn.execute(
                """INSERT INTO spare_parts (hospital_id, name, part_number, manufacturer,
                        compatible_equipment, quantity, min_stock, supplier, purchase_date,
                        storage_location, unit_cost_ugx, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (hid, name, pn, mfr, compatible, qty, min_stock, supplier,
                 (today - dt.timedelta(days=60)).isoformat(), loc, cost, now_iso()),
            )
            conn.execute(
                """INSERT INTO spare_part_transactions (hospital_id, part_id, kind,
                        quantity_delta, balance_after, reason, created_at)
                   VALUES (?, ?, 'opening', ?, ?, 'Opening balance (demo)', ?)""",
                (hid, cur.lastrowid, qty, qty, now_iso()),
            )

        _seed_history(conn, hid, admin, eng, eng2, staff, equip_ids, dept, cat, today)

        conn.execute(
            """INSERT INTO audit_logs (hospital_id, user_id, actor_email, action, entity,
                    detail, created_at)
               VALUES (?, ?, ?, 'seed', 'hospital', 'Demonstration dataset created', ?)""",
            (hid, admin, "admin@biotrack.ug", now_iso()),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

# --------------------------------------------------------------------------
# demonstration history
# --------------------------------------------------------------------------
def _seed_history(conn, hid, admin, eng, eng2, staff, equip_ids, dept, cat, today):
    """Add realistic equipment, fault/repair and maintenance history.

    Everything here is clearly demonstration data. It exists so the dashboard,
    analytics, service histories and reports show representative activity on a
    fresh install; it is not derived from any real hospital.
    """
    # ---- more equipment across departments ------------------------------
    extra = [
        ("CT Scanner", "CT scanners", "Siemens", "Somatom go.Up", "SM-CT-7781",
         "RAD-CT-001", "Radiology", "CT Suite", "operational", -400, 55, 1850000000,
         1200),
        ("MRI Scanner", "MRI scanners", "GE Healthcare", "Signa Explorer", "GE-MR-2205",
         "RAD-MR-001", "Radiology", "MRI Suite", "out_of_service", -800, -25,
         4200000000, None),
        ("Ventilator", "Ventilators", "Dräger", "Savina 300", "DR-VN-9032", "NICU-VN-002",
         "Neonatal Intensive Care Unit (NICU)", "NICU Bay 1", "operational", -120, 40,
         96000000, 120),
        ("Patient Monitor", "Patient monitors", "Mindray", "uMEC12", "MR-PM-7794",
         "THE-PM-011", "Theatre / Surgery", "Theatre 2", "operational", -150, 70,
         18500000, 180),
        ("Infusion Pump", "Infusion pumps", "B. Braun", "Perfusor Space", "BB-IP-1088",
         "THE-IP-021", "Theatre / Surgery", "Theatre 1", "operational", -95, 25,
         12500000, 180),
        ("Defibrillator", "Defibrillators", "Zoll", "R Series", "ZL-DF-3388", "NICU-DF-004",
         "Neonatal Intensive Care Unit (NICU)", "NICU Bay 2", "operational", -70, 200,
         42000000, 240),
        ("Infusion Pump", "Infusion pumps", "Fresenius Kabi", "Injectomat MC Agilia",
         "FK-IP-5512", "PAED-IP-009", "Paediatrics", "Paediatric Ward", "operational",
         -55, 110, 14800000, 180),
        ("Chemistry Analyser", "Laboratory equipment", "Mindray", "BS-240", "MR-LB-3311",
         "LAB-LB-006", "Laboratory", "Chemistry Bench 1", "operational", -210, 35,
         78000000, 90),
        ("Centrifuge", "Laboratory equipment", "Hettich", "Rotina 380", "HT-LB-4402",
         "LAB-LB-007", "Laboratory", "Sample Room", "faulty", -260, 150, 9200000, None),
        ("Ultrasound Machine", "Ultrasound machines", "Mindray", "DC-40", "MR-US-6601",
         "MAT-US-002", "Maternity", "Maternity Scan Room", "operational", -180, 65,
         52000000, 120),
        ("ECG Machine", "ECG machines", "Schiller", "Cardiovit AT-1", "SC-EC-7801",
         "AE-EC-003", "Accident & Emergency", "Resus Room", "operational", -300, 90,
         16800000, 150),
        ("Anaesthesia Machine", "Anaesthesia machines", "Dräger", "Fabius Plus",
         "DR-AN-1204", "THE-AN-002", "Theatre / Surgery", "Theatre 1", "operational",
         -65, 75, 105000000, 120),
        ("Patient Monitor", "Patient monitors", "Mindray", "uMEC12", "MR-PM-7812",
         "AE-PM-006", "Accident & Emergency", "Triage Bay", "awaiting_parts", -220, 20,
         18500000, 150),
        ("Autoclave", "Sterilisation equipment", "Tuttnauer", "3870EA", "TT-ST-6671",
         "CSSD-ST-004", "Central Sterile Services (CSSD)", "CSSD Bay 2", "operational",
         -330, 85, 38500000, 90),
        ("X-ray Machine", "X-ray machines", "Philips", "DigitalDiagnost C50", "PH-XR-1102",
         "RAD-XR-009", "Radiology", "X-ray Room 2", "retired", -3600, 30, 980000000, None),
    ]
    for (name, category, mfr, model, serial, asset, dept_name, location, status,
         installed_days, next_days, cost, warranty_days) in extra:
        cur = conn.execute(
            """INSERT INTO equipment (hospital_id, department_id, category_id, name,
                    manufacturer, model_number, serial_number, asset_number, location,
                    installation_date, purchase_date, warranty_expiry, purchase_cost_ugx,
                    status, assigned_engineer_id, last_maintenance_date,
                    next_maintenance_date, qr_token, notes, created_by, created_at,
                    updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (hid, dept.get(dept_name), cat.get(category), name, mfr, model, serial, asset,
             location,
             (today + dt.timedelta(days=installed_days)).isoformat(),
             (today + dt.timedelta(days=installed_days)).isoformat(),
             (today + dt.timedelta(days=warranty_days)).isoformat() if warranty_days else None,
             cost, status, eng if status not in ("operational", "retired") else eng,
             (today - dt.timedelta(days=30)).isoformat(),
             (today + dt.timedelta(days=next_days)).isoformat(),
             new_token(), "Demonstration record. Not for clinical use.",
             admin, now_iso(), now_iso()),
        )
        equip_ids.setdefault(name, cur.lastrowid)

    # The MRI is deliberately flagged: it shows how equipment is withheld from
    # clinical use with a documented engineering reason.
    mri_id = equip_ids["MRI Scanner"]
    conn.execute(
        """UPDATE equipment SET clinical_use_blocked = 1, blocked_reason = ?,
                blocked_by = ?, blocked_at = ?
            WHERE id = ?""",
        ("Quench pipe inspection overdue and helium level below specification. "
         "Do not use for clinical imaging until the service provider certifies the unit.",
         eng2, (today - dt.timedelta(days=26)).isoformat() + "T11:20:00", mri_id),
    )

    # ---- historical faults, work orders and repairs ---------------------
    history = [
        ("Patient Monitor", staff, "Screen goes blank when the SpO2 cable is moved.",
         "medium", 168, "Loose display ribbon connector.",
         "Reseated the display connector and replaced the SpO2 extension cable.",
         "SpO2 extension cable", "SpO2 cable 1", False, 95, 3),
        ("Infusion Pump", staff, "Occlusion alarm triggers with a free-flowing line.",
         "high", 152, "Pressure sensor drift and worn occlusion spring.",
         "Recalibrated the pressure sensor, replaced the occlusion spring and verified "
         "flow accuracy against a calibrated analyser.", "Occlusion spring",
         "Occlusion spring 1", True, 260, 4),
        ("X-ray Machine", staff, "Exposure button intermittently does not fire.",
         "high", 141, "Worn hand-switch microswitch.",
         "Replaced the exposure hand switch and repeated the radiation output check with "
         "the medical physicist team.", "Hand switch assembly",
         "Hand switch 1", True, 420, 6),
        ("Autoclave", staff, "Cycle aborts at the drying stage.", "medium", 121,
         "Door gasket leaking, preventing vacuum hold.",
         "Replaced the chamber door gasket, cleaned the drain filter and passed three "
         "biological indicator cycles.", "Door gasket", "Gasket 1", True, 300, 2),
        ("Ventilator", staff, "Flow sensor error on self-test.", "critical", 108,
         "Contaminated flow sensor after cleaning with an incompatible agent.",
         "Replaced the flow sensor, ran the manufacturer self-test and calibrated the "
         "oxygen cell. Returned to service after a supervised test lung run.",
         "Flow sensor", "Flow sensor 1", True, 115, 5),
        ("Ultrasound Machine", staff, "Probe cable sheath cracked near the connector.",
         "medium", 96, "Mechanical damage to the probe cable sheath.",
         "Removed the probe from service, replaced the cable sheath and performed an "
         "electrical safety test and image quality check.", "Probe cable sheath",
         "Sheath 1", True, 180, 3),
        ("Anaesthesia Machine", staff, "Vaporiser output reads higher than the dial setting.",
         "high", 74, "Vaporiser calibration drift.",
         "Vaporiser sent to the authorised service agent for calibration; interim "
         "replacement fitted and the machine verified with a gas analyser.",
         "Vaporiser seal kit", "Seal kit 1", True, 510, 8),
        ("ECG Machine", staff, "Baseline wander on lead II.", "low", 61,
         "Failed patient cable and worn electrodes.",
         "Replaced the patient cable, checked all leads and validated the trace against a "
         "calibrator.", "Patient cable", "Cable 1", False, 70, 1),
        ("Haematology Analyser", staff, "Reagent aspiration error on startup.",
         "medium", 45, "Blocked reagent probe and peristaltic tubing wear.",
         "Cleaned the reagent probe, replaced the peristaltic tubing and ran the full "
         "quality-control panel.", "Peristaltic tubing", "Tubing 1", True, 240, 3),
        ("Defibrillator", staff, "Energy delivered is lower than selected on the test load.",
         "critical", 33, "Aging energy storage capacitor.",
         "Replaced the capacitor module and verified delivered energy at 50 J, 100 J and "
         "200 J with a defibrillator analyser.", "Capacitor module",
         "Capacitor 1", True, 330, 7),
        ("Patient Monitor", staff, "NIBP readings fail intermittently.",
         "medium", 21, "Leaking NIBP cuff and tubing.",
         "Replaced the cuff and tubing, calibrated the module and checked against a "
         "reference manometer.", "NIBP cuff", "Cuff 1", True, 85, 2),
        ("Infusion Pump", staff, "Battery does not hold charge for transport use.",
         "low", 12, "End-of-life battery pack.",
         "Replaced the battery pack and confirmed runtime above the manufacturer minimum.",
         "Battery pack", "Battery pack 1", True, 60, 1),
    ]
    for (name, reporter, description, severity, days_ago, diagnosis, repair,
         components, parts_used, verified, downtime, duration_days) in history:
        eid = equip_ids[name]
        dept_id = conn.execute(
            "SELECT department_id FROM equipment WHERE id = ?", (eid,)
        ).fetchone()["department_id"]
        opened = today - dt.timedelta(days=days_ago)
        closed = opened + dt.timedelta(days=duration_days)
        fault_id = conn.execute(
            """INSERT INTO fault_reports (hospital_id, equipment_id, department_id,
                    reported_by, reporter_name, description, severity, reported_at, status,
                    assigned_engineer_id, preliminary_findings, diagnosis, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'closed', ?, ?, ?, ?)""",
            (hid, eid, dept_id, reporter, "Peter Mugisha" if reporter == staff else "Staff",
             description, severity, opened.isoformat() + "T08:40:00", eng,
             "Equipment withdrawn from clinical use and inspected by biomedical engineering.",
             diagnosis, closed.isoformat() + "T16:10:00"),
        ).lastrowid
        wo_id = conn.execute(
            """INSERT INTO work_orders (hospital_id, equipment_id, fault_id, assigned_to,
                    status, priority, summary, opened_at, started_at, closed_at, closed_by,
                    downtime_minutes)
               VALUES (?, ?, ?, ?, 'closed', ?, ?, ?, ?, ?, ?, ?)""",
            (hid, eid, fault_id, eng, severity, f"Repair work order: {name}",
             opened.isoformat() + "T09:30:00",
             (opened + dt.timedelta(hours=3)).isoformat() + "T12:30:00",
             closed.isoformat() + "T16:00:00", eng, downtime),
        ).lastrowid
        conn.execute(
            """INSERT INTO repair_records (hospital_id, work_order_id, equipment_id,
                    engineer_id, diagnosis, repair_performed, components_replaced,
                    spare_parts_used, repair_date, duration_minutes, downtime_minutes,
                    verification_notes, verified_by, verified_at, returned_to_service_at,
                    created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (hid, wo_id, eid, eng, diagnosis, repair, components, parts_used,
             closed.isoformat() + "T15:30:00", 210, downtime,
             "Performance and electrical safety checks completed against the manufacturer "
             "specification before return to service.",
             eng2 if verified else None,
             closed.isoformat() + "T16:05:00" if verified else None,
             closed.isoformat() + "T16:05:00", now_iso()),
        )

    # ---- preventive maintenance schedules and completions ---------------
    schedules = [
        ("Patient Monitor", "Six-monthly performance verification", 180,
         "manufacturer_manual", "Mindray uMEC12 Operator Manual, chapter 9 (demo reference)",
         ["Electrical safety test", "NIBP calibration check", "SpO2 accuracy check",
          "Alarm limit verification"], -9, -189),
        ("Defibrillator", "Annual defibrillator energy verification", 365,
         "manufacturer_manual", "Zoll R Series Service Manual, section 6 (demo reference)",
         ["Delivered energy test", "Battery capacity check", "Pacer function test",
          "Electrical safety test"], 20, -345),
        ("Autoclave", "Quarterly steriliser validation", 90,
         "facility_policy", "CSSD sterilisation policy BT-CSSD-04 (demo reference)",
         ["Door seal inspection", "Chamber temperature check", "Bowie-Dick test",
          "Biological indicator cycle"], 45, -45),
        ("X-ray Machine", "Six-monthly radiology safety check", 180,
         "manufacturer_manual", "Siemens Multix Impact Service Manual, chapter 5 "
         "(demo reference)", ["Tube output check", "Collimator alignment", "Safety "
          "interlock test", "Radiation warning labels"], 12, -168),
    ]
    for (name, title, freq, ref_type, reference, checklist, due_days, last_days) in schedules:
        sid = conn.execute(
            """INSERT INTO maintenance_schedules (hospital_id, equipment_id, name,
                    frequency_days, reference_type, reference, checklist,
                    last_completed_date, next_due_date, is_active, created_by, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
            (hid, equip_ids[name], title, freq, ref_type, reference,
             json.dumps(checklist),
             (today + dt.timedelta(days=last_days)).isoformat(),
             (today + dt.timedelta(days=due_days)).isoformat(),
             eng, (today + dt.timedelta(days=last_days - 10)).isoformat() + "T09:00:00"),
        ).lastrowid
        # Two completed cycles per schedule, six and twelve months back.
        for offset in (freq, freq * 2):
            performed = today + dt.timedelta(days=last_days - offset + freq)
            results = {item: "pass" for item in checklist}
            if offset == freq * 2 and checklist:
                results[checklist[0]] = "pass"
            conn.execute(
                """INSERT INTO maintenance_records (hospital_id, equipment_id, schedule_id,
                        performed_by, performed_at, checklist_results, notes, verified_by,
                        verified_at, returned_to_service, return_to_service_at, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                (hid, equip_ids[name], sid, eng, performed.isoformat() + "T10:15:00",
                 json.dumps(results),
                 "All checks within specification. Minor cleaning and label replacement "
                 "carried out.", eng2, performed.isoformat() + "T14:30:00",
                 performed.isoformat() + "T14:30:00", performed.isoformat() + "T15:00:00"),
            )

    # ---- spare parts and ledger activity --------------------------------
    extra_parts = [
        ("Flow Sensor", "FLW-SEN-110", "Dräger", "Ventilators / Anaesthesia", 3, 2,
         "Mediquip Uganda", "Shelf B1", 1850000),
        ("NIBP Cuff (adult)", "NIBP-CUF-02", "Mindray", "Patient monitors", 7, 4,
         "Mediquip Uganda", "Shelf A3", 210000),
        ("Defibrillator Capacitor Module", "DFB-CAP-04", "Zoll", "Defibrillators", 1, 1,
         "Zoll East Africa", "Shelf E2", 3900000),
        ("Autoclave Door Gasket", "STL-GSK-3870", "Tuttnauer", "Sterilisation equipment",
         0, 1, "Scientific Supplies UG", "Shelf F1", 480000),
        ("ECG Patient Cable", "ECG-CBL-10", "Schiller", "ECG machines", 2, 3,
         "CardioMed EA", "Shelf A5", 950000),
        ("Peristaltic Tubing Kit", "LAB-TUB-77", "Sysmex", "Laboratory equipment", 5, 2,
         "Lab Supply EA", "Shelf C2", 640000),
        ("Occlusion Spring Kit", "INF-OCL-08", "B. Braun", "Infusion pumps", 4, 2,
         "Biomedical Workshop", "Shelf D2", 180000),
    ]
    for (name, pn, mfr, compatible, qty, min_stock, supplier, loc, cost) in extra_parts:
        cur = conn.execute(
            """INSERT INTO spare_parts (hospital_id, name, part_number, manufacturer,
                    compatible_equipment, quantity, min_stock, supplier, purchase_date,
                    storage_location, unit_cost_ugx, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (hid, name, pn, mfr, compatible, qty, min_stock, supplier,
             (today - dt.timedelta(days=120)).isoformat(), loc, cost, now_iso()),
        )
        conn.execute(
            """INSERT INTO spare_part_transactions (hospital_id, part_id, kind,
                    quantity_delta, balance_after, reason, created_at)
               VALUES (?, ?, 'opening', ?, ?, 'Opening balance (demo)', ?)""",
            (hid, cur.lastrowid, qty, qty, now_iso()),
        )

    # ---- demonstration service manual -----------------------------------
    _seed_demo_manual(conn, hid, eng, equip_ids)

    # ---- audit trail -----------------------------------------------------
    audit_rows = [
        ("equipment.create", "equipment", equip_ids["CT Scanner"],
         "Registered CT Scanner (Siemens Somatom go.Up)"),
        ("fault.status", "fault_report", None, "Closed historical repair work orders"),
        ("maintenance.schedule_create", "maintenance_schedule", None,
         "Created preventive maintenance schedules with documented references"),
        ("equipment.clinical_use_block", "equipment", mri_id,
         "MRI flagged not safe for clinical use"),
    ]
    for action, entity, entity_id, detail in audit_rows:
        conn.execute(
            """INSERT INTO audit_logs (hospital_id, user_id, actor_email, action, entity,
                    entity_id, detail, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (hid, admin, "admin@biotrack.ug", action, entity, entity_id, detail,
             now_iso()),
        )


def _seed_demo_manual(conn, hid, eng, equip_ids):
    """Create a small, clearly-labelled demonstration PDF and index its text.

    It is not a manufacturer document and must never be treated as one; the
    title says so and BioAssist labels every answer by how it was produced.
    """
    pages = [
        ("Demo quick-reference extract: ventilator alarms",
         "DEMONSTRATION DOCUMENT - NOT A MANUFACTURER MANUAL.\n\n"
         "This extract exists only to demonstrate BioAssist document search in the "
         "BioTrack demo dataset. Always use the approved service manual supplied by the "
         "manufacturer for real work.\n\n"
         "O2 supply failure alarm\n"
         "1. Confirm the oxygen cylinder is open and has adequate pressure.\n"
         "2. Check the pipeline connection and the inlet filter for obstruction.\n"
         "3. Verify the oxygen cell reading against a calibrated reference.\n"
         "4. Do not silence or bypass an unresolved O2 alarm; remove the ventilator from "
         "clinical use and inform the nurse in charge."),
        ("Demo quick-reference extract: safe preliminary checks",
         "SAFE PRELIMINARY CHECKS\n\n"
         "- Confirm the device is connected to a supply that meets the facility "
         "specification.\n"
         "- Inspect the power cord, plug and fuse for damage before every use.\n"
         "- Perform the manufacturer self-test and record the result.\n"
         "- Never open a device while it is connected to mains power.\n"
         "- Electrical safety testing must be repeated after repair or relocation.\n\n"
         "These checks support, and do not replace, the manufacturer's instructions and "
         "the judgement of a qualified biomedical engineer."),
        ("Demo quick-reference extract: maintenance and documentation",
         "PREVENTIVE MAINTENANCE\n\n"
         "Maintenance intervals are set from the manufacturer recommendation or an "
         "approved facility policy; BioTrack does not assume a single interval for all "
         "equipment.\n\n"
         "Record the following after each service:\n"
         "- Date and engineer.\n"
         "- Tests performed and measured values.\n"
         "- Parts replaced and their part numbers.\n"
         "- Verification result and return-to-service authorisation.\n\n"
         "Equipment must not return to clinical use without documented verification."),
    ]
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
    except ImportError:  # pragma: no cover - optional dependency
        return

    os.makedirs(os.path.join(UPLOAD_DIR, "documents"), exist_ok=True)
    stored = f"documents/demo-{secrets.token_hex(6)}.pdf"
    path = os.path.join(UPLOAD_DIR, stored)
    pdf = canvas.Canvas(path, pagesize=A4)
    width, height = A4
    for heading, body in pages:
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(56, height - 70, heading)
        pdf.setFont("Helvetica", 10.5)
        y = height - 100
        for line in body.split("\n"):
            for chunk in _wrap(line, 95):
                pdf.drawString(56, y, chunk)
                y -= 15
                if y < 60:
                    pdf.showPage()
                    pdf.setFont("Helvetica", 10.5)
                    y = height - 70
        pdf.showPage()
    pdf.save()

    doc_id = conn.execute(
        """INSERT INTO service_documents (hospital_id, equipment_id, title, filename,
                stored_name, mime, page_count, uploaded_by, uploaded_at)
           VALUES (?, ?, ?, ?, ?, 'application/pdf', ?, ?, ?)""",
        (hid, equip_ids["Ventilator"],
         "DEMO ONLY - Ventilator quick-reference extract (not a manufacturer manual)",
         "demo-ventilator-extract.pdf", stored, len(pages), eng, now_iso()),
    ).lastrowid
    for number, (heading, body) in enumerate(pages, start=1):
        conn.execute(
            """INSERT INTO document_pages (document_id, page_no, text)
               VALUES (?, ?, ?)""",
            (doc_id, number, f"{heading}\n{body}"),
        )


def _wrap(text, width):
    words, lines, current = text.split(), [], ""
    for word in words:
        if len(current) + len(word) + 1 > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines or [""]
