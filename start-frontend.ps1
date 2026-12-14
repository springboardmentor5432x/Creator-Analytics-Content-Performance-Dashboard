# PowerShell script to start the Vite dev server
# This script handles the ampersand in the path by using a quoted literal.
$projectPath = 'C:\KLU\CreatorIQ - Creator Analytics & Content Performance Dashboard\Creator-Analytics-Content-Performance-Dashboard\frontend'
Set-Location -LiteralPath $projectPath
# Use the local Vite binary via npm script
npm run dev

