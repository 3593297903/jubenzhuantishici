param(
    [string]$Python = 'python',
    [string]$SkillsDirectory,
    [switch]$Update
)
$ErrorActionPreference = 'Stop'
$installer = Join-Path $PSScriptRoot 'setup_project.py'
$arguments = @('-X', 'utf8', $installer)
if ($SkillsDirectory) { $arguments += @('--skills-dir', $SkillsDirectory) }
if ($Update) { $arguments += '--update' }
& $Python @arguments
if ($LASTEXITCODE -ne 0) { throw "Skill installation failed with exit code $LASTEXITCODE" }
