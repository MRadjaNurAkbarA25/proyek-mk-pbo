"""FR-34: pencocokan teks chatbot FAQ, fungsi murni tanpa database.

Urutan: normalisasi -> frasa -> buang kata umum -> sinonim -> stemming -> koreksi ketik -> skor mirip IDF.
"""

from __future__ import annotations

import difflib
import math
import re
from collections.abc import Callable, Mapping, Sequence, Set as AbstractSet
from dataclasses import dataclass
from types import MappingProxyType
from typing import Generic, Literal, TypeVar

T = TypeVar("T")

# ---- 1. normalisasi --------------------------------------------------------
_GABUNG: tuple[tuple[str, str], ...] = (
    (r"\be ?wallet\b", "ewallet"),
    (r"\be ?money\b", "emoney"),
    (r"\bsign ?up\b", "signup"),
    (r"\blog ?in\b", "login"),
    (r"\b(no|nmr|nomor|nomer) ?(hp|telp|telpon|telepon|tlp|wa|whatsapp)\b", "nohp"),
)


def normalisasi(teks: str | None) -> str:
    hasil = re.sub(r"[^\w]+", " ", (teks or "").lower()).replace("_", " ")
    for pola, ganti in _GABUNG:
        hasil = re.sub(pola, ganti, hasil)
    return " ".join(hasil.split())


# ---- 2. frasa -> satu token (sebelum kata dipecah) --------------------------
# Kata penyusun frasa tidak ikut dihitung lagi: "home service" tidak boleh
# menyumbang skor ke FAQ servis bengkel.
FRASA: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "home_service": (
        "home service", "homeservice", "home servis", "home servise", "home serpis", "home srvis",
        "servis panggilan", "service panggilan", "servis ke rumah", "service ke rumah",
        "servis di rumah", "service di rumah", "servis rumah", "panggil mekanik",
        "panggilan mekanik", "mekanik datang", "mekanik ke rumah", "mekanik dateng",
    ),
    "sandi": ("kata sandi", "kata kunci akun", "password", "passwd", "pasword", "pw", "sandi"),
    "nopol": (
        "nomor polisi", "nomer polisi", "no polisi", "plat nomor", "plat nomer", "pelat nomor",
        "nomor plat", "plat", "pelat", "nopol",
    ),
    "qris": (
        "scan qr", "kode qr", "qr code", "qrcode", "qris", "emoney", "ewallet",
        "dana", "ovo", "gopay", "shopeepay", "linkaja",
    ),
    "daftar_harga": (
        "daftar harga", "list harga", "price list", "pricelist", "harga layanan",
        "harga jasa", "tarif layanan",
    ),
    "durasi": ("berapa lama", "brp lama", "brapa lama", "berapa jam", "brp jam"),
    "terima_kasih": (
        "terima kasih", "terimakasih", "trima kasih", "makasih", "makasi", "mksh",
        "thanks", "thank you", "thx", "tengkyu", "trims", "tq",
    ),
})
_FRASA_URUT: tuple[tuple[str, str], ...] = tuple(
    sorted(
        ((f, t) for t, daftar in FRASA.items() for f in daftar),
        key=lambda pasangan: (-len(pasangan[0]), pasangan[0]),
    )
)
_POLA_FRASA: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"\b{re.escape(f)}\b"), t) for f, t in _FRASA_URUT
)


def ganti_frasa(teks: str) -> str:
    for pola, t in _POLA_FRASA:
        teks = pola.sub(f" {t} ", teks)
    return " ".join(teks.split())


# ---- 3. kata umum dan kata tanya ------------------------------------------
KATA_UMUM: frozenset[str] = frozenset({
    "saya", "aku", "gue", "gw", "sy", "kami", "kita", "anda", "kamu", "yang", "yg", "di", "ke", "dari",
    "dan", "atau", "apa", "apakah", "bisa", "bs", "bisakah", "dapat", "gak", "ga", "gk", "nggak",
    "ngga", "enggak", "tidak", "tdk", "tak", "mau", "ingin", "pengen", "pingin", "dong", "donk", "sih",
    "ya", "iya", "yah", "kak", "kakak", "min", "mimin", "gan", "bang", "mas", "mbak", "pak", "bu",
    "halo", "hai", "hi", "hello", "hallo", "pagi", "siang", "sore", "malam", "permisi", "selamat",
    "assalamualaikum", "ini", "itu", "ada", "adalah", "untuk", "buat", "dengan", "pada", "juga",
    "aja", "saja", "kok", "deh", "nih", "tuh", "tolong", "mohon", "please", "pls",
    "gitu", "begitu", "jadi", "karena", "krn", "kalau", "kalo", "klo", "jika", "bila",
    "terus", "trus", "lalu", "banget", "bgt", "sekali",
    "nya", "si", "pakai", "pake", "via", "lewat", "soal", "tentang", "mengenai", "banyak", "kah",
    "lah", "punya", "boleh", "akan", "harus", "perlu", "seperti", "semua", "sama", "baru", "oke",
    "terima_kasih",
})
# "cara" ikut sebagai sinyal lemah: membedakan "cara pesan" dari "setelah pesan".
KATA_TANYA: frozenset[str] = frozenset({"berapa", "kapan", "bagaimana", "dimana", "kenapa", "cara"})
BOBOT_KATA_TANYA: float = 0.3

