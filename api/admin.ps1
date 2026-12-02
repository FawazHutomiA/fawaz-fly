# Jalankan admin.py terhadap database Neon, dari folder mana pun.
#   & "$HOME\Documents\fawaz-fly\api\admin.ps1"                  daftar pengajuan
#   & "$HOME\Documents\fawaz-fly\api\admin.ps1" setujui KODE
#   & "$HOME\Documents\fawaz-fly\api\admin.ps1" tolak KODE
# Koneksi diminta saat dijalankan, tidak ditampilkan, tidak disimpan.
param([string]$Perintah, [string]$Kode)

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "Virtual environment tidak ditemukan di $PSScriptRoot. Lihat README.md."
    return
}

& $python -c "import psycopg" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Memasang dependensi dari requirements.txt..."
    & $python -m pip install -r (Join-Path $PSScriptRoot "requirements.txt")
    if ($LASTEXITCODE -ne 0) { return }
}

$rahasia = Read-Host "Tempel koneksi Neon (postgresql://...), lalu Enter" -AsSecureString
$url = [System.Net.NetworkCredential]::new("", $rahasia).Password.Trim().Trim("'", '"')
if ($url -notmatch '^postgres(ql)?://') {
    Write-Error "Koneksi harus diawali postgresql://"
    return
}

$argumen = @($Perintah, $Kode) | Where-Object { $_ }
try {
    $env:FLY_DATABASE_URL = $url
    & $python (Join-Path $PSScriptRoot "admin.py") @argumen
}
finally {
    Remove-Item Env:FLY_DATABASE_URL -ErrorAction SilentlyContinue
}
