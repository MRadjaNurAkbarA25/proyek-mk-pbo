"""Kebijakan pembayaran yang berubah terpisah dari penyimpanan model."""


def pencatat_cash_sah(transaksi, user):
    """Servis bengkel dicatat kasir; home service oleh mekanik penanggung jawab."""
    from servis.models import TransaksiServis
    if transaksi.tipe_layanan == TransaksiServis.TIPE_HOME_SERVICE:
        return bool(transaksi.mekanik_id) and transaksi.mekanik.user_id == user.pk
    return getattr(user, "role", None) == "KASIR"
