from django.apps import AppConfig


class SparepartConfig(AppConfig):
    name = 'sparepart'

    def ready(self):
        from accounts.notifikasi import daftarkan_pemberi
        from sparepart.context_processors import stok_kritis
        daftarkan_pemberi(stok_kritis)
