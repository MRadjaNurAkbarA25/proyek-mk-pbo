"""Registri penyedia badge; fitur mendaftarkan angka tanpa diimpor accounts."""

_PEMBERI_ANGKA = []


def daftarkan_pemberi(pemberi):
    """Daftarkan context provider idempoten saat app siap."""
    if pemberi not in _PEMBERI_ANGKA:
        _PEMBERI_ANGKA.append(pemberi)
    return pemberi


def angka_badge(request):
    hasil = {}
    for pemberi in tuple(_PEMBERI_ANGKA):
        hasil.update(pemberi(request))
    return hasil
