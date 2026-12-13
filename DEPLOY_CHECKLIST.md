# Deployment checklist

This checklist is based on the working tree, local `telemedicine_db`, and the repository's locally recorded `origin/main` reference. No Aiven database or Render deployment history was queried. The actual Aiven schema must be inspected before applying DDL.

## 1. Database schema

### Local database

Local `telemedicine_db` was inspected read-only on MySQL 8.0.45. It has 14 tables:

| Table | Columns |
|---|---|
| `appointments` | `appointment_id`, `patient_id`, `doctor_id`, `appointment_date`, `status` |
| `consultations` | `consultation_id`, `record_id`, `doctor_id`, `room_name`, `created_at` |
| `doctor_advice` | `advice_id`, `record_id`, `doctor_id`, `advice_text`, `updated_at` |
| `doctor_patient_assignments` | `assignment_id`, `doctor_id`, `patient_id`, `follow_up_date` |
| `doctors` | `doctor_id`, `user_id`, `specialization`, `facility_id`, `council_reg_number`, `status` |
| `facilities` | `facility_id`, `user_id`, `name`, `facility_type`, `license_number`, `district`, `address`, `phone`, `status`, `created_at` |
| `patient_conditions` | `patient_condition_id`, `patient_id`, `condition_id`, `diagnosis_date`, `treating_doctor` |
| `patient_details` | `patient_id`, `user_id`, `age`, `phone`, `medical_history`, `facility_id` |
| `patient_images` | `image_id`, `record_id`, `patient_id`, `mime_type`, `image_data`, `description`, `created_at` |
| `prescription_notes` | `prescription_id`, `consultation_id`, `medicine_name`, `dose`, `frequency`, `duration`, `instructions`, `created_at` |
| `special_conditions` | `condition_id`, `name`, `description` |
| `symptom_records` | `record_id`, `patient_id`, `symptoms`, `duration`, `additional_notes`, `created_at`, `change_since_last` |
| `triage_results` | `result_id`, `record_id`, `urgency_level`, `matched_rules`, `recommendation`, `assessed_at` |
| `users` | `user_id`, `full_name`, `email`, `password_hash`, `role`, `created_at` |

### Aiven target and known repository baseline differences

The Aiven database was not contacted, so its current tables and columns are unknown. The repository's baseline schema at `origin/main` (`061cdc5`) creates nine tables. Compared with the local schema and current application, that baseline needs:

- Five additional tables: `facilities`, `doctor_patient_assignments`, `doctor_advice`, `patient_conditions`, `special_conditions`.
- `users.role` must allow `facility` in addition to `patient` and `doctor`.
- New nullable columns: `patient_details.facility_id`, `doctors.facility_id`, `doctors.council_reg_number`, and `symptom_records.change_since_last`.
- `doctors.status` (`ENUM('pending','approved','rejected')`, default `approved`).
- The existing `appointments` table already has all five required columns in the baseline schema.

First select the intended Aiven database in its SQL console and compare it with the local column list above:

```sql
SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
ORDER BY TABLE_NAME, ORDINAL_POSITION;
```

Back up the database before migrating. `CREATE TABLE IF NOT EXISTS` does not repair an existing table with a different definition; inspect such tables and resolve drift before continuing.

### MySQL 8 migration SQL

Run the table-creation statements from `database/schema.sql` first to create the nine baseline tables. Its opening `CREATE DATABASE`/`USE telemedicine_db` lines assume that database name and may not match the Aiven database; select the correct Aiven database instead. Then, in the same SQL session, apply the following. These statements create the five additional tables and conditionally add missing columns/constraints.

**Compatibility note:** MySQL 8.0.45 rejects `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` with syntax error 1064. The guarded `INFORMATION_SCHEMA` + prepared-statement form below is used instead. Do not substitute MariaDB's `ADD COLUMN IF NOT EXISTS` syntax.

