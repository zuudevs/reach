<div align="center">
  <img src="./assets/images/logo.svg" width="96" alt="Reach logo">
  <h1>Reach</h1>
</div>

[English](README.md) | Bahasa Indonesia

**Reach** adalah aplikasi pendamping kecil untuk Windows yang menyatukan kontrol audio Bluetooth Anda: menyalakan atau mematikan Bluetooth, merekam apa yang sedang diputar headphone Anda ke file WAV, dan mengatur volume.

[![CI](https://github.com/zuudevs/reach/actions/workflows/ci.yml/badge.svg)](https://github.com/zuudevs/reach/actions/workflows/ci.yml)
[![C++23](https://img.shields.io/badge/C%2B%2B-23-00599C)](https://isocpp.org/)
[![Windows](https://img.shields.io/badge/platform-Windows-0078D4?logo=windows)](https://learn.microsoft.com/windows/)

## Apa itu Reach?

Reach adalah **aplikasi pendamping (*companion app*)**: utilitas kecil yang tinggal berdampingan dengan jendela-jendela Anda lain, bukan mengambil alih layar. Reach berbicara langsung dengan Windows, sehingga tiga hal berikut bisa Anda kerjakan di satu tempat, tanpa berburu-buru di Settings dan sound mixer:

- **Menyalakan atau mematikan Bluetooth** dan melihat apakah perangkat sudah terhubung.
- **Merekam apa yang sedang diputar perangkat Bluetooth Anda** — misalnya ceramah lewat headphone — ke file `.wav` biasa. Yang direkam adalah *aliran playback*, bukan microphone Anda.
- **Mute atau unmute speaker dan mengatur volume** lewat satu slider.

Jendelanya tanpa bingkai dan berukuran kecil (480×96 piksel ditambah title bar yang bisa didrag), jadi bisa diletakkan di sudut layar saat Anda bekerja. Baru pertama kali menyentuh program semacam ini? Reach adalah **aplikasi desktop khusus Windows yang ditulis dengan C++23**: [SDL3](https://libsdl.org/) menggambar antarmukanya, API audio bawaan Windows mengerjakan pekerjaan sebenarnya, dan seluruh isi repository lain (test, aturan lint, CI) hanya mendukung satu program itu.

## Fitur

- Tombol hidup/mati Bluetooth dengan status perangkat terhubung
- Rekaman sekali klik atas playback Bluetooth ke WAV (48 kHz, 16-bit, stereo)
- Timer rekaman yang tampil di layar
- Mute/unmute speaker dan slider volume
- Jendela ringan tanpa bingkai yang bisa dipindah ke mana saja
- Build x86 dan x64 dengan test otomatis, pemeriksaan format, dan analisis statis

## Kebutuhan

Untuk **menjalankan** Reach: Windows 10 atau 11 (x64 disarankan).

Untuk **membangun** Reach: Windows 10/11, [CMake](https://cmake.org/) 4.4.4, [Ninja](https://ninja-build.org/), [Clang](https://clang.llvm.org/) 23.1.3, [Python](https://www.python.org/) 3.12, dan [vcpkg](https://vcpkg.io/) dengan `VCPKG_ROOT` menunjuk ke lokasi vcpkg. Panduan lengkap: [BUILD.md](BUILD.id.md).

## Memasang

Reach diterbitkan di [halaman rilis](https://github.com/zuudevs/reach/releases). Unduh `Reach-<versi>-x64-setup.exe` lalu jalankan: installer memasang per-user, membuat shortcut Start Menu, dan mendaftarkan uninstaller. Di sebelahnya ada arsip portable untuk siapa pun yang lebih suka mengekstraknya lalu menjalankan `bin\reach.exe` secara langsung.

Installer **tidak ditandatangani secara digital**, jadi Windows SmartScreen menampilkan peringatan "penerbit tidak dikenal" saat pertama kali dijalankan. Pilih "More info" → "Run anyway". Berkas `SHA256SUMS.txt` yang dipublikasikan memverifikasi hasil unduhan.

## Mulai cepat

```powershell
git clone https://github.com/zuudevs/reach.git
cd reach
$env:VCPKG_ROOT = "C:\path\to\vcpkg"                        # lokasi vcpkg terpasang
cmake --preset reach-release-x64                             # menyiapkan folder build
cmake --build --preset reach-release-x64                     # mengompilasi reach.exe
ctest --test-dir build/reach-release-x64 --output-on-failure # menjalankan test

cmake --install build/reach-release-x64                      # install ke dist/
cd dist\reach-release-x64\bin
.\reach.exe
```

Reach memuat font dan gambar relatif terhadap *working directory*, jadi aplikasi harus dijalankan dari folder `bin`. Hasil rekaman ditulis ke `recordings\reach_bt_<timestamp>.wav` di sebelah executable.

> **Catatan untuk pemula:** *preset* adalah kumpulan setelan build siap pakai yang disimpan di `CMakePresets.json`. `reach-release-x64` berarti "build 64-bit yang dioptimalkan"; gunakan `reach-debug-x64` saat Anda sedang mengubah kode.

## Struktur proyek

```
app/          aplikasinya sendiri
  src/        berkas implementasi (main, driver, utilitas)
  include/    header, dikelompokkan menurut concern
  assets/     font dan gambar yang ikut aplikasi
tests/        unit test (terisolasi) dan integration test (aplikasi terpasang)
benchmarks/   executable pengukuran Google Benchmark, satu per topik
lint/         pemeriksaan repository: versi, struktur, laporan, perbandingan coverage dan benchmark
specs/        kontrak pengukuran berversi dan skema hasil
cmake/        modul CMake untuk test, lint, sanitizer, coverage, dan benchmark
```

## Cara kerjanya

| Lapisan | Lokasi | Tugas |
|---|---|---|
| Driver | `app/include/drivers`, `app/src/drivers` | Berbicara dengan Windows: status Bluetooth, volume speaker, perekaman audio. |
| Widget | `app/include/widgets` | Balok bangunan generik: container, label, button, slider. |
| UI | `app/include/ui` | Kontrol yang benar-benar Anda lihat: window bar, tombol Bluetooth/record/speaker, slider volume. |
| Utilitas | `app/include/utils`, `app/src/utils` | Helper bersama: font pool dan atlas texture SVG. |

Alur rekaman adalah bagian yang menarik: Reach menanyakan ke Windows proses mana yang sedang memutar audio Bluetooth, lalu membuka *process loopback* stream untuk proses tersebut dan menulis sampel PCM mentahnya ke file WAV.

## Dokumentasi

| Dokumen | Isi |
|---|---|
| [BUILD.md](BUILD.id.md) | Prasyarat, preset, build, test, coverage, dan perintah benchmark |
| [docs/CI.md](docs/CI.id.md) | Apa yang dijalankan CI, gate coverage dan benchmark, dan upload artifact |
| [docs/RELEASE.md](docs/RELEASE.id.md) | Cara rilis diterbitkan, diverifikasi, dan dikirim ke Windows Package Manager |
| [CHANGELOG.md](CHANGELOG.md) | Apa yang berubah di setiap rilis |
| [PRIVACY.md](PRIVACY.md) | Apa yang dikirim uploader artifact CI ke Google Drive |

## Status

Reach berada di versi **1.0.0**: khusus Windows, dengan antarmuka yang masih minimal. Ini adalah rilis publik pertama. Proses rilisnya terdokumentasi di [docs/RELEASE.md](docs/RELEASE.id.md), dan bug serta ide bisa dikirim melalui [issue tracker](https://github.com/zuudevs/reach/issues).

## License

Reach rilis dengan [MIT License](LICENSE). Copyright (c) 2026 zuudevs.
