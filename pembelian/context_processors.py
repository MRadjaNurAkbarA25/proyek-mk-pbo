"""Badge Pembelian (jumlah draf) di menu admin."""

from .models import PembelianSparepart


def pembelian_draf(request):
    pengguna = getattr(request, "user", None)
    if not (pengguna and pengguna.is_authenticated):
        return {}
    from accounts.roles import punya_role
    if not punya_role(pengguna, "ADMIN"):
        return {}
    return {"jumlah_pembelian_draf": PembelianSparepart.draf().count()}
