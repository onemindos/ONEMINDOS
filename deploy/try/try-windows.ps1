# SPDX-License-Identifier: Apache-2.0
<#
.SYNOPSIS
  Try OneMind OS on Windows: download the trial VM, check it, import it into VirtualBox or Hyper-V.

.DESCRIPTION
  One PowerShell line (from a normal PowerShell window; Hyper-V needs "Run as administrator"):

    irm https://github.com/onemindos/ONEMINDOS/releases/latest/download/try-windows.ps1 -OutFile try-windows.ps1; .\try-windows.ps1

  Read the file before you run it. What it does, in order (nothing is sent anywhere, no account, no telemetry):
    1. finds VirtualBox (preferred, OVA) or Hyper-V (VHDX). If neither is there it ASKS before running
       `winget install Oracle.VirtualBox` (y/N, default no) and never installs silently;
    2. downloads SHA256SUMS-trial and the OVA or VHDX it names, over HTTPS, into %USERPROFILE%\OneMind-Trial;
    3. checks the SHA-256 and stops (deleting the file) if it differs;
    4. imports the VM (4 GB RAM, 2 cores, UEFI) and starts it, then prints the next steps.
  Development images with throwaway keys. The checksum list comes from the same place as the file, so it proves the
  download is whole, not who made it.

.PARAMETER BaseUrl
  Where the files live. Default: GitHub Releases of onemindos/ONEMINDOS ("latest"). Env: ONEMIND_TRY_BASE_URL.
.PARAMETER Dir
  Download folder. Default: %USERPROFILE%\OneMind-Trial. Env: ONEMIND_TRY_DIR.
.PARAMETER DryRun
  Print what would be installed, imported or started, and do nothing of the kind. Env: ONEMIND_TRY_DRY_RUN=1.
.PARAMETER Yes
  Answer yes to the VirtualBox install question (for scripts; the default is to ask). Env: ONEMIND_TRY_YES=1.
.PARAMETER Bridged
  VirtualBox only: put the VM on your home network (bridged), so your phone can pair with it. Default is NAT with
  port 8080 forwarded to this PC.
#>
[CmdletBinding()]
param(
  [string]$BaseUrl = $(if ($env:ONEMIND_TRY_BASE_URL) { $env:ONEMIND_TRY_BASE_URL } else { 'https://github.com/onemindos/ONEMINDOS/releases/latest/download' }),
  [string]$Dir = $(if ($env:ONEMIND_TRY_DIR) { $env:ONEMIND_TRY_DIR } else { Join-Path $env:USERPROFILE 'OneMind-Trial' }),
  [switch]$DryRun = ($env:ONEMIND_TRY_DRY_RUN -eq '1'),
  [switch]$Yes = ($env:ONEMIND_TRY_YES -eq '1'),
  [switch]$Bridged
)
$ErrorActionPreference = 'Stop'
$Sums = 'SHA256SUMS-trial'
$VmName = 'OneMind-Trial'

function Fail([string]$Message) { Write-Error "try-windows.ps1: $Message"; exit 1 }
function Ask([string]$Question) {
  if ($Yes) { return $true }
  if (-not [Environment]::UserInteractive) { return $false }
  $answer = Read-Host "$Question [y/N]"
  return ($answer -match '^(y|yes)$')
}
function Run([string]$Exe, [string[]]$Arguments) {
  if ($DryRun) { Write-Host "[dry run] $Exe $($Arguments -join ' ')"; return }
  & $Exe @Arguments
  if ($LASTEXITCODE -ne 0) { Fail "$Exe failed (exit $LASTEXITCODE)" }
}

if (-not $BaseUrl.StartsWith('https://')) { Fail "BaseUrl must start with https:// (got: $BaseUrl)" }
if ($env:OS -ne 'Windows_NT') { Fail 'this script is for Windows. On a Mac use try.sh, on Linux try-linux.sh.' }
$arch = $env:PROCESSOR_ARCHITECTURE
if ($arch -ne 'AMD64') { Fail "this PC is $arch. The Windows trial VM is x86_64; on Windows on ARM use UTM or another x86_64 emulator at your own risk." }

