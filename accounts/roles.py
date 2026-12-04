"""Pemeriksaan role yang digunakan lintas aplikasi."""


def punya_role(pengguna, *roles):
    """True jika pengguna terautentikasi dan memiliki salah satu role."""
    if not pengguna or not getattr(pengguna, "is_authenticated", False):
        return False
    return bool(getattr(pengguna, "is_superuser", False) or getattr(pengguna, "role", None) in roles)
