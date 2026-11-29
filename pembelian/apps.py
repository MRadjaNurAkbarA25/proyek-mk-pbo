from django.apps import AppConfig


class PembelianConfig(AppConfig):
    name = 'pembelian'

    def ready(self):
        from accounts.notifikasi import daftarkan_pemberi
        from pembelian.context_processors import pembelian_draf
        daftarkan_pemberi(pembelian_draf)
