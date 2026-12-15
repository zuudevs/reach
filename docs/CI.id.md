# Continuous integration

[English](CI.md) | Bahasa Indonesia

Reach menjalankan setiap *push* dan *pull request* ke `main` melalui workflow di [`.github/workflows/ci.yml`](../.github/workflows/ci.yml). Setiap job adalah gate tersendiri: job yang merah memblokir *merge*, jadi job-job sengaja dipisah-pisah.

## Ringkasan job

| Job | Apa yang dikerjakan | Gagal bila |
|---|---|---|
| `format` | Menjalankan `clang-format --dry-run --Werror` pada setiap `.cpp` dan `.hpp` di `app/` dan `tests/` | Ada berkas yang formatnya berbeda |
| `lint` | Menjalankan pemeriksaan repository berbasis Python: konsistensi versi, batas struktur, validasi skema dan kontrak, tautan dokumentasi, kebijakan artifact | Aturan versi, struktur, skema, kontrak, tautan, atau artifact dilanggar |
| `tidy` | Menjalankan `clang-tidy` lewat target CMake `tidy` pada `reach-debug-x64` | Backlog analisis statik bertambah |
| `unit-test` | Membangun dan menjalankan unit test pada empat preset (`reach-debug-x86`, `reach-debug-x64`, `reach-release-x86`, `reach-release-x64`) | Ada unit test yang gagal |
| `integration-test` | Memasang aplikasi ke `dist/<preset>` lalu menjalankan smoke test yang memvalidasi executable, DLL runtime, dan aset yang ikut dikirim | Tree hasil install tidak valid |
| `sanitizer-test` | Menjalankan seluruh suite pada `reach-sanitize-x64` dengan AddressSanitizer dan UndefinedBehaviorSanitizer | Muncul temuan sanitizer |
| `coverage-test` | Mengukur coverage baseline dan kandidat dalam job yang sama lalu membandingkannya | Kandidat turun melebihi toleransi kontrak |
| `benchmark-test` | Mengukur baseline dan kandidat dalam job yang sama lalu membandingkannya | Laporan benchmark hilang atau salah bentuk, atau kandidat regresi melewati ambang kontrak |
| `upload-artifacts-to-gdrive` | Mengunggah laporan test, sanitizer, coverage, dan benchmark ke Google Drive | Upload gagal |
| `build` | Mengompilasi enam preset (`debug`, `relwithdebinfo`, `release` × `x86`, `x64`) | Ada preset yang gagal dikompilasi |

Job `upload-artifacts-to-gdrive` berjalan setelah lima job test dan dilewati dengan *warning* bila secret Google Drive belum dikonfigurasi.

## Pemeriksaan lint repository

Job `lint` menjalankan skrip berikut dari `lint/`:

| Perintah | Yang diperiksa |
|---|---|
| `python lint/check_version.py --root .` | Versi project CMake dan `vcpkg.json` sama |
| `python lint/check_structure.py --root .` | Batas kepemilikan direktori terjaga dan tidak ada artifact hasil build atau binary yang ter-*track* |
| `python lint/validate_artifacts.py --schema specs/v1/test.schema.json` | Laporan test cocok dengan skema laporan test v1 |
| `python lint/validate_test_contract.py --contract specs/v1/contracts/test-foundation.json` | Kontrak test valid |
| `python lint/validate_artifacts.py --schema specs/v1/coverage.schema.json` | Laporan coverage cocok dengan skema laporan coverage v1 |
| `python lint/validate_coverage_contract.py --contract specs/v1/contracts/coverage-foundation.json` | Kontrak coverage valid |
| `python lint/validate_artifacts.py --schema specs/v1/coverage-comparison.schema.json` | Hasil perbandingan coverage cocok dengan skema perbandingan v1 |
| `python lint/validate_artifacts.py --schema specs/v1/benchmark.schema.json` | Laporan benchmark cocok dengan skema laporan benchmark v1 |
| `python lint/validate_artifacts.py --schema specs/v1/benchmark-comparison.schema.json` | Hasil perbandingan benchmark cocok dengan skema perbandingan v1 |
| `python lint/validate_artifacts.py --schema specs/v1/host-telemetry.schema.json` | Telemetry host cocok dengan skema telemetry v1 |
| `python lint/validate_benchmark_contract.py --contract specs/v1/contracts/container-layout.json` | Kontrak pengukuran benchmark valid |
| `python lint/check_links.py --root .` | Setiap tautan relatif pada dokumentasi Markdown yang ter-*track* menunjuk berkas yang ada |
| `python lint/check_artifacts.py --root .` | Folder output hanya berisi berkas yang diizinkan oleh kebijakan artifact |

