from django.apps import AppConfig


class PembayaranConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pembayaran"

    def ready(self):
        from accounts.notifikasi import daftarkan_pemberi
        from pembayaran.context_processors import bukti_menunggu
        daftarkan_pemberi(bukti_menunggu)
