# Rilis Reach

[English](RELEASE.md) | Bahasa Indonesia

Dokumen ini adalah runbook untuk menerbitkan rilis Reach. Dokumen ini menjelaskan seluruh jalur dari sebuah perubahan yang sudah di-*merge* sampai menjadi paket yang bisa diinstal pengguna dengan `winget`.

Aturan yang mengatur semuanya: **rilis adalah tag pada commit yang sudah melewati seluruh gate.** Tidak ada apa pun yang diterbitkan dari *working tree*.

## Prasyarat

Rilis hanya boleh diterbitkan bila semuanya berikut ini terpenuhi:

| Prasyarat | Diperiksa oleh |
|---|---|
| Seluruh gate CI lulus pada commit rilis | Workflow `C++ Build & Test`, yang dipicu oleh *push* tag |
| Minimum coverage dan benchmark lulus | Job `coverage-test` dan `benchmark-test`, yang mengukur baseline dan kandidat dalam job dan runner yang sama |
| Artifact rilis beserta checksum-nya sudah diverifikasi | Job `build-release` di workflow rilis, yang memasang aplikasi lalu menjalankan integration smoke test terhadap tree hasil install |
| Versi project, CMake, vcpkg, Inno Setup, dan WinGet sama | `python lint/check_version.py --root .` |
| Publikasi berasal dari tag yang sah, bukan dari *working tree* yang kotor | Workflow rilis me-*resolve* tag, me-*checkout*-nya, lalu memastikan tag itu masih menunjuk commit yang diukur CI |

Definisi gate ada di [docs/CI.md](CI.id.md). Penjelasan pemeriksaan versi ada di [BUILD.md](../BUILD.id.md).

## 1. Menyiapkan rilis

Kerjakan di sebuah branch, dan ubah versi tepat di empat tempat:

| Berkas | Field |
|---|---|
| `CMakeLists.txt` | `project(Reach VERSION <versi>)` |
| `vcpkg.json` | `"version"` |
| `packaging/winget/Reach.iss` | `#define MyAppVersion "<versi>"` |
| `packaging/winget/templates/zuudevs.Reach.yaml` | `PackageVersion` |

Field `InstallerUrl` di `packaging/winget/templates/zuudevs.Reach.installer.yaml` memuat versi yang sama, karena kebijakan Windows Package Manager meminta URL unduhan yang spesifik per versi. Pemeriksaan versi gagal bila keempatnya berbeda:

```powershell
python lint/check_version.py --root .
```

Setelah itu tulis catatan rilis di [CHANGELOG.md](../CHANGELOG.md). Workflow rilis mengambil catatan untuk GitHub Release dari section `## [<versi>]` di berkas itu, jadi changelog adalah satu-satunya sumber kebenaran.

Terakhir, jalankan gate secara lokal:

```powershell
cmake --build --preset reach-debug-x64 --target lint
cmake --build --preset reach-debug-x64 --target format_check
cmake --build --preset reach-debug-x64 --target unit-test-report
cmake --build --preset reach-release-x64 --target integration-test-report
```

Buka pull request, minta review, lalu *merge*. Bump versi sengaja diletakkan sebagai perubahan **terakhir** sebelum tag, supaya tag dan versi tidak bisa melenceng satu sama lain.

## 2. Membuat tag

Tag commit *merge* dari pull request rilis:

```powershell
git tag -a v1.0.0 -m "Reach 1.0.0"
git push origin v1.0.0
```

Tag harus berupa tag **beranotasi** pada commit *merge*, dan versi di dalam tag harus cocok dengan versi project. Workflow rilis memverifikasi keduanya.

> Tag adalah izin untuk menerbitkan. Jangan memindahkan atau menghapus tag yang sudah terbit: Windows Package Manager me-*resolve* URL installer terhadap tag itu, dan tag yang dipindahkan membuat checksum setiap salinan yang terpasang rusak.

## 3. Apa yang dikerjakan CI

Mendorong tag memicu dua workflow.

### `C++ Build & Test`

*Push* tag menjalankan seluruh suite gate: `format`, `lint`, `tidy`, `unit-test`, `integration-test`, `sanitizer-test`, `coverage-test`, `benchmark-test`, dan `build`. Rilis hanya boleh lanjut bila semuanya hijau.

### `Release Reach`