Pemeriksaan agregat yang sama tersedia secara lokal lewat target CMake `lint`; lihat [BUILD.md](../BUILD.id.md).

## Gate coverage

Job coverage adalah **gate regresi**, bukan target untuk menaikkan angka. Job ini mengukur dua tree di job dan runner yang sama:

- **baseline**, commit yang tercatat pada `comparison.baseline_ref` di kontrak pengukuran, yang di-*checkout* ke `baseline/`;
- **kandidat**, commit yang sedang diuji.

Workflow membaca referensi baseline dari kontrak, bukan menuliskannya secara langsung, dan gagal bila commit tersebut belum ada di `main`, sehingga baseline yang tercatat hanya boleh menjadi leluhur dari perubahan yang diuji. Kedua tree di-*checkout* dengan `core.autocrlf=true` agar checksum dataset tetap stabil di berbagai mesin, lalu memakai preset `reach-coverage-x64` dengan Clang 23.1.x dan *source scope* yang sama:

```bash
python lint/compare_coverage_reports.py \
  --contract specs/v1/contracts/coverage-foundation.json \
  --baseline-report baseline/dist/reach-coverage-x64/coverage/coverage-report.json \
  --candidate-report dist/reach-coverage-x64/coverage/coverage-report.json \
  --output dist/reach-coverage-x64/coverage/coverage-comparison.json \
  --schema specs/v1/coverage-comparison.schema.json
```

Kontrak di [`specs/v1/contracts/coverage-foundation.json`](../specs/v1/contracts/coverage-foundation.json) menetapkan apa yang diterima gate:

| Aturan | Nilai |
|---|---|
| Metrik | Line coverage, dalam persen |
| Toleransi | 0.01 percentage point |
| Minimum absolut | line 8.864932%, function 11.854407%, region 9.434444% |
| Baseline tercatat | line 8.874932%, function 11.864407%, region 9.444444% |
| Batas sekunder | Coverage function dan region tidak boleh turun melebihi toleransi, seluruh unit test harus lulus, tidak boleh ada binary di folder output coverage |

Hasil perbandingan mencatat kedua sisi pengukuran: metrik baseline yang tercatat dan yang diukur ulang, metrik kandidat, preset, arsitektur, dan compiler tiap laporan, delta terhadap baseline tercatat maupun baseline yang diukur ulang, serta satu entri per pemeriksaan beserta alasan setiap kegagalan.

Mencatat ulang baseline menuntut pembaruan kontrak yang eksplisit, yaitu mengubah commit baseline, checksum, metrik, dan minimum sekaligus.

Untuk meniru gate ini secara lokal, ikuti bagian coverage di [BUILD.md](../BUILD.id.md).

> Pengukuran coverage pada v1 hanya untuk x64: `reach-coverage-x86` bukan preset yang diterima kontrak pengukuran.

## Gate benchmark

Job benchmark mengukur **container layout** dari tree widget aplikasi. Aplikasi menata ulang seluruh container akar pada setiap *tick* timer rekaman dan pada setiap perubahan ukuran jendela, sehingga aritmetika container berada di jalur interaktif.

Job ini berjalan dalam mode `enforced`: ia mengukur kandidat **dan** mengukur ulang baseline yang tercatat dalam job yang sama dan di runner yang sama, lalu keduanya dibandingkan. Kandidat yang terukur lebih lambat menggagalkan job.

Pengukuran memakai preset `reach-benchmark-x64`, yaitu build Release x64 dengan `REACH_BUILD_BENCHMARKS=ON`. Executable benchmark dan aplikasi yang dikirim dikompilasi oleh modul CMake yang sama, `cmake/modules/HandleReleaseFlags.cmake`, sehingga keduanya memakai flag optimasi, arsitektur, dan linker yang identik. Benchmark mengompilasi header produksi di `app/include` dan source produksi di `app/src` yang menentukan tree widget, lalu mengukurnya dengan Google Benchmark:

