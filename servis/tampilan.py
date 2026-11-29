"""Fungsi presentasi untuk status dan total transaksi servis.

Modul ini hanya membentuk nilai tampilan; aturan perubahan status dan total
biaya tetap menjadi tanggung jawab model TransaksiServis.
"""
from .models import StatusAkhir, TotalTampil


def status_tampil(transaksi, untuk_pelanggan=False):
    """Bentuk label status dari sudut pandang staf atau pelanggan."""
    pilih = lambda staf, pelanggan, nada: StatusAkhir(pelanggan if untuk_pelanggan else staf, nada)
    T = type(transaksi)
    if transaksi.status == T.STATUS_DIBATALKAN:
        return StatusAkhir("Dibatalkan", "gagal")
    if transaksi.status == T.STATUS_SELESAI:
        if transaksi.sudah_dibayar:
            return StatusAkhir("Selesai · Lunas", "selesai")
        if transaksi.bukti_bayar_diperiksa:
            return pilih("Selesai · Menunggu verifikasi bayar", "Selesai · Bukti sedang diperiksa", "menunggu")
        return StatusAkhir("Selesai · Belum dibayar", "gagal")
    if transaksi.status == T.STATUS_MENUNGGU_KONFIRMASI_MEKANIK:
        return StatusAkhir("Menunggu mekanik menerima", "menunggu")
    if transaksi.status == T.STATUS_MENUNGGU_KONFIRMASI:
        return pilih("Menunggu persetujuan pelanggan", "Menunggu persetujuan Anda", "menunggu")
    if transaksi.menunggu_kedatangan:
        return pilih("Menunggu kendaraan tiba", "Menunggu kendaraan Anda tiba", "menunggu")
    if transaksi.status == T.STATUS_DIKERJAKAN:
        return StatusAkhir("Sedang dikerjakan", "proses")
    if transaksi.mekanik_id is None:
        return StatusAkhir("Menunggu mekanik", "menunggu")
    if transaksi.tipe_layanan == T.TIPE_HOME_SERVICE:
        return pilih("Ditangani mekanik di lokasi", "Ditangani mekanik di lokasi Anda", "proses")
    return pilih("Diperiksa mekanik", "Sedang diperiksa mekanik", "proses")


def total_tampil(transaksi):
    """Bentuk total biaya yang sesuai untuk status transaksi."""
    T = type(transaksi)
    if transaksi.status == T.STATUS_DIBATALKAN:
        return TotalTampil(None, "")
    if transaksi.status == T.STATUS_SELESAI:
        return TotalTampil(transaksi.total_biaya, "")
    if transaksi.status == T.STATUS_DIKERJAKAN:
        return TotalTampil(transaksi.total_biaya, "sementara")
    return TotalTampil(None, "Dihitung setelah diagnosis")