# ---- 4. sinonim dan ejaan tidak baku -> kata dasar --------------------------
_SINONIM_KELOMPOK: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "servis": ("service", "servise", "serpis", "srvis", "servic", "servs", "srv"),
    "bayar": ("byr", "bayaran", "pembayran", "pay", "payment"),
    "batal": ("cancel", "cancle", "cansel", "batalin", "dibatalin", "hangus"),
    "berapa": ("brp", "brapa", "berapakah"),
    "kapan": ("kpn", "kapankah"),
    "bagaimana": ("gmn", "gimana", "bgmn", "gmna", "gimn", "bagaimanakah"),
    "dimana": ("dmn", "mana", "dimanakah"),
    "kenapa": ("knp", "napa", "mengapa", "kenapakah"),
    "cara": ("caranya", "carane", "gmana"),
    "motor": ("mtr", "montor", "sepeda"),
    "mobil": ("mbl", "oto"),
    "oli": ("oil", "olie"),
    "akun": ("account", "acount", "akn"),
    "daftar": ("regis", "register", "registrasi", "signup", "daftarkan", "pendaftaran"),
    "login": ("signin", "masuk"),
    "transfer": ("tf", "trf", "transfr", "trasfer"),
    "tunai": ("cash", "kes", "cas", "kontan"),
    "nota": ("struk", "kwitansi", "kuitansi", "invoice", "resi"),
    "ubah": ("ganti", "edit", "rubah", "update", "perbarui", "koreksi", "betulkan", "benerin"),
    "hapus": ("delete", "hps", "apus", "buang", "remove"),
    "tambah": ("add", "tmbh", "nambah", "bertambah"),
    "mekanik": ("montir", "teknisi", "mekanic", "mechanic", "mekanis"),
    "kendaraan": ("kndaraan", "kenderaan", "ranmor", "kendaraannya"),
    "whatsapp": ("wa", "whatsap", "watsap", "wasap", "wa'an"),
    "kontak": ("hubungi", "menghubungi", "telepon", "telpon", "nelpon", "nohp", "hp", "telp"),
    "harga": ("tarif", "hrg"),
    "biaya": ("ongkos", "byaya"),
    "lama": ("lma", "lamaa"),
    "foto": ("poto", "photo", "gambar"),
    "profil": ("profile", "propil"),
    "setuju": ("acc", "approve", "setujui", "menyetujui", "persetujuan"),
    "diagnosis": ("diagnosa", "diagnose"),
    "pesan": ("memesan", "pesanan", "booking", "order"),
    "ajukan": ("ajuan", "pengajuan", "mengajukan"),
    "tunggu": ("menunggu", "nunggu", "tunggu"),
    "kirim": ("mengirim", "ngirim", "kirimkan", "upload", "unggah", "mengunggah"),
    "terima": ("menerima", "nerima", "diterima"),
    "tolak": ("menolak", "penolakan", "reject", "ditolak"),
    "periksa": ("diperiksa", "memeriksa", "pemeriksaan", "cek", "check", "verifikasi", "diverifikasi"),
    "pantau": ("memantau", "lacak", "track", "tracking", "monitor"),
    "kerja": ("pengerjaan", "dikerjakan", "mengerjakan", "dikerjain"),
    "datang": ("kedatangan", "dateng", "tiba", "sampai"),
    "tanya": ("bertanya", "nanya", "pertanyaan", "menanyakan"),
    "lihat": ("liat", "melihat", "dilihat"),
    "selesai": ("kelar", "beres", "rampung"),
    "rumah": ("rmh",),
    "bengkel": ("bengkelnya", "workshop"),
    "sparepart": ("spare", "part", "suku", "onderdil", "parts"),
    "lanjut": ("lanjutkan", "dilanjut", "dilanjutkan", "melanjutkan"),
    "lokasi": ("daerah", "wilayah", "area", "jangkauan"),
    "alamat": ("almt",),
    "jam": ("pukul",),
    "status": ("stat", "keadaan"),
    "setelah": ("sesudah", "sudah", "udah", "udh", "sdh", "habis", "abis", "sehabis"),
    "lagi": ("ulang", "kembali"),
})
SINONIM: Mapping[str, str] = MappingProxyType({
    kata: dasar for dasar, daftar in _SINONIM_KELOMPOK.items() for kata in daftar
})

