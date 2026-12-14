# --------------------------------------------------------------
# start-frontend.ps1 – launch Vite (React) dev server
# --------------------------------------------------------------

# 1️⃣ Move to the frontend folder – literal path handles the & and spaces
Push-Location -LiteralPath "$PSScriptRoot"

# 2️⃣ Install dependencies (idempotent, runs quickly if already installed)
npm install

# 3️⃣ Start Vite dev server (will pick port 5173 or fallback to 5174)
npm run dev

# Keep the terminal open until you stop it manually.
Write-Host "\nPress Ctrl+C to stop the frontend…" -ForegroundColor Yellow
