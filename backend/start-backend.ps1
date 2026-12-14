# --------------------------------------------------------------
# start-backend.ps1 – launch FastAPI safely (no exe‑blocking)
# --------------------------------------------------------------

# 1️⃣ Move to the project root – literal path handles the & and spaces
Push-Location -LiteralPath "C:\KLU\CreatorIQ - Creator Analytics & Content Performance Dashboard\Creator-Analytics-Content-Performance-Dashboard"

# 2️⃣ Activate the virtual‑environment (adds the right python & packages)
& "backend\venv\Scripts\Activate.ps1"

# 3️⃣ Run uvicorn *as a module* with the full package path
#    This avoids the `ModuleNotFoundError: No module named 'backend'`
python -m uvicorn backend.main:app --reload --port 8000

# Keep the terminal open until you stop it manually.
Write-Host "\nPress Ctrl+C to stop the backend…" -ForegroundColor Yellow

