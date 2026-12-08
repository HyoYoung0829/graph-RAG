# 챗봇(질문 경로)이 쓰는 모델 호출 방식을 바꾼다. .env의 LLM_GENERATOR 한 줄만 고치고 다른 값은 건드리지 않는다.
#   openai: OpenAI API(gpt-6-luna). 빠르고 질문당 약 0.1센트가 청구된다. OPENAI_API_KEY 필요
#   codex : Codex CLI(구독). 비용 없음, 느리고 5시간 사용 한도가 있다
# 바꾼 뒤 백엔드(uvicorn)를 다시 켜야 적용된다.
#
# 사용 (저장소 루트):
#   .\scripts\switch-llm.ps1 openai
#   .\scripts\switch-llm.ps1 codex
#   .\scripts\switch-llm.ps1          # 지금 값만 보여 준다
param([ValidateSet("openai", "codex")][string]$Mode)

$envFile = Join-Path (Split-Path $PSScriptRoot -Parent) ".env"
if (-not (Test-Path $envFile)) { throw ".env가 없다: $envFile" }
$lines = @(Get-Content $envFile -Encoding UTF8)
$current = ($lines | Where-Object { $_ -match '^\s*LLM_GENERATOR\s*=' } | Select-Object -Last 1) -replace '^\s*LLM_GENERATOR\s*=\s*', ''
if (-not $current) { $current = "codex (기본값)" }

if (-not $Mode) {
    Write-Output "지금: $current"
    return
}

if ($lines -match '^\s*LLM_GENERATOR\s*=') {
    $lines = $lines -replace '^\s*LLM_GENERATOR\s*=.*$', "LLM_GENERATOR=$Mode"
} else {
    $lines += ""
    $lines += "# 챗봇 모델 호출: openai | codex (scripts/switch-llm.ps1로 바꾼다)"
    $lines += "LLM_GENERATOR=$Mode"
}
# BOM 없는 UTF-8로 쓴다(uv --env-file이 읽는다)
[System.IO.File]::WriteAllLines($envFile, $lines, (New-Object System.Text.UTF8Encoding $false))
Write-Output "바꿈: $current → $Mode. 백엔드를 다시 켜면 적용된다."
