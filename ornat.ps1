# O'zbek Ovoz ni Windows kompyuterga o'rnatish (64-bitli Windows 10 yoki 11). Shu buyruq qayta berilsa, dastur yangilanadi:
#
#   irm https://raw.githubusercontent.com/Johon080/ozbek-ovoz/main/ornat.ps1 | iex
#
# Hammasi bitta papkaga tushadi: C:\Users\<siz>\ozbek-ovoz (boshqa joy: $env:OVOZ_PAPKA). Administrator huquqi kerak emas.
# Kalitlaringiz (.env), audiolaringiz va modellar (data) yangilashda joyida qoladi.
# Matnlar lotin harfida va oddiy tutuq belgisi bilan: eski PowerShell boshqa belgilarni buzib ko'rsatadi.

function Install-OzbekOvoz {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue'                    # shusiz eski PowerShell fayllarni juda sekin yuklaydi
  [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
  $repo = 'Johon080/ozbek-ovoz'
  $uvVersion = '0.11.32'
  $ref = 'main'; if ($env:OVOZ_SHOX) { $ref = $env:OVOZ_SHOX }
  $dir = Join-Path $HOME 'ozbek-ovoz'; if ($env:OVOZ_PAPKA) { $dir = $env:OVOZ_PAPKA }
  $from = "https://codeload.github.com/$repo/zip/refs/heads/$ref"; if ($env:OVOZ_MANBA) { $from = $env:OVOZ_MANBA }
  $bin = Join-Path $dir (Join-Path '.venv' 'Scripts'); $exe = '.exe'
  if ($env:OS -ne 'Windows_NT') { $bin = Join-Path $dir (Join-Path '.venv' 'bin'); $exe = '' }     # faqat sinov uchun
  $python = Join-Path $bin "python$exe"
  function Say($text) { Write-Host ''; Write-Host "> $text" -ForegroundColor Cyan }
  function Run($what, $program, $arguments) { & $program @arguments; if ($LASTEXITCODE -ne 0) { throw $what } }

  $temp = Join-Path ([IO.Path]::GetTempPath()) ('ozbek-ovoz-' + [Guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Path $temp | Out-Null
  try {
    if ((Test-Path $dir) -and (Get-ChildItem $dir -Force | Select-Object -First 1) -and -not (Test-Path (Join-Path $dir 'app/main.py'))) {
      throw "$dir papkasida boshqa fayllar bor. Boshqa joy tanlang: `$env:OVOZ_PAPKA='D:\ovoz' va buyruqni qayta bering."
    }
    Say "O'zbek Ovoz yuklab olinyapti: $dir"
    $zip = Join-Path $temp 'kod.zip'
    Invoke-WebRequest -Uri $from -OutFile $zip -UseBasicParsing
    Expand-Archive -Path $zip -DestinationPath (Join-Path $temp 'kod')
    $code = (Get-ChildItem (Join-Path $temp 'kod') | Select-Object -First 1).FullName
    if (-not ((Test-Path (Join-Path $code 'app/main.py')) -and (Test-Path (Join-Path $code 'yurgiz.py')))) { throw "Yuklab olingan papka to'liq emas. Buyruqni qayta bering." }
    if ((Test-Path $python) -and (Test-Path (Join-Path $dir 'yurgiz.py'))) { & $python (Join-Path $dir 'yurgiz.py') toxta }
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    foreach ($old in 'app', 'static') { $p = Join-Path $dir $old; if (Test-Path $p) { Remove-Item $p -Recurse -Force } }
    Get-ChildItem $code -Force | Copy-Item -Destination $dir -Recurse -Force

    $uv = Join-Path $dir (Join-Path '.uv' "uv$exe")                 # Python va kutubxonalarni o'rnatuvchi, shu papkaning ichida
    if (-not (Test-Path $uv)) {
      Say "Yordamchi dastur (uv) yuklab olinyapti"
      $pack = 'uv-x86_64-pc-windows-msvc.zip'
      if ($exe) {
        Invoke-WebRequest -Uri "https://github.com/astral-sh/uv/releases/download/$uvVersion/$pack" -OutFile (Join-Path $temp $pack) -UseBasicParsing
        Expand-Archive -Path (Join-Path $temp $pack) -DestinationPath (Join-Path $dir '.uv') -Force
      } else { $uv = (Get-Command uv).Source }
    }
    if (-not (Test-Path $python)) {
      Say 'Python 3.12 tayyorlanyapti'
      Run "Python o'rnatilmadi. Internetni tekshirib, buyruqni qayta bering." $uv @('venv', '-q', '--python', '3.12', (Join-Path $dir '.venv'))
    }
    $lock = Join-Path $dir 'requirements-lokal.lock'
    $sum = (Get-FileHash $lock -Algorithm SHA256).Hash
    $mark = Join-Path $dir (Join-Path '.venv' '.lokal')
    if (-not ((Test-Path $mark) -and ((Get-Content $mark -Raw).Trim() -eq $sum))) {
      Say 'Kutubxonalar o''rnatilyapti (taxminan 100 MB)'
      Run "Kutubxonalar o'rnatilmadi. Internetni tekshirib, buyruqni qayta bering." $uv @('pip', 'install', '--python', $python, '--only-binary', ':all:', '-r', $lock)
      Set-Content -Path $mark -Value $sum
    }
    & $python -c 'import onnxruntime'
    if ($LASTEXITCODE -ne 0) { Write-Host "Lokal ovoz uchun Microsoft Visual C++ kutubxonasi kerak: https://aka.ms/vs/17/release/vc_redist.x64.exe ni o'rnatib, dasturni qayta oching." -ForegroundColor Yellow }
    $envFile = Join-Path $dir '.env'
    if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $dir '.env.example') $envFile }

    if ($exe) {
      $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Ozbek Ovoz.lnk'))
      $link.TargetPath = Join-Path $bin 'pythonw.exe'
      $link.Arguments = '"' + (Join-Path $dir 'yurgiz.py') + '"'
      $link.WorkingDirectory = $dir
      $link.IconLocation = Join-Path $dir 'static\belgi.ico'
      $link.Save()
      Say "Ish stolingizda 'Ozbek Ovoz' belgisi paydo bo'ldi: keyingi safar shuni bosing"
    }
    Say 'Dastur ochilyapti'
    $how = 'och'; if ($env:OVOZ_OCHISH) { $how = $env:OVOZ_OCHISH }
    & $python (Join-Path $dir 'yurgiz.py') $how
    Write-Host "To'xtatish: sahifadagi Sozlamalar ichida 'Dasturni to'xtatish'."
  } catch {
    Write-Host ''; Write-Host "Xato: $($_.Exception.Message)" -ForegroundColor Red
  } finally {
    Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
  }
}
Install-OzbekOvoz
