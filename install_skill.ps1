param(
    [string]$Python = 'python',
    [string]$SkillsDirectory,
    [switch]$Update,
    [ValidateSet('4-15s','5-30s')]
    [string]$Variant = '4-15s'
)
$ErrorActionPreference = 'Stop'
$installer = Join-Path $PSScriptRoot 'setup_project.py'
$arguments = @('-X', 'utf8', $installer, '--variant', $Variant.ToLowerInvariant())
if ($SkillsDirectory) { $arguments += @('--skills-dir', $SkillsDirectory) }
if ($Update) { $arguments += '--update' }
& $Python @arguments
if ($LASTEXITCODE -ne 0) { throw "Skill installation failed with exit code $LASTEXITCODE" }