Workflow rilis ([.github/workflows/release.yml](../.github/workflows/release.yml)) menunggu workflow CI selesai, dan hanya melanjutkan bila:

- run CI berakhir dengan `success`;
- run itu dipicu oleh *push*, bukan oleh pull request;
- branch pada run tersebut berupa tag dengan pola `v<versi>`;
- tag itu masih me-*resolve* ke commit persis yang diukur CI.

Pemeriksaan terakhir penting: bila tag dipindahkan setelah CI berjalan, rilis ditolak alih-alih menerbitkan commit yang tidak pernah diukur.

Workflow ini punya dua job. `resolve-release` memutuskan apakah sebuah run boleh menerbitkan dan tag mana yang terbit. Tag diambil dari head branch run itu lalu dicocokkan ulang dengan daftar tag yang dilaporkan API repository, sehingga rilis tidak bergantung pada satu field saja dari payload pemicu. `build-release` melakukan pekerjaannya, dan hanya berjalan bila `resolve-release` menandai run itu sebagai layak.

Produk dibangun dari tag, sedangkan tooling rilis berasal dari branch default. Tag adalah cuplikan produk, bukan cuplikan proses yang menerbitkannya, jadi tooling yang merender dan memeriksa manifest selalu memakai versi yang sudah ditinjau di branch default.

## 4. Artifact yang terbit

Rilis menerbitkan asset berikut di halaman GitHub Release:

| Asset | Isi |
|---|---|
| `Reach-<versi>-x64-setup.exe` | Installer Inno Setup. Memasang per-user, membuat shortcut Start Menu, dan mendaftarkan uninstaller. |
| `Reach-<versi>-x64-portable.zip` | Aplikasi yang sama tanpa installer: folder `bin` dan folder `assets`. Ekstrak lalu jalankan `bin\reach.exe`. |
| `SHA256SUMS.txt` | SHA-256 dari setiap asset lain, dalam format `sha256sum`. Unduh semua asset ke satu folder untuk memeriksa semuanya dengan `sha256sum -c SHA256SUMS.txt`. |
| `zuudevs.Reach.yaml` | Berkas versi Windows Package Manager. |
| `zuudevs.Reach.locale.en-US.yaml` | Berkas locale Windows Package Manager. |
| `zuudevs.Reach.installer.yaml` | Berkas installer Windows Package Manager, dengan checksum installer yang sebenarnya. |

Installer dibangun dari tree **hasil install**, jadi payload yang dikirim persis sama dengan tree yang sudah divalidasi integration smoke test: executable, DLL runtime SDL3, serta font dan gambar yang ikut aplikasi.

Reach memuat font dan gambar relatif terhadap *current working directory*, jadi aplikasinya harus dijalankan dari folder `bin`. Installer mengurus ini dengan memberi shortcut Start Menu *working directory* `<install>\bin`; untuk arsip portable, jalankan `bin\reach.exe` dari folder tersebut.

## 5. Memverifikasi rilis

Setelah rilis terbit, cocokkan hasil unduhan dengan checksum yang dipublikasikan:

```powershell
winget hash .\Reach-1.0.0-x64-setup.exe
```

Nilainya harus sama dengan yang ada di `SHA256SUMS.txt`. Pasang di mesin bersih, pastikan shortcut Start Menu memulai aplikasi dengan ikon dan font yang utuh, lalu pastikan `winget uninstall` melepaskannya.

## 6. Mengirim paket ke Windows Package Manager

Pengiriman ke Windows Package Manager dilakukan manual. Workflow rilis merender manifest dan menempelkannya ke rilis, jadi tidak ada berkas yang perlu diedit manual.

1. Unduh tiga berkas manifest dari rilis dan pertahankan nama berkasnya.
2. Validasi dengan client Windows Package Manager:

   ```powershell
   winget validate --manifest .\winget
   ```

3. Uji pemasangannya:

   ```powershell
   winget settings --enable LocalManifestFiles
   winget install --manifest .\winget
   ```

4. Buka pull request ke [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs). Pull request harus berisi **hanya** berkas manifest untuk satu versi ini, diletakkan di `manifests/z/zuudevs/Reach/<versi>/`.
5. Isi templat pull request. Installer tidak ditandatangani, jadi deskripsinya harus menyatakannya secara eksplisit.
6. Tandatangani Microsoft Contributor License Agreement saat bot CLA meminta. Run validasi yang lulus tidak menghapus kewajiban CLA.

