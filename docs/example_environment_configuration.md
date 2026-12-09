# Copy this file to .env and replace placeholder values before running the app.

# Required: High-entropy secret used for HMAC license signing and session/token security
SECRET_KEY=change-me-to-a-strong-random-secret

# Optional: Database URL (defaults to local SQLite if not set in app/config.py)
# DATABASE_URL=sqlite:///./data/licenses.db

# Optional: Default local backup directory used by owner backup service
# BACKUP_LOCAL_DIR=data/backups

# Optional: Cloud backup credentials (populate according to your cloud backup setup)
# CLOUD_BACKUP_PROVIDER=
# CLOUD_BACKUP_BUCKET=
# CLOUD_BACKUP_ACCESS_KEY=
# CLOUD_BACKUP_SECRET_KEY=