# ---- 5. stemming ringan -----------------------------------------------------
AWALAN: tuple[str, ...] = (
    "meng", "meny", "mem", "men", "me", "peng", "peny", "pem", "pen", "per", "pe", "ber", "di",
)
AKHIRAN: tuple[str, ...] = ("kan", "an", "i")
PARTIKEL: tuple[str, ...] = ("nya", "lah", "kah")
SISA_MIN: int = 4
# Kata dasar yang kebetulan mirip berimbuhan; jangan dipotong.
TIDAK_DISTEM: frozenset[str] = frozenset({
    "mekanik", "metode", "menit", "menu", "merek", "merk", "pesan", "periksa", "perlu", "pelanggan",
    "kendaraan", "layanan", "diagnosis", "dian", "bengkel", "berapa", "cara", "persen", "pemilik", "ganti",
    "tunai", "selesai", "pakai", "hari", "mulai", "sampai", "kunci", "beli", "isi", "dimana", "transfer",
    "bulan", "jalan", "dengan", "pertama", "bertanya", "tanya", "perbaikan", "teknisi", "sparepart",
    "sandi", "rantai", "aki", "ban", "rem", "oli", "durasi", "status", "nota", "login", "akun",
    "lokasi", "alamat", "profil", "foto", "harga", "biaya", "datang", "terima", "tolak", "motor",
    "mobil", "rumah", "panggilan", "pengajuan", "percobaan", "pindai", "bukti", "setelah", "lagi",
})


def akar(kata: str) -> str:
    """Buang satu awalan dan satu akhiran bila sisanya masih >= 4 huruf."""
    if kata in TIDAK_DISTEM or "_" in kata or not kata.isalpha():
        return kata
    for awal in AWALAN:
        if kata.startswith(awal) and len(kata) - len(awal) >= SISA_MIN:
            kata = kata[len(awal):]
            break
    for akhir in PARTIKEL:
        if kata.endswith(akhir) and len(kata) - len(akhir) >= SISA_MIN:
            kata = kata[:-len(akhir)]
            break
    if kata in TIDAK_DISTEM:
        return kata
    for akhir in AKHIRAN:
        if kata.endswith(akhir) and len(kata) - len(akhir) >= SISA_MIN:
            return kata[:-len(akhir)]
    return kata


def kata_dasar(kata: str) -> str:
    """Sinonim dulu, lalu stemming, lalu sinonim lagi untuk hasil stemming."""
    if kata in SINONIM:
        return SINONIM[kata]
    hasil = akar(kata)
    return SINONIM.get(hasil, hasil)


# ---- 6. token dan salah ketik ---------------------------------------------
PANJANG_MIN_KOREKSI: int = 5
BATAS_MIRIP: float = 0.8


def _koreksi(mentah: str, dasar: str, kosakata: AbstractSet[str]) -> str:
    if dasar in kosakata or dasar in KATA_TANYA or len(mentah) < PANJANG_MIN_KOREKSI:
        return dasar
    for calon in (mentah, dasar):
        cocok = difflib.get_close_matches(calon, kosakata, n=1, cutoff=BATAS_MIRIP)
        if cocok:
            return cocok[0]
    return dasar


def token(teks: str | None, kosakata: AbstractSet[str] | None = None) -> list[str]:
    """Token bermakna dari `teks`, urut tanpa dobel; dengan `kosakata`, salah ketik >= 5 huruf dikoreksi."""
    hasil: list[str] = []
    sudah_ada: set[str] = set()
    for mentah in ganti_frasa(normalisasi(teks)).split():
        if mentah in KATA_UMUM:
            continue
        dasar = kata_dasar(mentah)
        if dasar in KATA_UMUM:
            continue
        if kosakata:
            dasar = _koreksi(mentah, dasar, kosakata)
        if dasar not in sudah_ada:
            sudah_ada.add(dasar)
            hasil.append(dasar)
    return hasil


