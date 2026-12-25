<#
.SYNOPSIS
Automated merge of a feature/fix branch into dev with code review gate + CI health check.

.WORKFLOW
1. Run scripts/code-review-gate.ps1 -Base dev  (blockers => abort, nothing changed)
2. Fast-forward dev to origin/dev, then merge branch with --no-ff
3. Push dev to origin
4. Poll GitHub Actions for the dev push; fail loudly if the run is not green

.RULES
docs/DEV-RULES.md 1.3 (user verification gate is manual; this script only checks the
mechanical/CI gates), 1.4 (CI health required before merge is considered done).

.PARAMETER Branch
Branch to merge into dev. Default: current branch.

.PARAMETER SkipPush
Do not push after merge (local merge only).

.PARAMETER CiTimeoutSec
Seconds to poll CI before giving up (default 900).

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts/merge-dev.ps1
#>
param(
    [string]$Branch = (git branch --show-current),
    [switch]$SkipPush,
    [int]$CiTimeoutSec = 900
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

function Fail {
    param([string]$Msg)
    Write-Host "[merge-dev] FAILED: $Msg" -ForegroundColor Red
    exit 1
}

function Invoke-Git {
    # PS 5.1: native command stderr under $ErrorActionPreference='Stop' raises
    # NativeCommandError and aborts the script (git fetch/push print to stderr).
    # Capture both streams as text, print plainly, and return the exit code so
    # callers never depend on $LASTEXITCODE being stable across pipelines.
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$GitArgs)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $lines = & git @GitArgs 2>&1
        $code = $LASTEXITCODE
        foreach ($line in $lines) {
            if ($line -is [System.Management.Automation.ErrorRecord]) {
                Write-Host $line.ToString()
            } else {
                Write-Host $line
            }
        }
        $script:LastGitOutput = ($lines | ForEach-Object {
            if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.ToString() } else { $_ }
        }) -join "`n"
        return $code
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Get-GitHubToken {
    # Read PAT from Git Credential Manager (git credential fill is unreliable
    # on PS 5.1; GCM subcommand is the supported channel).
    $out = @('protocol=https', 'host=github.com', '') | git credential-manager get 2>$null
    $pw = ($out | Where-Object { $_ -like 'password=*' }) -replace '^password=', ''
    if (-not $pw) { return $null }
    return $pw.Trim()
}

if (-not $Branch) { Fail 'Cannot determine branch.' }
if ($Branch -eq 'dev') { Fail "Refusing to merge 'dev' into itself. Run from the feature branch." }

Write-Host "[merge-dev] Target: $Branch -> dev"

# ---------- gate ----------
Write-Host '[merge-dev] Running code review gate...'
& (Join-Path $PSScriptRoot 'code-review-gate.ps1') -Base dev
if ($LASTEXITCODE -ne 0) {
    Fail 'Code review gate reported blockers. Merge aborted (nothing changed).'
}
Write-Host '[merge-dev] Gate passed.' -ForegroundColor Green

# ---------- sync & merge ----------
$rc = Invoke-Git fetch origin
if ($rc -ne 0) { Fail 'fetch origin failed during sync.' }
$localDev = git rev-parse dev
$originDev = git rev-parse origin/dev
if ($localDev -ne $originDev) {
    Write-Host "[merge-dev] Fast-forwarding local dev to origin/dev ($($originDev.Substring(0,7)))..."
    $rc = Invoke-Git checkout dev
    if ($rc -ne 0) { Fail 'checkout dev failed.' }
    $rc = Invoke-Git merge --ff-only origin/dev
    if ($rc -ne 0) { Fail 'Could not fast-forward dev to origin/dev.' }
}
$rc = Invoke-Git checkout dev
if ($rc -ne 0) { Fail 'checkout dev failed.' }
$currentBranch = git branch --show-current
if ($currentBranch -ne 'dev') {
    Fail "Expected to be on 'dev' but on '$currentBranch'. Merge aborted - nothing changed."
}
$rc = Invoke-Git merge --no-ff $Branch -m "Merge $Branch into dev"
if ($rc -ne 0) {
    Write-Host '[merge-dev] Merge conflicts detected. Resolve manually, do NOT run merge-dev again.' -ForegroundColor Yellow
    Fail 'Merge conflict. See git status.'
}

$mergeSha = git rev-parse HEAD
Write-Host "[merge-dev] Merged at $($mergeSha.Substring(0,7))"

# ---------- post-merge safety check (PS 5.1 output-truncation guard) ----------
# A chained checkout/merge can silently not take effect on PS 5.1; verify the
# target branch is actually gone from 'git branch --no-merged dev' before push.
$noMerged = git branch --no-merged dev
if ($LASTEXITCODE -ne 0) { Fail 'git branch --no-merged dev failed.' }
$unmergedList = @($noMerged) | ForEach-Object { ($_ -replace '^[*\s]+', '').Trim() } | Where-Object { $_ }
if ($unmergedList -contains $Branch) {
    Fail "Merge did not take effect: '$Branch' still listed in 'git branch --no-merged dev'. Dev is still at $($mergeSha.Substring(0,7)); resolve manually per DEV-RULES 1.1."
}
if ($unmergedList.Count -gt 0) {
    Write-Host "[merge-dev] WARNING: other unmerged branches remain: $($unmergedList -join ', '). This script only verifies '$Branch'." -ForegroundColor Yellow
}
Write-Host "[merge-dev] Verified: '$Branch' no longer appears in 'git branch --no-merged dev'." -ForegroundColor Green

