# Universal License Management

SQLite 3 + FastAPI + Jinja2 + Tailwind CSS + Alpine.js + Chart.js/Matplotlib licensing platform with `7, 30, 90, 180, and 365`-day plans, device binding, expiry locking, owner self-lock enforcement, rate limiting, local/cloud backups, and a `pip`-installable Python SDK (`universal-license-sdk`).

## 1. Setup & Installation (Python 3.9+)

```bash
cd universal-license-management
python -m venv env
env\Scripts\activate          # Linux/macOS: source env/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install --no-cache-dir -e ./sdk/python_license_sdk
copy .env.example .env         # Linux/macOS: cp .env.example .env