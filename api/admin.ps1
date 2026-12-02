# Jalankan admin.py atau users.py terhadap database Neon, dari folder mana pun.
#   & "$HOME\Documents\fawaz-fly\api\admin.ps1"                          daftar pengajuan
#   & "$HOME\Documents\fawaz-fly\api\admin.ps1" setujui KODE
#   & "$HOME\Documents\fawaz-fly\api\admin.ps1" tolak KODE
#   & "$HOME\Documents\fawaz-fly\api\admin.ps1" akun buat USERNAME admin
#   & "$HOME\Documents\fawaz-fly\api\admin.ps1" akun daftar
# Koneksi diminta saat dijalankan, tidak ditampilkan, tidak disimpan.
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Perintah)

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

$skrip = "admin.py"
$argumen = @($Perintah | Where-Object { $_ })
if ($argumen.Count -gt 0 -and $argumen[0] -eq "akun") {
    $skrip = "users.py"
    $argumen = @($argumen | Select-Object -Skip 1)
}

try {
    $env:FLY_DATABASE_URL = $url
    & $python (Join-Path $PSScriptRoot $skrip) @argumen
}
finally {
    Remove-Item Env:FLY_DATABASE_URL -ErrorAction SilentlyContinue
}
