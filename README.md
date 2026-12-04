# Platform AI Office

Fondasi alur kerja 16 agen untuk `fb_pro`, `youtube`, dan `tiktok`. Integrasi eksternal, data live, dan publikasi belum terhubung; statusnya tidak boleh dianggap berhasil tanpa konfirmasi backend.

## Menjalankan

Gunakan Python 3 dan pustaka standar. Modul `core/` belum menyediakan perintah CLI atau backend server mandiri. Pemeriksaan impor singkat:

```sh
python -c "from core.orchestrator import WorkflowOrchestrator; from core.state_manager import StateManager; print('Core modules import OK')"
```

Untuk membuka antarmuka visual statis secara lokal:

```sh
python -m http.server 8000 --directory office_3d
```

Buka `http://localhost:8000`. Server ini hanya menyajikan berkas UI; ia tidak menghubungkan UI ke workflow, API platform, atau data live. Konfigurasi integrasi saat ini tetap `NOT_CONNECTED`.

## Mode approval

Pilih nilai `approval_mode` saat membuat work item melalui `WorkflowOrchestrator.create_work_item`:

- `semi_auto`: langkah pra-persetujuan dapat dibantu otomatis; persetujuan Owner yang berwenang tetap wajib sebelum publikasi.
- `strict`: semua quality gate wajib lulus, lalu persetujuan Owner tetap wajib.
- `full_auto`: langkah pra-persetujuan dapat berjalan otomatis; mode ini **tidak** melewati persetujuan Owner.

Mode yang tersedia didefinisikan di `core.schemas.ApprovalMode` dan dirangkum dalam `config/office_rules.json` serta `config/workflow_gates.json`. Persetujuan harus mencakup versi artefak dan platform yang tepat. Mengubah artefak memerlukan versi baru dan persetujuan ulang. Tidak ada mode yang mengizinkan publikasi tanpa persetujuan manusia eksplisit.

## Kredensial dan integrasi

`.env.example` hanya mencantumkan nama variabel placeholder dengan nilai kosong. Kode saat ini tidak memuat variabel tersebut atau menjalankan integrasi eksternal. Jangan menaruh token asli di repo, kode klien, atau log; gunakan penyimpanan rahasia yang sesuai saat konektor backend dibuat.

## Batasan `github.dev`

`github.dev` cocok untuk membaca dan menyunting berkas serta mengelola perubahan melalui antarmuka GitHub. Ia tidak menyediakan terminal atau lingkungan komputasi untuk menjalankan Python, server lokal, tes, maupun konektor backend. Gunakan VS Code lokal atau GitHub Codespaces untuk menjalankan dan menguji proyek. Jangan menganggap tampilan UI di `github.dev` sebagai bukti koneksi live.
