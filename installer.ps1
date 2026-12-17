# Installe la veille sur ce PC. Lancer depuis le dossier du depot :
#   powershell -ExecutionPolicy Bypass -File installer.ps1             (installe et verifie, sans lancer la veille)
#   powershell -ExecutionPolicy Bypass -File installer.ps1 -Planifier  (et cree la tache qui la lance toutes les 10 minutes)
# Fichier volontairement sans accents : PowerShell 5.1 lit mal l UTF-8 sans BOM.
param([switch]$Planifier)
$ErrorActionPreference = 'Stop'
$d = $PSScriptRoot
Set-Location $d

function Test-Etape($nom) { if ($LASTEXITCODE -ne 0) { throw "Echec : $nom (code $LASTEXITCODE)" } }

py -3 --version; Test-Etape 'Python 3 introuvable : installer Python 3.10 ou plus depuis python.org, avec le lanceur py'
py -3 -m pip install -r requirements.txt; Test-Etape 'installation de pypdf'
py -3 test_veille.py; Test-Etape 'tests'

# Sans etat, le premier passage republierait la derniere semaine : doublons dans le salon.
if (-not (Test-Path vus.json)) { py -3 veille.py --init; Test-Etape 'initialisation de vus.json' }

$webhook = if (Test-Path webhook.txt) { (Get-Content webhook.txt -Raw).Trim() } else { '' }
if ($webhook -notmatch '^https://(\w+\.)?discord(app)?\.com/api/webhooks/') {
    throw 'webhook.txt manque ou est invalide : y coller l URL du webhook Discord (Parametres du salon > Integrations > Webhooks > Copier l URL). Ne jamais la committer.'
}

$nom = "Veille arr$([char]0xEA)t$([char]0xE9)s Croix Bleues"
if ($Planifier) {
    $action = New-ScheduledTaskAction -Execute "$env:WINDIR\pyw.exe" -Argument '-3 veille.py' -WorkingDirectory $d
    $declencheur = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 10)
    $reglages = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
    Register-ScheduledTask -TaskName $nom -Action $action -Trigger $declencheur -Settings $reglages -Force | Out-Null
    "Tache '$nom' creee : la veille tourne toutes les 10 minutes depuis $d"
    'Une seule veille a la fois : desactiver la tache sur l autre PC, sinon chaque alerte arrive en double.'
} else {
    "Installation OK. Pour lancer la veille sur ce PC : installer.ps1 -Planifier (apres l avoir desactivee sur l autre PC)."
}