| Aturan | Nilai |
|---|---|
| Metrik | `real_time`, dalam nanodetik, makin kecil makin baik |
| Benchmark | `BM_ContainerLayout/threads:1`, `BM_ContainerMeasure/threads:1` |
| Protokol | Warm-up minimal 0,5 detik, minimal 10 repetisi terukur masing-masing minimal 0,5 detik |
| Paralelisme | Single-threaded; laporan mencatat `threads: 1` |
| Dataset | SHA-256 atas path relatif repository dan byte tiap file source dalam scope |
| Anchor | Baseline yang diukur ulang dalam job yang sama dan di runner yang sama |
| Toleransi relatif | 2 persen |
| Noise band | 2 × CV, dinyatakan sebagai deviasi standar terbesar antara kandidat dan baseline same-job |
| Aturan gagal | Regresi hanya gagal bila melebihi **kedua** toleransi relatif dan noise band |
| Inconclusive | Delta di dalam salah satu ambang bersifat inconclusive, bukan kegagalan |

Kontrak di [`specs/v1/contracts/container-layout.json`](../specs/v1/contracts/container-layout.json) menetapkan apa yang diterima gate. `baseline.commit` mengunci commit merge yang membangun baseline, dan kontrak mencatat checksum dataset serta metrik baseline yang terukur pada commit itu. CI membaca `comparison.baseline_ref` dari kontrak, bukan menulis commit-nya secara hard-coded di workflow, memastikan commit itu sudah ada di `main`, lalu checkout di samping kandidat. Baseline yang diukur ulang harus menghasilkan checksum dataset yang sama dengan yang tercatat, sehingga baseline tree yang berubah menggagalkan job, bukan diam-diam memindahkan target.

Kandidat dibandingkan dengan baseline yang diukur ulang dalam job yang sama dan di runner yang sama, sehingga delta mencerminkan perubahan kode, bukan perubahan mesin. Metrik tercatat milik mesin yang mengukurnya, sehingga selisih antara baseline yang diukur ulang dan metrik tercatat dilaporkan di hasil perbandingan sebagai `baseline_drift`, bukan menggagalkan gate. Selisih itu ditinjau saat baseline direkam ulang.

Setiap laporan benchmark memuat telemetry host mesin build. Lihat [kebijakan privasi](../PRIVACY.md) untuk field yang dicatat dan cara penanganannya.

Untuk menjalankan pengukuran secara lokal, ikuti bagian benchmark di [BUILD.md](../BUILD.id.md).

## Upload artifact ke Google Drive

Job `upload-artifacts-to-gdrive` mengunduh artifact yang dihasilkan job-job test lalu menjalankan:

```bash
python scripts/artifact-to-gdrive.py --source "$RUNNER_TEMP/reach-artifacts" --run-folder "run-<run_number>-attempt-<run_attempt>-<short_sha>"
```

Konfigurasinya:

| Pengaturan | Lokasi |
|---|---|
| Kredensial OAuth service | Secret repository `GDRIVE_SERVICE_CREDENTIALS` |
| Folder tujuan | Secret repository `GDRIVE_FOLDER_ID` |
| Scope izin | `drive.file` — uploader hanya bisa mengakses folder yang dikonfigurasi dan berkas yang dibuatnya sendiri |
| Data yang diunggah | Laporan test, laporan sanitizer, ringkasan coverage, JUnit XML, raw profile LLVM, laporan benchmark beserta telemetry host, dan hasil perbandingan baseline versus kandidat |

Bila secret belum ada, job menulis *warning* dan melewati upload, bukan menggagalkan pipeline.

Apa yang diunggah dan di mana disimpan dijelaskan dalam [kebijakan privasi](../PRIVACY.md).

## Kebijakan output

Laporan hasil build tidak pernah bercampur dengan binary:

| Direktori | Isi |
|---|---|
| `dist/<preset>/test-results/` | Laporan test JSON dan JUnit XML |
| `dist/<preset>/coverage/` | Laporan coverage JSON, data LCOV, JUnit XML, berkas `.profraw` mentah, JSON hasil perbandingan |
| `dist/<preset>/sanitizer/` | Laporan sanitizer JSON, JUnit XML, dan log CTest |
| `dist/<preset>/benchmark/` | Output mentah Google Benchmark, laporan benchmark JSON, JSON hasil perbandingan |

`lint/check_artifacts.py` menggagalkan build bila ada `.exe`, `.dll`, atau `.pdb` di salah satu folder itu, sehingga binary basi tidak pernah disalahartikan sebagai hasil terbaru.

## Belum tercakup

- Publikasi rilis. Metadata WinGet dan otomasi rilis belum menjadi bagian workflow; publikasi baru diizinkan setelah semua gate di atas lulus.
- Coverage x86. Kontrak pengukuran untuk sekarang hanya x64.
- Topik benchmark selain container layout. Kontrak ini mencakup satu topik; topik baru memerlukan kontrak sendiri, executable benchmark sendiri, dan baseline tercatat sendiri.
