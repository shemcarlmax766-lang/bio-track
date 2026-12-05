# BioTrack demonstration walkthrough

A 10-minute script for showing BioTrack to a hospital administrator and the biomedical
engineering team. Everything below works in the running app with the seeded demonstration
hospital.

> The demonstration hospital, equipment and service manual are clearly labelled demo data.
> Do not enter patient-identifiable information. BioTrack is not a claim of regulatory
> approval.

## Before you start

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python server.py
```

Open `http://localhost:8000`. All demo accounts use the password `BioTrack2026!`.

| Role | Account |
|---|---|
| Hospital Administrator | `admin@biotrack.ug` |
| Biomedical Engineer | `engineer@biotrack.ug` |
| Second Biomedical Engineer | `engineer2@biotrack.ug` |
| Hospital Staff (ICU) | `staff@biotrack.ug` |

The demo hospital has 25 equipment items across radiology, ICU, theatre, laboratory, CSSD,
maternity and outpatients, plus 12 completed repair histories, five preventive-maintenance
schedules (one overdue) and an 11-line spare-parts inventory.

## 1. Administrator — five minutes

1. **Dashboard** (`/`). Point out total/operational/faulty/under-repair/overdue tiles, then the
   second row: open faults, upcoming maintenance, average repair turnaround and recorded
   downtime. Below it are six-month charts for faults, faults vs repairs, maintenance
   completion and department performance.
2. **Filter** by department and date range — the tiles and charts follow the filter.
3. **Equipment** (`/equipment`). Open *MRI Scanner*. Note the red "not safe for clinical use"
   banner with the engineer's documented reason. It is excluded from clinical use until a
   qualified engineer verifies it.
4. **Fault Reports** (`/faults`) and **Work orders**. Show the full status set and that closing
   requires a note.
5. **Maintenance** (`/maintenance`). One schedule is overdue; each schedule carries its
   manufacturer-manual or facility-policy reference. No interval is assumed.
6. **Spare parts** (`/parts`). Show low-stock items and the ledger: opening balance, receipts,
   issues, running balance. Try issuing more than the stock — it is refused.
7. **Reports** (`/reports`). Preview a report, then download PDF and Excel.
8. **Settings** (sidebar → Settings; `/admin/users`). Use the sub-navigation for departments,
   equipment categories and the audit trail. Download the hospital-scoped database backup from
   the same bar.

## 2. Biomedical engineer — three minutes

1. **BioAssist** (sidebar). Choose *Ventilator*, ask
   "What should I check for an O2 supply failure alarm?" and send. With no AI provider
   configured, BioAssist returns verbatim excerpts from the demonstration manual and labels the
   answer "manual excerpts only". The notice states that BioAssist cannot certify equipment or
   authorise repairs.
2. Open **Service manuals** (`/documents`) and show the indexed page count, then upload a real
   PDF manual and ask a question about it.
3. Open a fault, assign it, record findings and diagnosis, then document the repair. Note the
   required verification before return to service.
4. Register a new equipment item and print its QR label (`/equipment/<id>/label`).

## 3. Hospital staff — two minutes

1. Sign in as `staff@biotrack.ug`. The equipment list is limited to ICU — other departments are
   not visible and are rejected server-side.
2. **Scan QR** (sidebar, `/scan`). On a phone, use the camera scanner; on a desktop browser
   without camera barcode support, type `ICU-PM-007` and open the record.
3. **Report fault**, attach a photograph and submit. The engineers and administrators receive
   in-app notifications immediately.
4. Show that the staff account cannot open maintenance, spare parts, BioAssist or admin pages
   (`403`) even if the URL is typed directly.

## 4. What is intentionally not configured

- **AI provider** — set `BIOASSIST_API_KEY` (and optionally `BIOASSIST_API_URL`,
  `BIOASSIST_MODEL`) in the server environment. Without it BioAssist returns manual excerpts
  only.
- **Email/SMS delivery** — notifications are in-app; the notification module is the single
  insertion point for a future channel.
- **OCR** — scanned-image PDFs index zero pages and the app says so.

## 5. Resetting the demonstration

Stop the server, remove `data/biotrack.sqlite3` and `data/uploads/`, then start it again. The
demo hospital is reseeded. Back up the database and uploads together.

## Verification

```bash
python -m unittest discover -s tests -v     # 52 workflow tests
```

The suite covers authentication and CSRF, session revocation, role boundaries, tenant
isolation, equipment and QR workflows, scanning, the fault → work order → repair →
return-to-service path, maintenance rules, spare parts, dashboard analytics, PDF/Excel export,
backups, upload validation and BioAssist answer modes.
