"""Langkah progres satu transaksi, dilihat dari sisi mekanik.

Dipakai kartu "Pekerjaan Saat Ini" di beranda mekanik.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Sequence
from typing import Generic, Literal, Protocol, TypedDict, TypeVar

from servis.models import LABEL_TAHAP, PembaruanServis as P, TransaksiServis as TS

TStatus = TypeVar("TStatus", bound=Hashable)
KondisiProgres = Literal["selesai", "sekarang", ""]


class ItemLangkah(TypedDict):
    nama: str
    ikon: str
    kondisi: KondisiProgres


class _TransaksiBerstatus(Protocol):
    status: str


class PetaProgres(Generic[TStatus]):
    """Pemeta urutan tahapan generik berbasis status `TStatus` yang hashable."""

    def __init__(
        self,
        tahapan: Sequence[tuple[str, str, Iterable[TStatus]]],
    ) -> None:
        self._tahapan: tuple[tuple[str, str], ...] = tuple(
            (nama, ikon) for nama, ikon, _ in tahapan
        )
        # Pemetaan status -> nomor langkah untuk pencarian O(1) yang tetap benar
        # meskipun satu tahap mencakup lebih dari satu status.
        self._indeks_status: dict[TStatus, int] = {}
        for nomor, (_, _, daftar_status) in enumerate(tahapan):
            for status in daftar_status:
                self._indeks_status.setdefault(status, nomor)

    def susun(self, status_saat_ini: TStatus) -> list[ItemLangkah]:
        """Kembalikan daftar langkah dengan penanda 'selesai', 'sekarang', atau ''."""
        posisi = self._indeks_status.get(status_saat_ini, -1)
        hasil: list[ItemLangkah] = []
        for nomor, (nama, ikon) in enumerate(self._tahapan):
            kondisi: KondisiProgres
            if posisi == -1:
                kondisi = ""
            elif nomor < posisi:
                kondisi = "selesai"
            elif nomor == posisi:
                kondisi = "sekarang"
            else:
                kondisi = ""
            hasil.append({"nama": nama, "ikon": ikon, "kondisi": kondisi})
        return hasil


# Urutan langkah: nama (dari LABEL_TAHAP, sama dengan linimasa FR-32), ikon, dan status yang sedang berjalan.
LANGKAH: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (LABEL_TAHAP[P.TAHAP_PERMINTAAN], "i-flag", (TS.STATUS_MENUNGGU_KONFIRMASI_MEKANIK,)),
    (LABEL_TAHAP[P.TAHAP_PEMERIKSAAN], "i-build", (TS.STATUS_MENUNGGU,)),
    (LABEL_TAHAP[P.TAHAP_PERSETUJUAN], "i-assignment", (TS.STATUS_MENUNGGU_KONFIRMASI,)),
    (LABEL_TAHAP[P.TAHAP_PERBAIKAN], "i-kerja", (TS.STATUS_DIKERJAKAN,)),
    (LABEL_TAHAP[P.TAHAP_SELESAI], "i-check", (TS.STATUS_SELESAI,)),
)

_PETA_SERVIS: PetaProgres[str] = PetaProgres(LANGKAH)


def langkah_servis(transaksi: _TransaksiBerstatus | None) -> list[ItemLangkah]:
    """Kembalikan daftar langkah dengan penanda 'selesai' / 'sekarang'."""
    if transaksi is None:
        return []
    return _PETA_SERVIS.susun(transaksi.status)
