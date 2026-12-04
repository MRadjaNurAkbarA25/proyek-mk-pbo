"""Hierarki class Laporan (rancangan dokumen bagian 5E).

    Laporan (abstract)
    |-- LaporanDenganRentangTanggal (abstract)
    |   |-- LaporanServis
    |   |-- LaporanPendapatan
    |   |-- LaporanMekanik
    |   `-- LaporanPembelian
    `-- LaporanStok

Konsep OOP (NFR-4):
    Abstraction   Laporan adalah ABC; ambil_data() @abstractmethod wajib diisi turunan.
    Inheritance   Laporan bertanggal mewarisi filter tanggal; semua laporan memakai kerangka konteks.
    Encapsulation Logika tanggal tersembunyi di _baca_rentang() dan _saring_tanggal().
    Polymorphism  konteks() dipanggil sama untuk semua laporan, hasilnya berbeda
                  (lihat SEMUA_LAPORAN di bawah).
"""
from abc import ABC, abstractmethod
from datetime import date, datetime, time
from decimal import Decimal

from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncDate, TruncMonth
from django.utils import timezone

from accounts.models import Mekanik
from bengkel_project.paginasi import halaman_dari
from pembayaran.models import Pembayaran
from pembelian.models import PembelianSparepart
from servis.models import TransaksiServis
from sparepart.models import Sparepart

NOL = Value(Decimal("0"), output_field=DecimalField(max_digits=12, decimal_places=2))

#: Laporan menampilkan lebih banyak baris per halaman daripada daftar kerja
#: harian, karena dibaca untuk dicari polanya, bukan untuk ditindaklanjuti
#: satu per satu.
PER_HALAMAN_LAPORAN = 25


class Laporan(ABC):
    """Kontrak dan perilaku umum semua laporan admin."""

    judul = "Laporan"

    def __init__(self, request):
        self.request = request

    # ------------------------------------------------------------ abstraksi
    @abstractmethod
    def ambil_data(self):
        """Kembalikan dict isi laporan. WAJIB diisi tiap turunan."""

    # ------------------------------------------------- dipakai semua turunan
    def konteks(self):
        """Data laporan dalam bentuk konteks template."""
        return dict(self.ambil_data())


class LaporanDenganRentangTanggal(Laporan):
    """Kemampuan tambahan untuk laporan yang memang memakai filter tanggal."""

    def __init__(self, request):
        super().__init__(request)
        self.tanggal_mulai, self.tanggal_selesai = self._baca_rentang()

    def konteks(self):
        """Tambahkan rentang tanggal ke konteks laporan bertanggal."""
        data = super().konteks()
        data.setdefault("tanggal_mulai", self.tanggal_mulai)
        data.setdefault("tanggal_selesai", self.tanggal_selesai)
        return data

    # ----------------------------------------------------------- enkapsulasi
    @staticmethod
    def _awal_hari(teks):
        """'2026-10-14' -> 14 Okt 00:00 pada zona waktu proyek, bukan naive."""
        tanggal = datetime.strptime(teks, "%Y-%m-%d").date()
        return timezone.make_aware(datetime.combine(tanggal, time.min))

    @staticmethod
    def _akhir_hari(teks):
        """'2026-10-14' -> 14 Okt 23:59:59.999999 pada zona waktu proyek."""
        tanggal = datetime.strptime(teks, "%Y-%m-%d").date()
        return timezone.make_aware(datetime.combine(tanggal, time.max))

    def _baca_rentang(self):
        return (
            self.request.GET.get("tanggal_mulai", ""),
            self.request.GET.get("tanggal_selesai", ""),
        )

    def _saring_tanggal(self, queryset):
        """Terapkan rentang tanggal. Tanggal yang tidak masuk akal diabaikan."""
        if self.tanggal_mulai:
            try:
                queryset = queryset.filter(tanggal__gte=self._awal_hari(self.tanggal_mulai))
            except ValueError:
                self.tanggal_mulai = ""
        if self.tanggal_selesai:
            try:
                queryset = queryset.filter(tanggal__lte=self._akhir_hari(self.tanggal_selesai))
            except ValueError:
                self.tanggal_selesai = ""
        return queryset

    def _transaksi_selesai(self):
        """Transaksi berstatus Selesai dalam rentang tanggal. Dipakai dua turunan."""
        return self._saring_tanggal(
            TransaksiServis.objects.filter(status=TransaksiServis.STATUS_SELESAI)
        )


class LaporanServis(LaporanDenganRentangTanggal):
    """FR-27 — daftar seluruh transaksi servis, bisa disaring status dan tanggal."""

    judul = "Laporan Transaksi Servis"

    def ambil_data(self):
        transaksi = self._saring_tanggal(
            TransaksiServis.objects.select_related("mekanik__user").order_by("-tanggal")
        )
        status = self.request.GET.get("status", "")
        if status:
            transaksi = transaksi.filter(status=status)

        # Penolong paginasi bersama, supaya navigasinya sama dengan daftar lain.
        halaman = halaman_dari(self.request, transaksi, PER_HALAMAN_LAPORAN)
        return {
            "transaksi": halaman,
            "halaman": halaman,
            "jumlah_total": halaman.paginator.count,
            "status": status,
            "status_choices": TransaksiServis.STATUS_CHOICES,
        }


