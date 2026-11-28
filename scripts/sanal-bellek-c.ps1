#Requires -RunAsAdministrator
# =====================================================================
#  Windows sanal bellegini (pagefile.sys / swapfile.sys) arizali E: diskinden C: diskine tasir.
#  YONETICI PowerShell'de calistir:  C:\mlops-hands\scripts\sanal-bellek-c.ps1
#  Etkisi BILGISAYAR YENIDEN BASLAYINCA gecerli olur. Geri almak icin: -GeriAl (otomatik yonetime doner)
# =====================================================================
param([int]$BoyutMB = 4096, [switch]$GeriAl)
$cs = Get-CimInstance Win32_ComputerSystem
Write-Host ("RAM: {0} GB" -f [math]::Round($cs.TotalPhysicalMemory / 1GB, 1))
Write-Host "Su anki ayar:" ; Get-CimInstance Win32_PageFileSetting | Format-Table Name, InitialSize, MaximumSize -AutoSize
Write-Host ("Otomatik yonetim: {0}" -f $cs.AutomaticManagedPagefile)

if ($GeriAl) {
  Set-CimInstance -InputObject $cs -Property @{ AutomaticManagedPagefile = $true }
  Write-Host "Otomatik yonetime donuldu. Yeniden baslat." -ForegroundColor Green
  exit 0
}

$bosC = [math]::Round((Get-PSDrive C).Free / 1GB, 1)
if ($bosC -lt ($BoyutMB / 1024 + 2)) { throw "C: diskinde yer az ($bosC GB). Once yer ac ya da -BoyutMB 2048 kullan." }

if ($cs.AutomaticManagedPagefile) { Set-CimInstance -InputObject $cs -Property @{ AutomaticManagedPagefile = $false } }
Get-CimInstance Win32_PageFileSetting | ForEach-Object {
  Write-Host "Kaldiriliyor: $($_.Name)" -ForegroundColor Yellow
  Remove-CimInstance -InputObject $_
}
New-CimInstance -ClassName Win32_PageFileSetting -Property @{
  Name = "C:\pagefile.sys"; InitialSize = [uint32]$BoyutMB; MaximumSize = [uint32]$BoyutMB } | Out-Null

Write-Host "`nYeni ayar:" ; Get-CimInstance Win32_PageFileSetting | Format-Table Name, InitialSize, MaximumSize -AutoSize
Write-Host "Tamam. Bilgisayari YENIDEN BASLAT; sonra E:\pagefile.sys ve E:\swapfile.sys kullanilmaz." -ForegroundColor Green
