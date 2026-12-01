from django.apps import AppConfig


class PelangganConfig(AppConfig):
    name = 'pelanggan'

    def ready(self):
        from accounts.notifikasi import daftarkan_pemberi
        from pelanggan.context_processors import kabar_pelanggan
        daftarkan_pemberi(kabar_pelanggan)
