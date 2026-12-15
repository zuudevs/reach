# Build Reach

[English](BUILD.md) | Bahasa Indonesia

Dokumen ini adalah sumber kebenaran tunggal untuk mengompilasi Reach. [README](README.id.md) hanya memuat versi singkat.

## 1. Prasyarat

| Tool | Versi | Catatan |
|---|---|---|
| Windows | 10 atau 11 | Reach hanya untuk Windows. |
| CMake | 4.4.4 | Minimum yang diminta `CMakeLists.txt`. |
| Ninja | 1.13.2 | Generator yang dipakai semua preset. |
| Clang | 23.1.3 | Target `x86_64-pc-windows-msvc` dan `i686-pc-windows-msvc`. |
| Python | 3.12 | Skrip build serta tooling lint dan laporan. |
| vcpkg | 2026.10.16 | Manajer dependensi; harus di-*bootstrap*. |
| Git | versi mutakhir | Clone dan worktree. |

### Memasang vcpkg

```powershell
git clone https://github.com/microsoft/vcpkg.git C:\vcpkg
C:\vcpkg\bootstrap-vcpkg.bat
$env:VCPKG_ROOT = "C:\vcpkg"
```

`VCPKG_ROOT` wajib ada: seluruh preset mengarahkan CMake ke `$env{VCPKG_ROOT}/scripts/buildsystems/vcpkg.cmake`. Atur untuk sesi berjalan dengan perintah di atas, atau permanen dengan:

```powershell
[Environment]::SetEnvironmentVariable("VCPKG_ROOT", "C:\vcpkg", "User")
```

### Paket Python

```powershell
python -m pip install -r requirements.txt
```

Untuk kompilasi, Python saja sudah cukup; `requirements.txt` menambahkan paket yang dipakai tooling lint dan pelaporan.

## 2. Mengambil source

```powershell
git clone https://github.com/zuudevs/reach.git
cd reach
```

Repository ini tidak memakai git submodule.

## 3. Dependensi

Dideklarasikan di `vcpkg.json` dan dipasang otomatis oleh vcpkg dalam manifest mode:

| Paket | Dipakai untuk |
|---|---|
| sdl3 | Jendela, renderer, event |
| sdl3-ttf | Render teks |
| sdl3-image | Dekode SVG dan gambar |
| gtest | Unit test |
| benchmark | Harness Google Benchmark untuk pengukuran container layout |

Tidak ada versi yang di-*pin* di `vcpkg.json`, jadi vcpkg memakai baseline terkini tiap port untuk triplet yang dipilih.

## 4. Preset

Semua preset ada di `CMakePresets.json` dan memakai generator Ninja. Output build masuk ke `build/<preset>`, output install ke `dist/<preset>`.

| Preset | Arsitektur | Build type | Tambahan | Dipakai untuk |
|---|---|---|---|---|
| `reach-debug-x86` | x86 | Debug | – | Pengembangan di 32-bit |
| `reach-debug-x64` | x64 | Debug | – | Pengembangan di 64-bit |
| `reach-release-x86` | x86 | Release | – | Build 32-bit teroptimasi |
| `reach-release-x64` | x64 | Release | – | Build 64-bit teroptimasi |
| `reach-relwithdebinfo-x86` | x86 | RelWithDebInfo | – | Build teroptimasi dengan debug symbol |
| `reach-relwithdebinfo-x64` | x64 | RelWithDebInfo | – | Build teroptimasi dengan debug symbol |
| `reach-coverage-x86` | x86 | Debug | `ENABLE_COVERAGE=ON` | Pengukuran coverage; kontrak hanya menerima x64 |
| `reach-coverage-x64` | x64 | Debug | `ENABLE_COVERAGE=ON` | Pengukuran coverage dengan preset yang diterima kontrak |
| `reach-sanitize-x64` | x64 | RelWithDebInfo | `ENABLE_SANITIZERS=ON` | Uji kebenaran dengan ASan/UBSan |
| `reach-benchmark-x64` | x64 | Release | `REACH_BUILD_BENCHMARKS=ON` | Pengukuran benchmark container layout |

## 5. Configure, build, test

```powershell
cmake --preset reach-release-x64
cmake --build --preset reach-release-x64
ctest --test-dir build/reach-release-x64 --output-on-failure
```

Repository ini juga menyediakan target laporan dan lint:

```powershell
cmake --build --preset reach-debug-x64 --target unit-test-report
cmake --build --preset reach-release-x64 --target integration-test-report
cmake --build --preset reach-sanitize-x64 --target sanitizer-test-report
cmake --build --preset reach-benchmark-x64 --target benchmark-test-report
cmake --build --preset reach-debug-x64 --target format_check
cmake --build --preset reach-debug-x64 --target tidy
cmake --build --preset reach-debug-x64 --target lint
```

Target `lint` membutuhkan paket Python dari `requirements.txt`.

## 6. Opsi CMake

| Opsi | Default | Arti |
|---|---|---|
| `ENABLE_COVERAGE` | `OFF` | Instrumentasi dan laporan coverage berbasis source LLVM |
| `ENABLE_SANITIZERS` | `OFF` | AddressSanitizer dan UndefinedBehaviorSanitizer |
| `REACH_BUILD_BENCHMARKS` | `OFF` | Build executable pengukuran Google Benchmark |

Ketiganya didefinisikan di `cmake/modules/Options.cmake`. Preset sudah menyetelnya; Anda juga bisa menyetel langsung, misalnya `cmake --preset reach-debug-x64 -DENABLE_SANITIZERS=ON`.

## 7. Install dan menjalankan

```powershell
cmake --install build/reach-release-x64
```

Hasilnya:

```
dist/reach-release-x64/
  bin/     reach.exe dan DLL runtime SDL3
  assets/  fonts/*.ttf dan images/materials.svg
```