# 1. a hypervisor
$vbox = $null
foreach ($candidate in @((Join-Path $env:ProgramFiles 'Oracle\VirtualBox\VBoxManage.exe'), 'VBoxManage')) {
  $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
  if ($cmd) { $vbox = $cmd.Source; break }
}
$hyperv = [bool](Get-Command New-VM -ErrorAction SilentlyContinue)
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$mode = $null
if ($vbox) { $mode = 'virtualbox' }
elseif ($hyperv) {
  if (-not $isAdmin -and -not $DryRun) { Fail 'Hyper-V needs an administrator. Open PowerShell with "Run as administrator" and run this again.' }
  $mode = 'hyperv'
}
else {
  Write-Host 'No VirtualBox or Hyper-V found.'
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Fail 'install VirtualBox from https://www.virtualbox.org/ and run this again.' }
  if ($DryRun) { Write-Host '[dry run] would ask, then run: winget install --id Oracle.VirtualBox -e'; $mode = 'virtualbox' }
  elseif (Ask 'Install VirtualBox now with winget (winget install --id Oracle.VirtualBox)?') {
    & winget install --id Oracle.VirtualBox -e
    if ($LASTEXITCODE -ne 0) { Fail 'winget could not install VirtualBox.' }
    $vbox = Join-Path $env:ProgramFiles 'Oracle\VirtualBox\VBoxManage.exe'
    if (-not (Test-Path $vbox)) { Fail 'VirtualBox was installed but VBoxManage was not found; open a new PowerShell window and run this again.' }
    $mode = 'virtualbox'
  }
  else { Fail 'not installing VirtualBox. Install it yourself (https://www.virtualbox.org/) and run this again.' }
}
if (-not $vbox) { $vbox = 'VBoxManage' }
$pattern = if ($mode -eq 'virtualbox') { '\.ova$' } else { '\.vhdx$' }

# 2. download the checksum list, then the file it names
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
Write-Host "Downloading $Sums from $BaseUrl ..."
Invoke-WebRequest -Uri "$BaseUrl/$Sums" -OutFile (Join-Path $Dir $Sums) -UseBasicParsing
$line = Get-Content (Join-Path $Dir $Sums) | Where-Object { $_ -match "^[0-9a-f]{64}  [A-Za-z0-9._-]*x86_64[A-Za-z0-9._-]*$pattern" } | Select-Object -First 1
if (-not $line) { Fail "$Sums lists no x86_64 file matching $pattern. Nothing was imported." }
$want = $line.Substring(0, 64)
$file = $line.Substring(66)
$path = Join-Path $Dir $file
Write-Host "Downloading $file (a few GB) ..."
Invoke-WebRequest -Uri "$BaseUrl/$file" -OutFile $path -UseBasicParsing

# 3. verify
$got = (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower()
if ($got -ne $want) {
  Remove-Item -Force $path
  Fail "checksum mismatch for $file (wanted $want, got $got). The file was deleted and nothing was imported."
}
Write-Host "Checksum OK: $want"

# 4. import and start
if ($mode -eq 'virtualbox') {
  Run $vbox @('import', $path, '--vsys', '0', '--vmname', $VmName, '--cpus', '2', '--memory', '4096')
  Run $vbox @('modifyvm', $VmName, '--firmware', 'efi')
  if ($Bridged) {
    $adapter = $null
    if (-not $DryRun) {
      $adapter = (& $vbox list bridgedifs | Where-Object { $_ -match '^Name:\s+(.+)$' } | Select-Object -First 1) -replace '^Name:\s+', ''
    }
    if ($adapter) { Run $vbox @('modifyvm', $VmName, '--nic1', 'bridged', '--bridgeadapter1', $adapter) }
    elseif ($DryRun) { Run $vbox @('modifyvm', $VmName, '--nic1', 'bridged', '--bridgeadapter1', '<first network adapter>') }
    else { Write-Warning 'no network adapter found for bridging; staying on NAT.' }
  } else {
    Run $vbox @('modifyvm', $VmName, '--natpf1', 'onemind-setup,tcp,127.0.0.1,8080,,8080')
  }
  Run $vbox @('startvm', $VmName)
} else {
  $vhd = Join-Path $Dir $file
  if ($DryRun) {
    Write-Host "[dry run] New-VM -Name $VmName -Generation 2 -MemoryStartupBytes 4GB -VHDPath $vhd -SwitchName 'Default Switch'"
    Write-Host "[dry run] Set-VMProcessor -VMName $VmName -Count 2; Set-VMFirmware -VMName $VmName -EnableSecureBoot Off; Start-VM -Name $VmName"
  } else {
    New-VM -Name $VmName -Generation 2 -MemoryStartupBytes 4GB -VHDPath $vhd -SwitchName 'Default Switch' | Out-Null
    Set-VMProcessor -VMName $VmName -Count 2
    Set-VMFirmware -VMName $VmName -EnableSecureBoot Off   # the development image is not signed for Microsoft's Secure Boot keys
    Start-VM -Name $VmName
  }
}

$setup = if ($mode -eq 'virtualbox' -and -not $Bridged) { 'http://127.0.0.1:8080/' } else { 'http://onemind.local:8080/ (or the address shown on the VM screen)' }
@"

Next steps
  1. The VM boots in a minute or two ($mode, 4 GB RAM, 2 cores).
  2. When its screen shows the OneMind setup address, open it in your browser: $setup
  3. Follow the setup. This is the real OS: empty on purpose, no demo data. The "Trial box" label stays on screen.
  4. Start over: Settings > Factory reset (a trial box with no passkey yet only needs the confirmation phrase).
  5. Remove everything: delete the VM "$VmName" in VirtualBox or Hyper-V Manager, and the folder $Dir.
Needs: 8 GB RAM or more on this PC, about 45 GB free disk, virtualization turned on in the BIOS/UEFI.
"@ | Write-Host