```sql
CREATE TABLE IF NOT EXISTS facilities (
    facility_id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    name VARCHAR(150) NOT NULL,
    facility_type ENUM('clinic', 'hospital') NOT NULL,
    license_number VARCHAR(50) NOT NULL,
    district VARCHAR(100) NOT NULL,
    address TEXT,
    phone VARCHAR(15) DEFAULT NULL,
    status ENUM('pending', 'approved', 'rejected') NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (facility_id),
    UNIQUE KEY uq_facilities_user (user_id),
    UNIQUE KEY uq_facilities_license (license_number),
    CONSTRAINT fk_facilities_user
        FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS special_conditions (
    condition_id INT NOT NULL AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    PRIMARY KEY (condition_id),
    UNIQUE KEY uq_special_conditions_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS doctor_patient_assignments (
    assignment_id INT NOT NULL AUTO_INCREMENT,
    doctor_id INT NOT NULL,
    patient_id INT NOT NULL,
    follow_up_date DATE DEFAULT NULL,
    PRIMARY KEY (assignment_id),
    UNIQUE KEY uq_assignment (doctor_id, patient_id),
    KEY ix_assignment_patient (patient_id),
    CONSTRAINT fk_assignment_doctor
        FOREIGN KEY (doctor_id) REFERENCES doctors (doctor_id) ON DELETE CASCADE,
    CONSTRAINT fk_assignment_patient
        FOREIGN KEY (patient_id) REFERENCES patient_details (patient_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS doctor_advice (
    advice_id INT NOT NULL AUTO_INCREMENT,
    record_id INT NOT NULL,
    doctor_id INT NOT NULL,
    advice_text TEXT NOT NULL,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (advice_id),
    UNIQUE KEY uq_doctor_advice_record (record_id),
    KEY ix_doctor_advice_doctor (doctor_id),
    CONSTRAINT fk_doctor_advice_record
        FOREIGN KEY (record_id) REFERENCES symptom_records (record_id) ON DELETE CASCADE,
    CONSTRAINT fk_doctor_advice_doctor
        FOREIGN KEY (doctor_id) REFERENCES doctors (doctor_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS patient_conditions (
    patient_condition_id INT NOT NULL AUTO_INCREMENT,
    patient_id INT NOT NULL,
    condition_id INT NOT NULL,
    diagnosis_date DATE DEFAULT NULL,
    treating_doctor VARCHAR(100) DEFAULT NULL,
    PRIMARY KEY (patient_condition_id),
    UNIQUE KEY uq_patient_condition (patient_id, condition_id),
    KEY ix_patient_conditions_condition (condition_id),
    CONSTRAINT fk_patient_condition_patient
        FOREIGN KEY (patient_id) REFERENCES patient_details (patient_id) ON DELETE CASCADE,
    CONSTRAINT fk_patient_condition_condition
        FOREIGN KEY (condition_id) REFERENCES special_conditions (condition_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Widen the existing role enum only if it does not yet include facility.
SET @ddl = IF(
    EXISTS (
        SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users'
          AND COLUMN_NAME = 'role' AND COLUMN_TYPE LIKE '%facility%'
    ),
    'SELECT ''users.role already includes facility''',
    'ALTER TABLE `users` MODIFY COLUMN `role` ENUM(''patient'',''doctor'',''facility'') NOT NULL'
);
PREPARE deploy_stmt FROM @ddl;
EXECUTE deploy_stmt;
DEALLOCATE PREPARE deploy_stmt;

-- Add each missing column. Existing columns are left unchanged; verify their types separately.
SET @ddl = IF(
    EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'patient_details' AND COLUMN_NAME = 'facility_id'),
    'SELECT ''patient_details.facility_id already exists''',
    'ALTER TABLE `patient_details` ADD COLUMN `facility_id` INT NULL'
);
PREPARE deploy_stmt FROM @ddl; EXECUTE deploy_stmt; DEALLOCATE PREPARE deploy_stmt;

SET @ddl = IF(
    EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'doctors' AND COLUMN_NAME = 'facility_id'),
    'SELECT ''doctors.facility_id already exists''',
    'ALTER TABLE `doctors` ADD COLUMN `facility_id` INT NULL'
);
PREPARE deploy_stmt FROM @ddl; EXECUTE deploy_stmt; DEALLOCATE PREPARE deploy_stmt;

SET @ddl = IF(
    EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'doctors' AND COLUMN_NAME = 'council_reg_number'),
    'SELECT ''doctors.council_reg_number already exists''',
    'ALTER TABLE `doctors` ADD COLUMN `council_reg_number` VARCHAR(50) NULL'
);
PREPARE deploy_stmt FROM @ddl; EXECUTE deploy_stmt; DEALLOCATE PREPARE deploy_stmt;

SET @ddl = IF(
    EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'doctors' AND COLUMN_NAME = 'status'),
    'SELECT ''doctors.status already exists''',
    'ALTER TABLE `doctors` ADD COLUMN `status` ENUM(''pending'',''approved'',''rejected'') NOT NULL DEFAULT ''approved'''
);
PREPARE deploy_stmt FROM @ddl; EXECUTE deploy_stmt; DEALLOCATE PREPARE deploy_stmt;

SET @ddl = IF(
    EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'symptom_records' AND COLUMN_NAME = 'change_since_last'),
    'SELECT ''symptom_records.change_since_last already exists''',
    'ALTER TABLE `symptom_records` ADD COLUMN `change_since_last` VARCHAR(20) NULL'
);
PREPARE deploy_stmt FROM @ddl; EXECUTE deploy_stmt; DEALLOCATE PREPARE deploy_stmt;

-- Add the facility foreign keys only when the matching column is not already linked.
SET @ddl = IF(
    EXISTS (
        SELECT 1 FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
        WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = 'patient_details'
          AND COLUMN_NAME = 'facility_id' AND REFERENCED_TABLE_NAME = 'facilities'
    ),
    'SELECT ''patient_details facility foreign key already exists''',
    'ALTER TABLE `patient_details` ADD CONSTRAINT `fk_patient_facility` FOREIGN KEY (`facility_id`) REFERENCES `facilities` (`facility_id`) ON DELETE SET NULL'
);
PREPARE deploy_stmt FROM @ddl; EXECUTE deploy_stmt; DEALLOCATE PREPARE deploy_stmt;

SET @ddl = IF(
    EXISTS (
        SELECT 1 FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
        WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = 'doctors'
          AND COLUMN_NAME = 'facility_id' AND REFERENCED_TABLE_NAME = 'facilities'
    ),
    'SELECT ''doctors facility foreign key already exists''',
    'ALTER TABLE `doctors` ADD CONSTRAINT `fk_doctor_facility` FOREIGN KEY (`facility_id`) REFERENCES `facilities` (`facility_id`) ON DELETE SET NULL'
);
PREPARE deploy_stmt FROM @ddl; EXECUTE deploy_stmt; DEALLOCATE PREPARE deploy_stmt;
```

