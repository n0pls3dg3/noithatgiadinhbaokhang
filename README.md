# Nội Thất Gia Đình Bảo Khang

Source snapshot of the Flask website running on the VPS, taken on 2026-10-15.

## Stack

Python 3.12, Flask, Gunicorn, Microsoft SQL Server via pymssql, and Nginx.
The production application is located at `/home/vmadmin/web2` and runs under
`noithatbaokhang.service`.

## Configuration

This repository intentionally starts with a fresh Git history because the old
repository contains hardcoded credentials and large media assets.
Database credentials, Flask secret key, SMTP settings and initial admin password
have been changed to environment variables in this copy only.

1. Create a Python virtual environment and install `requirements.txt`.
2. Set every variable listed in `.env.example` using your private deployment
   configuration. Never commit the real values. The application does not load
   `.env` automatically. A systemd `EnvironmentFile` can supply these variables.
3. Restore `data/` and `uploads/` separately from the VPS backup. These directories
   contain runtime media and are not included in Git.
4. Provide an appropriate SQL Server database. Review the existing startup code
   before launching: it can initialize schema and seed records.
5. Start with `gunicorn --bind 127.0.0.1:8000 server:app` after configuration.

`INITIAL_ADMIN_PASSWORD` is required if startup needs to create the initial admin.
`MAIL_SMTP_*` and `MAIL_EMAIL_RECEIVER` configure `mail_helper.py`; the unprefixed
SMTP variables configure the separate mail code in `server.py`.

## Production status

This snapshot has NOT been deployed over the running website. Production still
uses its original code and configuration. Do not replace it or run `git pull` in
the production folder until a backup exists and the environment variables have
been configured. The database and media need their own backups; Git is not a
backup of the entire site.

Before deploying changes, test in a separate directory and database. Keep the
current Flask secret key in private production configuration if existing sessions
must remain valid. Restart the service only after validation and preserve a rollback.
