from django.apps import AppConfig


class KasirConfig(AppConfig):
    name = 'kasir'

    def ready(self):
        from accounts.notifikasi import daftarkan_pemberi
        from kasir.context_processors import pengajuan_menunggu
        daftarkan_pemberi(pengajuan_menunggu)