The `special_conditions` table must also contain the condition choices expected by the app; the DDL creates its structure but does not copy local rows. Migrate lookup rows separately after reviewing them. Do not copy patient data as part of this schema migration.

## 2. Environment variables

`config.py` is the only file reading environment variables. `load_dotenv()` loads a local `.env` file when present; Render should receive settings through its environment configuration instead.

| Variable | Read by code | Needed on Render |
|---|---|---|
| `DB_HOST` | MySQL host; defaults to `localhost` | Yes; set to the Aiven hostname |
| `DB_PORT` | MySQL port; defaults to `3306` | Yes; set to Aiven's assigned port |
| `DB_USER` | MySQL user; defaults to `root` | Yes |
| `DB_PASSWORD` | MySQL password; defaults to empty | Yes |
| `DB_NAME` | Database name; defaults to `telemedicine_db` | Yes; set the Aiven database name |
| `SECRET_KEY` | Flask session signing key; defaults to an insecure development value | Yes; set a unique random secret |
| `ADMIN_KEY` | Admin gate key; defaults to empty | Yes if admin approval routes are to be usable; otherwise those routes cannot authenticate an admin |

No other `os.getenv`, `os.environ`, or `getenv` reads were found. `PORT` is not read by application code; configure the Render start command to bind Gunicorn to Render's `$PORT`. The app does not set explicit Aiven TLS/CA options, so verify the Aiven TLS policy before production use.

## 3. Files changed since the deployment baseline

Assumption: the last deployment baseline is the local remote-tracking ref `origin/main` at `061cdc5` ("Add verified first-aid videos"). This is based on local `git log`/`git diff`; Render's actual deployed commit was not checked.

Committed after that baseline:

- `2022e03` — Adaptive follow-up questions: `routes/patient.py`, `templates/symptom_form.html`, `tests/test_followup.py`, `triage/followup.py`.
- `f12b6bb` — Specialist suggestion and risk level: `routes/patient.py`, `templates/triage_result.html`, `tests/test_specialists.py`, `triage/specialists.py`.
- `88beb08` — First-aid YouTube buttons: `content/first_aid.py`, `templates/first_aid_detail.html`.

Current worktree changes not committed:

- Modified: `routes/doctor.py`, `routes/patient.py`, `templates/doctor_dashboard.html`, `templates/patient_dashboard.html`.
- New: `templates/appointment_booking.html`, `templates/appointments.html`, `templates/doctor_appointments.html`, `tests/test_appointments.py`.
- This `DEPLOY_CHECKLIST.md` is also new and intentionally uncommitted.

Review the appointment changes before deploying them; they are not part of the commits listed above.

## 4. Do not deploy

- `.env` — local secrets; ignored by Git. Never commit or copy it to Render.
- `venv/`, `__pycache__/`, `*.pyc`, and `.pytest_cache/` — local dependencies/generated files, not deployment sources.
- `.git/` — repository metadata, not application runtime files.
- Any local password-reset or credential-bearing script. No `reset_doctor_password.py` or similarly named script is present in the current project file list; do not add one to the deployment.
- Do not deploy a local database dump containing patient or other private data.

## Deploy steps

1. Confirm the intended deployment commit in Git; review or exclude the uncommitted appointment files.
2. Back up Aiven, select the correct database, inspect its schema with the read-only query above, then apply only the missing DDL. Keep the migration in one SQL session.
3. Configure Render's Python build/install from `requirements.txt`, set the environment variables above, and use a Gunicorn command that binds `0.0.0.0:$PORT`.
4. Confirm Aiven network access and TLS settings, then deploy and smoke-test registration/login, triage, appointments, doctor review, and first-aid pages.
5. Keep `.env`, local dependencies, generated caches, and database dumps out of Git and Render.

No `git push` was run and no remote database was contacted for this checklist.
