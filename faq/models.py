"""FR-34: FAQ chat berbasis aturan, tanpa AI; pencocokan di Python (faq/pencocokan.py) agar bisa diuji."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, TypedDict

from django.db import models
from bengkel_project.identitas import info_bengkel

from . import pencocokan


class DataItemFAQ(TypedDict):
    id: int | None
    pertanyaan: str
    jawaban: str


class DataKategoriFAQ(TypedDict):
    kode: str
    nama: str
    pertanyaan: list[DataItemFAQ]


def isi_placeholder(teks: str, data: Mapping[str, Any]) -> str:
    """Ganti {nama} di jawaban dengan data Info Bengkel. Nama yang tidak
    dikenal (atau nilainya bukan teks) dibiarkan apa adanya."""

    def ganti(m: re.Match[str]) -> str:
        nilai = data.get(m.group(1))
        if isinstance(nilai, str):
            return nilai
        if m.group(1) == "jam_buka" and nilai:
            return "; ".join(f"{hari} {jam}" for hari, jam in nilai)
        if isinstance(nilai, Mapping) and {"bank", "nomor", "atas_nama"} <= nilai.keys():
            return f"{nilai['bank']} {nilai['nomor']} a.n. {nilai['atas_nama']}"
        return m.group(0)

    return re.sub(r"\{(\w+)\}", ganti, teks)


class PertanyaanFAQ(models.Model):
    KATEGORI_SERVIS: str = "SERVIS"
    KATEGORI_HOME_SERVICE: str = "HOME_SERVICE"
    KATEGORI_KENDARAAN: str = "KENDARAAN"
    KATEGORI_PEMBAYARAN: str = "PEMBAYARAN"
    KATEGORI_BIAYA: str = "BIAYA"
    KATEGORI_AKUN: str = "AKUN"
    KATEGORI_INFO: str = "INFO"
    # Urutan di sini = urutan tombol kategori di jendela chat.
    KATEGORI_CHOICES: tuple[tuple[str, str], ...] = (
        (KATEGORI_SERVIS, "Servis di Bengkel"),
        (KATEGORI_HOME_SERVICE, "Home Service"),
        (KATEGORI_KENDARAAN, "Kendaraan"),
        (KATEGORI_PEMBAYARAN, "Pembayaran"),
        (KATEGORI_BIAYA, "Biaya dan Sparepart"),
        (KATEGORI_AKUN, "Akun"),
        (KATEGORI_INFO, "Info Bengkel"),
    )

    kategori = models.CharField(max_length=20, choices=KATEGORI_CHOICES)
    pertanyaan = models.CharField(max_length=200)
    jawaban = models.TextField(
        help_text="Boleh memakai {alamat_bengkel}, {jam_buka}, {telepon_bengkel}, {email_bengkel}; "
                  "diisi otomatis dari data bengkel.",
    )
    kata_kunci = models.CharField(
        max_length=255,
        blank=True,
        help_text="Kata lain yang mungkin diketik pengunjung, dipisah spasi. "
                  "Contoh: servis service servise",
    )
    urutan = models.PositiveIntegerField(
        default=0,
        help_text="Angka kecil tampil lebih dulu di dalam kategorinya.",
    )
    # FAQ tidak dihapus, hanya dinonaktifkan (tidak tampil di chat).
    aktif = models.BooleanField(default=True)

    class Meta:
        ordering = ["urutan", "id"]
        verbose_name = "pertanyaan FAQ"
        verbose_name_plural = "pertanyaan FAQ"

    def __str__(self) -> str:
        return self.pertanyaan

    # --- pencocokan --------------------------------------------------------
    @classmethod
    def cari_skor(
        cls, teks: str, batas: int = 3
    ) -> tuple[list[pencocokan.HasilSkor[PertanyaanFAQ]], bool]:
        """Kembalikan ([HasilSkor[PertanyaanFAQ], ...] maksimal `batas`, yakin).

        Menggunakan `peringkat_cocok` generik; skor 0 tidak ikut, dan seri dipecah
        berdasarkan urutan tampilan bawaan (`urutan`, `id`).
        """
        semua: list[PertanyaanFAQ] = list(cls.objects.filter(aktif=True))
        hasil: list[pencocokan.HasilSkor[PertanyaanFAQ]] = pencocokan.peringkat_cocok(
            teks,
            semua,
            lambda f: (f.pertanyaan, f.kata_kunci),
        )[:batas]
        return hasil, pencocokan.yakin([entri.skor for entri in hasil])

    @classmethod
    def cari_lengkap(
        cls, teks: str, batas: int = 3
    ) -> tuple[list[tuple[PertanyaanFAQ, float]], bool]:
        """([(faq, skor), ...] maksimal `batas`, yakin). Skor 0 tidak ikut.
        Skor sama: urutan tampil (urutan, id) menentukan."""
        peringkat, yakin = cls.cari_skor(teks, batas)
        hasil: list[tuple[PertanyaanFAQ, float]] = [
            (entri.item, entri.skor) for entri in peringkat
        ]
        return hasil, yakin

    @classmethod
    def cari(cls, teks: str, batas: int = 3) -> list[PertanyaanFAQ]:
        return [entri.item for entri in cls.cari_skor(teks, batas)[0]]

    @classmethod
    def token_ketikan(cls, teks: str) -> list[str]:
        """Kata yang dikenali dari ketikan, setelah koreksi salah ketik (untuk admin)."""
        kosakata: set[str] = set()
        for f in cls.objects.filter(aktif=True):
            kosakata.update(pencocokan.token(f.pertanyaan), pencocokan.token(f.kata_kunci))
        return pencocokan.token(teks, kosakata)

    # --- aktif / nonaktif ------------------------------------------------
    def nonaktifkan(self) -> None:
        self.aktif = False
        self.save(update_fields=["aktif"])

    def aktifkan(self) -> None:
        self.aktif = True
        self.save(update_fields=["aktif"])

    def sebagai_dict(self, info: Mapping[str, Any] | None = None) -> DataItemFAQ:
        """Bentuk yang dikirim ke jendela chat. kata_kunci sengaja tidak ikut."""
        jawaban = isi_placeholder(
            self.jawaban, info if info is not None else info_bengkel()
        )
        return {"id": self.pk, "pertanyaan": self.pertanyaan, "jawaban": jawaban}

    @classmethod
    def kategori_aktif(cls) -> list[DataKategoriFAQ]:
        """[{kode, nama, pertanyaan: [...]}] untuk kategori yang punya FAQ aktif,
        urut seperti KATEGORI_CHOICES."""
        info = info_bengkel()
        per_kategori: dict[str, list[DataItemFAQ]] = {}
        for f in cls.objects.filter(aktif=True):
            per_kategori.setdefault(f.kategori, []).append(f.sebagai_dict(info))
        return [
            {"kode": kode, "nama": nama, "pertanyaan": per_kategori[kode]}
            for kode, nama in cls.KATEGORI_CHOICES
            if kode in per_kategori
        ]
