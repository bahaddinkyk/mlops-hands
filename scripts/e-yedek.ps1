# =====================================================================
#  Arizali E: diskindeki kisisel klasorlerini guvenli bir yere yedekler.
#  1) Rapor (hicbir sey kopyalamaz):   .\scripts\e-yedek.ps1
#  2) Yedekle:                         .\scripts\e-yedek.ps1 -Kopyala
#     Baska hedef:                     .\scripts\e-yedek.ps1 -Kopyala -Hedef "$env:USERPROFILE\OneDrive\E_YEDEK"
#     Sadece secilenler:               .\scripts\e-yedek.ps1 -Kopyala -Klasorler "Notlarim","AjanSirketi"
#  E: diskinden SADECE OKUR, hicbir seyi silmez. Bozuk dosyada takilmaz (1 deneme), gunluk tutar.
# =====================================================================
param(
  [switch]$Kopyala,
  [string]$Hedef = "C:\E_YEDEK",
  [string[]]$Klasorler = @(),
  [int]$PayGB = 3
)
$ErrorActionPreference = "Continue"

# Sistem, oyun ve yeniden indirilebilen klasorler (yedeklenmez)
$atla = @('$Recycle.Bin','$SysReset','$WINDOWS.~BT','$Windows.~WS','Config.Msi','Documents and Settings',
  'MSOCache','PerfLogs','Program Files','Program Files (x86)','ProgramData','Programs','Recovery',
  'System Volume Information','Users','Windows','WindowsApps','WpSystem','XboxGames','SteamLibrary',
  'gta','PUBG','Games','Delta Force','DockerWSL','npm-cache','msdownld.tmp','Intel','BlueStacks X',
  'BlueStacks_nxt','orcmustdie','legacygame','lienage2classic','NTTGame','Schoolboy.Runaway.v0.500',
  'Playnite','tocakitchen2','Biped 2','MagicPlusMini','ps3','CrystalDiskInfo','mlops-hands','acroldr')

if (-not (Test-Path "E:\")) { throw "E: diski su an gorunmuyor (baglanti koptu olabilir). USB kablosunu kontrol et." }

Write-Host "`nE: klasorleri olculuyor (yalnizca okuma)...`n" -ForegroundColor Cyan
$satirlar = Get-ChildItem "E:\" -Directory -Force -ErrorAction SilentlyContinue |
  Where-Object { $atla -notcontains $_.Name } | ForEach-Object {
    $m = Get-ChildItem $_.FullName -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum
    [pscustomobject]@{ Klasor = $_.Name; Dosya = $m.Count; GB = [math]::Round(($m.Sum / 1GB), 2) }
  } | Sort-Object GB -Descending
$satirlar | Format-Table -AutoSize
$kokDosyalar = Get-ChildItem "E:\" -File -Force -ErrorAction SilentlyContinue |
  Where-Object { $_.Extension -match '\.(jpg|jpeg|png|psd|eps|pdf|zip|mp4|docx?|xlsx?|pptx?)$' }
$kokGB = [math]::Round((($kokDosyalar | Measure-Object Length -Sum).Sum / 1GB), 2)
Write-Host ("E:\ kokundeki belge/resim/arsiv dosyalari: {0} adet, {1} GB" -f $kokDosyalar.Count, $kokGB)
Write-Host ("Atlanan (sistem/oyun/yeniden indirilebilir): " + ($atla -join ", ")) -ForegroundColor DarkGray

if ($Klasorler.Count -gt 0) { $secim = $satirlar | Where-Object { $Klasorler -contains $_.Klasor } }
else { $secim = $satirlar }
$toplam = [math]::Round((($secim | Measure-Object GB -Sum).Sum + $kokGB), 2)

$hedefSurucu = (Split-Path $Hedef -Qualifier).TrimEnd(":")
$bos = [math]::Round((Get-PSDrive $hedefSurucu).Free / 1GB, 1)
Write-Host ("`nYedeklenecek toplam: {0} GB   Hedef: {1}  ({2}: {3} GB bos, {4} GB pay birakilir)" -f $toplam, $Hedef, $hedefSurucu, $bos, $PayGB) -ForegroundColor Yellow

if (-not $Kopyala) {
  Write-Host "`nBu sadece rapordu. Yedeklemek icin: .\scripts\e-yedek.ps1 -Kopyala" -ForegroundColor Cyan
  Write-Host "Hepsi sigmiyorsa en onemlileri sec: -Klasorler 'Notlarim','AjanSirketi',..." -ForegroundColor Cyan
  exit 0
}
if ($toplam -gt ($bos - $PayGB)) {
  Write-Host "Yer yetmiyor. -Klasorler ile daha az klasor sec ya da baska -Hedef ver (OneDrive, harici disk)." -ForegroundColor Red
  exit 1
}

New-Item -ItemType Directory -Force -Path $Hedef | Out-Null
$log = Join-Path $Hedef "yedek-gunlugu.txt"
foreach ($k in $secim) {
  Write-Host "Kopyalaniyor: $($k.Klasor) ($($k.GB) GB)" -ForegroundColor Cyan
  robocopy (Join-Path "E:\" $k.Klasor) (Join-Path $Hedef $k.Klasor) /E /R:1 /W:1 /XJ /NP /NFL /NDL /LOG+:$log | Out-Null
  if ($LASTEXITCODE -ge 8) { Write-Host "  ! Bazi dosyalar okunamadi (bozuk sektor olabilir) - gunluge bak" -ForegroundColor Yellow }
}
if ($kokDosyalar.Count -gt 0) {
  $kokHedef = Join-Path $Hedef "_E_koku"
  New-Item -ItemType Directory -Force -Path $kokHedef | Out-Null
  foreach ($f in $kokDosyalar) { Copy-Item $f.FullName $kokHedef -ErrorAction SilentlyContinue }
}
$hatali = (Select-String -Path $log -Pattern "ERROR|HATA" -ErrorAction SilentlyContinue).Count
Write-Host ""
Write-Host "YEDEK TAMAM: $Hedef" -ForegroundColor Green
Write-Host "  Okunamayan dosya kaydi: $hatali  (ayrinti: $log)"
Write-Host "  Son adim: bu klasoru buluta da yukle (OneDrive/Google Drive) - tek kopya yine risklidir."
