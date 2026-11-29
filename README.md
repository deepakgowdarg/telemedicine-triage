# Telemedicine Triage System with Emergency Quick Access

A college mini project (5th semester, Computer Science and Engineering).

## What it does

- **Emergency Quick Access:** a page that works without login, showing emergency warning signs and a Call 112 button.
- **Patient area:** registration, login, symptom submission, and a rule-based preliminary urgency result.
- **Special conditions:** patients can record conditions such as heart disease or cancer treatment, which add extra warning-sign checks.
- **Remote updates:** patients can say whether they are better, worse or the same since their last submission.
- **Doctor dashboard:** doctors see submissions from their assigned patients, sorted by urgency, and set follow-up dates.

## Important limitations

- This is an educational prototype. It is not a clinically validated diagnostic system.
- The triage rules are illustrative and must be reviewed by qualified healthcare professionals before any real use.
- The system does not diagnose conditions and does not replace a doctor or emergency services.
- Video consultation, chat, ambulance dispatch, and hospital alerts are not implemented.

## Technology

- Frontend: HTML, CSS, Bootstrap
- Backend: Python Flask
- Database: MySQL
- Triage: transparent Python rules

## Setup

1. Clone the project and open the folder in VS Code.
2. Create and activate a virtual environment: