# Start im entpackten Projektordner. Legt ausschließlich ein NEUES öffentliches Repository an.
param([ValidatePattern('^[A-Za-z0-9._-]+$')][string]$Repository = 'gottesdienste-rss')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program ist fehlgeschlagen (Exit $LASTEXITCODE)." }
}
foreach ($cmd in @('git','gh')) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        throw "$cmd fehlt. Bitte Git und GitHub CLI installieren (siehe README.md)."
    }
}
if (Test-Path .git) { throw 'Dieser Ordner ist bereits ein Git-Repository. Bitte eine neue ZIP-Kopie entpacken oder README manuell befolgen.' }
& gh auth status --hostname github.com
if ($LASTEXITCODE -ne 0) {
    Invoke-Checked gh @('auth','login','--hostname','github.com','--web','--git-protocol','https')
}
$Owner = (& gh api user --jq '.login').Trim()
if ($LASTEXITCODE -ne 0 -or -not $Owner) { throw 'GitHub-Konto konnte nicht bestimmt werden.' }
$FullName = "$Owner/$Repository"
Write-Host "Es wird ein NEUES öffentliches GitHub-Repository erstellt: $FullName" -ForegroundColor Yellow
Write-Host 'Quellcode und spätere Zwischenspeicher mit öffentlichen Gottesdienstterminen sind öffentlich sichtbar.'
if ((Read-Host 'Zur Freigabe JA eingeben') -cne 'JA') { Write-Host 'Abgebrochen.'; exit 0 }
Invoke-Checked gh @('auth','setup-git','--hostname','github.com')
Invoke-Checked git @('init','-b','main')
# Nur in diesem neuen Projektordner; keine globale Identität ändern.
Invoke-Checked git @('config','user.name',$Owner)
Invoke-Checked git @('config','user.email',"$Owner@users.noreply.github.com")
Invoke-Checked git @('add','--','.github','.gitignore','requirements.txt','feeds.py','tests','state/.gitkeep','README.md','Publish-GitHub.ps1')
Invoke-Checked git @('commit','-m','Initiales Gottesdienst-RSS-Projekt')
Invoke-Checked gh @('repo','create',$FullName,'--public','--source','.','--remote','origin','--push')
Invoke-Checked gh @('api','--method','POST',"repos/$FullName/pages",'-f','build_type=workflow')
# GitHub braucht möglicherweise kurz, bis der neue Workflow registriert ist.
$Started = $false
for ($i=0; $i -lt 6; $i++) {
    & gh workflow run feeds.yml --repo $FullName --ref main
    if ($LASTEXITCODE -eq 0) { $Started = $true; break }
    Start-Sleep -Seconds 5
}
if (-not $Started) { Write-Warning "Workflow bitte unter https://github.com/$FullName/actions manuell starten." }
$Base = "https://$Owner.github.io/$Repository"
Write-Host "Nach erfolgreichem Workflow sind die Feed-Adressen:" -ForegroundColor Green
foreach ($Name in @('mistelfeld','klosterlangheim','vierzehnheiligen')) { Write-Host "$Base/$Name.xml" }
Write-Host "Ausführung ansehen: https://github.com/$FullName/actions"