# ---- 7. sapaan, terima kasih, skor, dan peringkat generik -------------------
SAPAAN: frozenset[str] = frozenset({
    "halo", "hai", "hi", "hello", "hallo", "pagi", "siang", "sore", "malam", "permisi",
    "selamat", "assalamualaikum", "salam", "hey", "hei", "p",
})
_PANGGILAN: frozenset[str] = frozenset({
    "kak", "kakak", "min", "mimin", "gan", "bang", "mas", "mbak", "pak", "bu", "ya", "admin", "banyak",
})

JenisSapaan = Literal["sapaan", "terima_kasih"]


def jenis_sapaan(teks: str | None) -> JenisSapaan | None:
    """"sapaan" / "terima_kasih" bila ketikan HANYA itu; selain itu None."""
    kata = ganti_frasa(normalisasi(teks)).split()
    if not kata:
        return None
    himpunan_kata = set(kata)
    if "terima_kasih" in himpunan_kata and himpunan_kata <= {"terima_kasih"} | _PANGGILAN | SAPAAN:
        return "terima_kasih"
    if himpunan_kata & SAPAAN and himpunan_kata <= SAPAAN | _PANGGILAN:
        return "sapaan"
    return None


BOBOT_PERTANYAAN: float = 1.0
BOBOT_KATA_KUNCI: float = 0.8
CAKUPAN_MIN: float = 0.4   # bagian dari bobot ketikan yang harus dikenali FAQ itu


def _bobot(t: str, idf: dict[str, float], idf_maks: float) -> float:
    return idf.get(t, idf_maks) * (BOBOT_KATA_TANYA if t in KATA_TANYA else 1.0)


def nilai(teks: str, dokumen: Sequence[tuple[str, str]]) -> list[float]:
    """Skor tiap dokumen untuk `teks` (mirip IDF); 0.0 bila tidak layak.

    Kata yang tidak dikenal FAQ ikut menambah penyebut, jadi ketikan yang tidak nyambung ditolak.
    """
    dok: list[tuple[set[str], set[str]]] = [
        (set(token(p)), set(token(k))) for p, k in dokumen
    ]
    kosakata: set[str] = set().union(*(a | b for a, b in dok)) if dok else set()
    q = token(teks, kosakata)
    if not q or not dok:
        return [0.0] * len(dok)

    n = len(dok)
    idf: dict[str, float] = {}
    for t in kosakata:
        df = sum(1 for a, b in dok if t in a or t in b)
        idf[t] = 1 + math.log(n / df)
    idf_maks = 1 + math.log(n + 1)
    total = sum(_bobot(t, idf, idf_maks) for t in q)

    hasil: list[float] = []
    for tanya, kunci in dok:
        skor = 0.0
        for t in q:
            if t in tanya:
                skor += _bobot(t, idf, idf_maks) * BOBOT_PERTANYAAN
            elif t in kunci:
                skor += _bobot(t, idf, idf_maks) * BOBOT_KATA_KUNCI
        # Hanya kata tanya yang cocok tidak cukup ("berapa" saja).
        isi = any(t in tanya or t in kunci for t in q if t not in KATA_TANYA)
        hasil.append(round(skor, 4) if isi and skor / total >= CAKUPAN_MIN else 0.0)
    return hasil


RASIO_YAKIN: float = 1.4


def yakin(skor_urut: Sequence[float]) -> bool:
    """Skor teratas jelas unggul dari yang kedua."""
    if not skor_urut:
        return False
    return len(skor_urut) == 1 or skor_urut[0] >= RASIO_YAKIN * skor_urut[1]


@dataclass(frozen=True)
class HasilSkor(Generic[T]):
    """Pasangan generik antara kandidat bertipe `T` dan skor kecocokannya."""

    item: T
    skor: float


def peringkat_cocok(
    teks: str,
    kandidat: Sequence[T],
    ekstrak_dokumen: Callable[[T], tuple[str, str]],
) -> list[HasilSkor[T]]:
    """Nilai koleksi kandidat bertipe `T`, saring skor > 0, dan urutkan tertinggi ke terendah.

    Memakai indeks asal sebagai pemecah seri agar urutan selalu deterministik
    meskipun `T` tidak mengimplementasikan perbandingan `<`.
    """
    dokumen: list[tuple[str, str]] = [ekstrak_dokumen(item) for item in kandidat]
    skor_semua = nilai(teks, dokumen)
    bernilai: list[tuple[int, HasilSkor[T]]] = [
        (indeks, HasilSkor(item=item, skor=skor))
        for indeks, (item, skor) in enumerate(zip(kandidat, skor_semua))
        if skor > 0
    ]
    bernilai.sort(key=lambda entri: (-entri[1].skor, entri[0]))
    return [hasil for _, hasil in bernilai]