Reach menyalin pustaka runtime setiap executable di sebelahnya setelah proses link. Penyalinan diulang karena perangkat lunak anti-virus dan indeks pencarian Windows dapat menahan lock sementara pada berkas yang baru ditulis.

Reach mencari `../assets/...` relatif terhadap working directory saat itu, jadi jalankan dari `bin`:

```powershell
cd dist\reach-release-x64\bin
.\reach.exe
```

Hasil rekaman ditulis ke `recordings\reach_bt_<YYYYMMDD_HHMMSS>.wav` di dalam working directory.

## 8. Coverage secara lokal

```powershell
git config core.autocrlf true             # checksum dataset dihitung dari checkout CRLF
cmake --preset reach-coverage-x64
cmake --build --preset reach-coverage-x64 --target coverage-test-report
```

`git config core.autocrlf true` hanya berlaku untuk repository ini, termasuk setiap worktree yang dibuat darinya. Gunakan `git config --global core.autocrlf true` untuk menerapkannya ke semua repository di mesin. CI menetapkan nilai yang sama sebelum checkout kandidat dan baseline.

Laporan ditulis ke `dist/reach-coverage-x64/coverage/` (laporan JSON, data LCOV, JUnit XML, berkas `.profraw` mentah).

Untuk meniru perbandingan baseline same-job yang ditegakkan CI, checkout commit baseline yang tercatat ke worktree terpisah di luar repository lalu bandingkan dengan kandidat. Commit tersebut adalah nilai `comparison.baseline_ref` di kontrak pengukuran:

```powershell
$baseline = "C:\path\to\reach-coverage-baseline"
$baselineCommit = (Get-Content specs/v1/contracts/coverage-foundation.json -Raw | ConvertFrom-Json).comparison.baseline_ref
git worktree add $baseline $baselineCommit
cmake --preset reach-coverage-x64 -S $baseline -B "$baseline/build/reach-coverage-x64"
cmake --build "$baseline/build/reach-coverage-x64" --target coverage-test-report
python lint/compare_coverage_reports.py --contract specs/v1/contracts/coverage-foundation.json --baseline-report "$baseline/dist/reach-coverage-x64/coverage/coverage-report.json" --candidate-report dist/reach-coverage-x64/coverage/coverage-report.json --output dist/reach-coverage-x64/coverage/coverage-comparison.json --schema specs/v1/coverage-comparison.schema.json
```

Pengukuran coverage pada v1 hanya untuk x64: `reach-coverage-x86` bukan preset yang diterima kontrak pengukuran. Gate-nya dijelaskan di [docs/CI.md](docs/CI.id.md).

## 9. Benchmark secara lokal

```powershell
cmake --preset reach-benchmark-x64
cmake --build --preset reach-benchmark-x64 --target benchmark-test-report
```

Preset `reach-benchmark-x64` adalah build Release x64 dengan `REACH_BUILD_BENCHMARKS=ON`. Executable benchmark dan aplikasi yang dikirim dikompilasi oleh modul CMake yang sama, `cmake/modules/HandleReleaseFlags.cmake`, sehingga keduanya memakai flag optimasi, arsitektur, dan linker yang identik.

Kontrak pengukurannya adalah `specs/v1/contracts/container-layout.json`. Laporan ditulis ke `dist/reach-benchmark-x64/benchmark/` dan berisi output mentah Google Benchmark, laporan benchmark yang sudah divalidasi terhadap schema, serta telemetry host mesin build. Semua benchmark berjalan single-threaded dan diukur pada minimal 10 repetisi setelah warm-up minimal 0,5 detik.

Perintah lokal itu merekam pengukuran kandidat. Gate numerik berjalan di CI, tempat baseline yang tercatat diukur ulang dalam job yang sama dan di runner yang sama, lalu keduanya dibandingkan. Untuk mereproduksi perbandingan itu secara lokal, ukur checkout baseline di samping kandidat lalu jalankan skrip perbandingan:

```powershell
python lint/compare_benchmark_reports.py `
  --contract specs/v1/contracts/container-layout.json `
  --baseline-report baseline/dist/reach-benchmark-x64/benchmark/benchmark-report.json `
  --candidate-report dist/reach-benchmark-x64/benchmark/benchmark-report.json `
  --output dist/reach-benchmark-x64/benchmark/benchmark-comparison.json `
  --schema specs/v1/benchmark-comparison.schema.json
```

Telemetry mencatat nama dan versi sistem operasi, model CPU dan jumlah core logis, arsitektur mesin, nama akun sistem operasi, serta nama author Git yang terkonfigurasi di mesin build. Lihat [PRIVACY.md](PRIVACY.md) untuk penjelasan penanganan data tersebut.

## 10. Pemecahan masalah

| Gejala | Perbaikan |
|---|---|
| `Could not find toolchain file ... vcpkg.cmake` | `VCPKG_ROOT` belum disetel atau menunjuk folder yang salah. Setel ulang lalu configure lagi. |
| vcpkg gagal memasang dependensi | Bootstrap vcpkg dengan `bootstrap-vcpkg.bat` dan periksa akses jaringan; vcpkg membangun port yang belum ada dari source. |
| `reach.exe` tidak menemukan `../assets/images/materials.svg` | Jalankan aplikasi dari `dist/<preset>/bin`, bukan dari folder build. |
| `SDL3.dll` hilang | Pakai tree hasil install di `dist/<preset>/bin`, yang sudah berisi DLL runtime. |
| Build gagal saat menyalin DLL runtime | Penyalinan diulang sepuluh kali. Hapus `build/<preset>` lalu build lagi bila lock tidak hilang. |
| Cache CMake basi setelah toolchain berubah | Hapus `build/<preset>` lalu configure lagi. |