if ($SkipPush) {
    Write-Host '[merge-dev] -SkipPush: not pushing.' -ForegroundColor Yellow
    exit 0
}

# ---------- push ----------
Write-Host '[merge-dev] Pushing dev to origin...'
$rc = Invoke-Git push origin dev
if ($rc -ne 0) { Fail 'Push to origin/dev failed.' }

# ---------- post-push sync check ----------
# PS 5.1 can truncate push output; verify local dev and origin/dev actually match.
# DEV-RULES 27.5: a stale zero-byte .git/**/*.lock turns every ref write into a
# silent no-op (update-ref / fetch exit 0 but nothing lands on disk), which shows
# up here as a bogus 'Push not synced'. Clear dead locks first, refresh the
# tracking ref with an explicit refspec, and only fail after checking ls-remote.
$gitDir = git rev-parse --absolute-git-dir
$deadLocks = @(Get-ChildItem -Path $gitDir -Recurse -Filter '*.lock' -Force -ErrorAction SilentlyContinue | Where-Object { $_.Length -eq 0 })
if ($deadLocks.Count -gt 0) {
    $gitProcs = @(Get-Process -Name git -ErrorAction SilentlyContinue)
    if ($gitProcs.Count -eq 0) {
        $deadLocks | ForEach-Object { Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue }
        Write-Host "[merge-dev] Cleared $($deadLocks.Count) dead lock file(s) before sync check." -ForegroundColor Yellow
    }
}
$rc = Invoke-Git -c maintenance.auto=false -c gc.auto=0 fetch origin '+refs/heads/dev:refs/remotes/origin/dev'
if ($rc -ne 0) { Fail 'fetch origin failed during post-push sync check.' }
$localDev = git rev-parse dev
$originDev = git rev-parse origin/dev
if ($localDev -ne $originDev) {
    $remoteDevLine = git ls-remote origin refs/heads/dev
    $remoteDev = ($remoteDevLine -split '\s+' | Select-Object -First 1)
    if ($remoteDev -eq $localDev) {
        # Remote already has the merge; only the local tracking ref failed to land.
        Invoke-Git -c maintenance.auto=false -c gc.auto=0 pack-refs --all --prune | Out-Null
        $originDev = git rev-parse origin/dev
    }
}
if ($localDev -ne $originDev) {
    Fail "Push not synced: local dev=$($localDev.Substring(0,7)), origin/dev=$($originDev.Substring(0,7)). See DEV-RULES 27.5 (dead lock / ref layer); do not re-run merge-dev."
}
Write-Host "[merge-dev] Verified: dev and origin/dev in sync at $($localDev.Substring(0,7))." -ForegroundColor Green

# ---------- CI health check ----------
$token = Get-GitHubToken
if (-not $token) {
    Write-Host '[merge-dev] No GitHub token available via git credential; CI check skipped. Verify run status in Actions UI.' -ForegroundColor Yellow
    exit 0
}

$headers = @{ Authorization = "Bearer $token"; 'User-Agent' = 'forge-merge-dev' }

# Repo slug must be derived from origin, not hardcoded: the Actions API 404s silently
# against a stale owner/repo pair and the loop then just times out (2026-12-19).
$remoteUrl = git remote get-url origin
$slugMatch = [regex]::Match("$remoteUrl", 'github\.com[:/]+([^/]+)/(.+?)(?:\.git)?$')
if (-not $slugMatch.Success) {
    Write-Host "[merge-dev] Cannot derive repo slug from origin ($remoteUrl); CI check skipped. Verify run status in Actions UI." -ForegroundColor Yellow
    exit 0
}
$repoSlug = "$($slugMatch.Groups[1].Value)/$($slugMatch.Groups[2].Value)"
Write-Host "[merge-dev] Repo slug: $repoSlug"

Write-Host "[merge-dev] Polling GitHub Actions (timeout ${CiTimeoutSec}s)..."
$deadline = (Get-Date).AddSeconds($CiTimeoutSec)
$lastStatus = $null
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 15
    try {
        $runs = Invoke-RestMethod -Headers $headers -Uri "https://api.github.com/repos/$repoSlug/actions/runs?event=push&branch=dev&per_page=5"
        $run = $runs.workflow_runs | Where-Object { $_.head_sha -eq $mergeSha } | Select-Object -First 1
        if ($run) {
            $lastStatus = $run.status
            if ($run.status -eq 'completed') {
                if ($run.conclusion -eq 'success') {
                    Write-Host "[merge-dev] CI green for $($mergeSha.Substring(0,7)) ($($run.conclusion))." -ForegroundColor Green
                    Write-Host '[merge-dev] NOTE: per DEV-RULES 1.3, keep the branch PR open until you verify the change manually.' -ForegroundColor Yellow
                    exit 0
                } else {
                    Fail "CI run $($run.html_url) conclusion=$($run.conclusion). Merge not verified - do not delete branch."
                }
            }
        }
    } catch {
        Write-Host "[merge-dev] CI poll warning: $_" -ForegroundColor Yellow
    }
    Write-Host "[merge-dev] ... CI still $(if ($null -eq $lastStatus) { 'pending' } else { $lastStatus }) ($(($deadline - (Get-Date)).TotalSeconds.ToString('0'))s left)"
}
Fail "CI did not finish within ${CiTimeoutSec}s. Verify run status in Actions UI before proceeding."