Package identifier-nya `zuudevs.Reach`, jadi paketnya dipasang dengan:

```powershell
winget install zuudevs.Reach
```

> `winget-pkgs` menerima satu versi paket per pull request dan tidak boleh berisi berkas non-manifest. Perbaikan ejaan, perubahan tooling, dan perubahan dokumentasi di repository itu harus dikirim sebagai pull request terpisah.

## Installer tanpa tanda tangan digital

Installer **tidak ditandatangani secara digital**, karena proyek ini tidak memiliki sertifikat code signing. Konsekuensinya:

- Windows SmartScreen menampilkan peringatan "penerbit tidak dikenal" saat installer dijalankan untuk pertama kali. Pilih "More info" → "Run anyway" untuk memasang.
- Sebagian perangkat lunak antivirus menganggap installer unsigned yang baru diunduh mencurigakan.
- Pengiriman ke Windows Package Manager tetap diterima, tetapi pull request wajib menyebutkan bahwa perangkat lunaknya tidak ditandatangani.

Selebihnya tidak terpengaruh: checksum yang dipublikasikan memverifikasi hasil unduhan, dan installer-nya identik byte per byte dengan yang dipasang Windows Package Manager.

### Menambahkan code signing nanti

Pemberian tanda tangan adalah urusan waktu rilis dan tidak perlu perubahan pada aplikasinya. Begitu sertifikat tersedia:

1. Simpan sertifikat sebagai secret repository, jangan pernah di dalam repository.
2. Tambahkan langkah signing ke job `build-release` di workflow rilis ([.github/workflows/release.yml](../.github/workflows/release.yml)), setelah installer dikompilasi dan sebelum checksum dihitung.
3. Terbitkan tanda tangannya bersama berkas checksum, supaya pengguna bisa memverifikasi berkas sekaligus penerbitnya.
4. Hapus catatan "perangkat lunak tidak ditandatangani" dari templat pull request Windows Package Manager.

## Pemecahan masalah

| Gejala | Perbaikan |
|---|---|
| Workflow rilis tidak dimulai | *Push* tag tidak memicu workflow CI, atau run CI gagal. Pastikan tag ada di remote: `git ls-remote --tags origin`. Job `resolve-release` mencatat alasan sebuah run tidak layak. |
| Run workflow rilis berbunyi "Unknown event" dan "Startup failure" | GitHub gagal mengurai trigger `workflow_run`. Trigger itu mencocokkan nama workflow sebagai glob pattern, sehingga `+` pada nama workflow harus ditulis sebagai `\+` di `.github/workflows/release.yml`. Trigger memakai tanda kutip tunggal, karena backslash memulai escape sequence di dalam string YAML berkutip ganda. |
| Workflow rilis menolak menerbitkan | Tag sudah tidak menunjuk commit yang diukur CI, atau run CI tidak hijau. Hapus dan buat ulang tag hanya kalau tag itu belum pernah terbit. |
| `winget validate` melaporkan checksum tidak cocok | Manifest dirender sebelum installer dibangun ulang. Render ulang dari asset yang sudah terbit. |
| `winget validate` melaporkan "The schema header URL does not match the expected pattern" | Kliennya lebih tua dari manifest schema 1.28.0, jadi ia membandingkan schema header dengan schema yang ia kenal. Header itu sudah mengikuti konvensi repository komunitas, dan klien terbaru memvalidasi manifest tanpa warning. Workflow rilis mengizinkan tepat satu warning ini dan gagal pada warning lain. |
| `winget validate` melaporkan `ProductCode` tidak dikenal | `AppId` di `packaging/winget/Reach.iss` menamai entri Add or Remove Programs, dan Inno Setup menambahkan `_is1` di belakangnya. `ProductCode` di manifest installer harus memakai nama key lengkap itu, yaitu `zuudevs_Reach_is1`. |
| Aplikasi hasil install tidak menampilkan ikon atau teks | Aplikasi dijalankan dari folder selain `bin`. Reach me-*resolve* `../assets/...` relatif terhadap *current working directory*. |
| Aplikasi hasil install tidak bisa di-*uninstall* dengan `winget uninstall` | Paket dipasang bukan melalui WinGet. Uninstall lewat Settings Windows. |