class LaporanPendapatan(LaporanDenganRentangTanggal):
    """FR-28 — nilai servis selesai, uang yang benar-benar masuk, dan piutangnya."""

    judul = "Laporan Pendapatan"

    def ambil_data(self):
        transaksi = self._transaksi_selesai()
        nilai_servis = transaksi.aggregate(total=Coalesce(Sum("total_biaya"), NOL))["total"]

        per_hari = transaksi.annotate(periode=TruncDate("tanggal")).values("periode").annotate(
            total=Sum("total_biaya"), jumlah=Count("id")).order_by("-periode")
        per_bulan = transaksi.annotate(periode=TruncMonth("tanggal")).values("periode").annotate(
            total=Sum("total_biaya"), jumlah=Count("id")).order_by("-periode")

        # Pendapatan yang benar-benar diterima diambil dari modul Pembayaran,
        # bukan dari total_biaya transaksi yang statusnya Selesai tapi belum
        # tentu sudah dibayar.
        pembayaran = Pembayaran.objects.filter(transaksi__in=transaksi)
        total_dibayar = pembayaran.aggregate(total=Coalesce(Sum("total"), NOL))["total"]
        nama_metode = dict(Pembayaran.METODE_CHOICES)
        per_metode = [
            {"metode": nama_metode.get(baris["metode"], baris["metode"]),
             "jumlah": baris["jumlah"], "total": baris["total"]}
            for baris in pembayaran.values("metode").annotate(
                total=Sum("total"), jumlah=Count("id")).order_by("-total")
        ]

        return {
            "total": nilai_servis,            # nilai seluruh servis berstatus Selesai
            "total_dibayar": total_dibayar,   # uang yang benar-benar sudah masuk
            "total_piutang": nilai_servis - total_dibayar,
            "jumlah_belum_dibayar": transaksi.filter(pembayaran__isnull=True).count(),
            "per_hari": per_hari,
            "per_bulan": per_bulan,
            "per_metode": per_metode,
        }


class LaporanStok(Laporan):
    """FR-29: stok seluruh sparepart (bisa hanya yang kritis); tanpa rentang tanggal karena stok adalah keadaan saat ini."""

    judul = "Laporan Stok Sparepart"
    def ambil_data(self):
        spareparts = Sparepart.objects.order_by("nama")
        hanya_kritis = self.request.GET.get("kritis") == "1"
        if hanya_kritis:
            # Disaring di Python, bukan di query, karena status stok dihitung
            # oleh properti model (satu aturan, dipakai semua halaman).
            spareparts = [s for s in spareparts if s.is_stok_kritis]
        return {"spareparts": spareparts, "hanya_kritis": hanya_kritis}


class LaporanMekanik(LaporanDenganRentangTanggal):
    """FR-30 — jumlah servis selesai dan pendapatan yang dihasilkan tiap mekanik."""

    judul = "Laporan Kinerja Mekanik"

    def ambil_data(self):
        transaksi = self._transaksi_selesai()

        # Semua mekanik ikut tampil, termasuk yang belum punya servis selesai.
        selesai = Q(transaksi_servis__in=transaksi)
        kinerja = Mekanik.objects.select_related("user").annotate(
            servis_selesai=Count("transaksi_servis", filter=selesai),
            total_pendapatan=Coalesce(Sum("transaksi_servis__total_biaya", filter=selesai), NOL),
        ).order_by("-servis_selesai", "user__username")

        return {
            "kinerja": kinerja,
            "tanpa_mekanik": transaksi.filter(mekanik__isnull=True).aggregate(
                jumlah=Count("id"), total=Coalesce(Sum("total_biaya"), NOL)),
        }


class LaporanPembelian(LaporanDenganRentangTanggal):
    """FR-35: riwayat pembelian + total pengeluaran; turunan kelima (polymorphism).

    tanggal-nya DateField, jadi rentang dibaca ulang sebagai date tanpa menulis
    ulang _saring_tanggal() (dikunci tes hierarki).
    """

    judul = "Laporan Pembelian"

    def ambil_data(self):
        pembelian = PembelianSparepart.objects.filter(
            status=PembelianSparepart.STATUS_SELESAI
        ).select_related("supplier").order_by("-tanggal")

        if self.tanggal_mulai:
            try:
                pembelian = pembelian.filter(tanggal__gte=date.fromisoformat(self.tanggal_mulai))
            except ValueError:
                self.tanggal_mulai = ""
        if self.tanggal_selesai:
            try:
                pembelian = pembelian.filter(tanggal__lte=date.fromisoformat(self.tanggal_selesai))
            except ValueError:
                self.tanggal_selesai = ""

        total_pengeluaran = pembelian.aggregate(total=Coalesce(Sum("total"), NOL))["total"]
        per_supplier = [
            {"supplier": baris["supplier__nama"], "jumlah": baris["jumlah"], "total": baris["total"]}
            for baris in pembelian.values("supplier__nama").annotate(
                jumlah=Count("id"), total=Sum("total")).order_by("-total")
        ]

        halaman = halaman_dari(self.request, pembelian, PER_HALAMAN_LAPORAN)
        return {
            "pembelian": halaman,
            "halaman": halaman,
            "jumlah_total": halaman.paginator.count,
            "total_pengeluaran": total_pengeluaran,
            "per_supplier": per_supplier,
        }


#: Dipakai untuk membuktikan polimorfismenya: seluruh class ini bisa
#: diperlakukan sama persis walau isinya berbeda jauh.
SEMUA_LAPORAN = (
    LaporanServis,
    LaporanPendapatan,
    LaporanStok,
    LaporanMekanik,
    LaporanPembelian,
)
