from django.apps import AppConfig


class MekanikConfig(AppConfig):
    name = 'mekanik'

    def ready(self):
        from accounts.notifikasi import daftarkan_pemberi
        from mekanik.context_processors import pesan_pelanggan
        daftarkan_pemberi(pesan_pelanggan)
