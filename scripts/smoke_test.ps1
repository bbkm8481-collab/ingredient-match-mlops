param([string]$ApiUrl = "http://localhost:8000", [string]$Ingredient = "apple")
$ErrorActionPreference = "Stop"
$health = Invoke-RestMethod "$ApiUrl/health" -TimeoutSec 120
if ($health.status -ne "ok") { throw "Health check failed" }
$body = @{ ingredient = $Ingredient; top_k = 3 } | ConvertTo-Json
$result = Invoke-RestMethod "$ApiUrl/similar" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 120
if ($result.matches.Count -lt 1) { throw "No recommendations returned" }
"Matched food: $($result.matched_food.description)"
$result.matches | ForEach-Object { "  {0:N3}  {1}" -f $_.similarity, $_.food.description }
"PASS: model=$($health.model_version), foods=$($health.food_count), commit=$($health.git_commit)"
