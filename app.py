import streamlit as st
import pandas as pd
import geopandas as gpd
import plotly.express as px
import json
import streamlit.components.v1 as components
from io import BytesIO

# =========================================================
# KONFIGURASI HALAMAN
# =========================================================

st.set_page_config(
    page_title="Dashboard Klasterisasi Wilayah 3T",
    page_icon="📍",
    layout="wide"
)

# =========================================================
# KONSTANTA TAMPILAN (ubah di sini kalau ingin menyesuaikan)
# =========================================================

FONT = "Plus Jakarta Sans, Arial, sans-serif"

# Tinggi komponen (px). Kalau layar kamu masih terpotong di bawah, kecilkan
# angkanya; kalau masih banyak ruang kosong di bawah, besarkan.
TINGGI_PETA = 345      # peta (baris pertama, lebar penuh)
TINGGI_BAWAH = 285     # pie dan radar (baris kedua)
TINGGI_TABEL = 170     # tabel (baris ketiga)
ZOOM_PETA = 3.6        # zoom awal peta (kecil = lebih jauh)

# Pop-up noise (DBSCAN): sebuah indikator dianggap menyimpang jika nilainya
# berjarak minimal sekian simpangan baku dari rata-rata seluruh kabupaten 3T.
AMBANG_OUTLIER = 1.5
MAKS_INDIKATOR_POPUP = 3   # paling banyak berapa indikator yang ditampilkan

# Nama indikator yang tampil di pop-up & penjelasan: (label, satuan)
# Ubah di sini kalau ingin menyesuaikan nama atau satuannya.
LABEL_INDIKATOR = {
    "AHH": ("AHH", "Tahun"),
    "AMH": ("AMH", "%"),
    "TPAK": ("TPAK", "%"),
    "TPT": ("TPT", "%"),
    "Kemiskinan": ("Penduduk Miskin", "%"),
    "Pertumbuhan_Ekonomi": ("Pertumbuhan Ekonomi", "%"),
}

# Palet warna yang sengaja dibuat berbeda jauh satu sama lain
WARNA = {
    "Klaster 0": "#2563EB",   # biru
    "Klaster 1": "#F59E0B",   # kuning/oranye
    "Klaster 2": "#10B981",   # hijau
    "Noise": "#E11D48",       # merah
    "Konflik": "#374151",     # abu gelap
    "Bukan wilayah 3T": "#D9DEE6",
}

# Warna badge klaster di tabel: (background, teks)
BADGE = {
    -1: ("#FFE4E9", "#BE123C"),
    0: ("#DBEAFE", "#1D4ED8"),
    1: ("#FEF3C7", "#B45309"),
    2: ("#D1FAE5", "#047857"),
}

# Silhouette Score tiap metode (ditampilkan 4 angka di belakang koma).
# Untuk GMM, angka diambil dari GMM Optimal (K=2, Diag, reg=0.001).
# Ubah di sini kalau angkanya diperbarui.
SILHOUETTE = {
    "K-Means": (0.3222, "Evaluasi model"),
    "DBSCAN": (0.3132, "Non-noise"),
    "GMM": (0.3084, "Evaluasi model"),
}

# Keterangan tiap klaster, ditampilkan di samping label legenda peta,
# misalnya: "Klaster 0 (Wilayah dengan Kondisi Sosial Ekonomi ...)".
# Nama klaster aslinya (Klaster 0, Klaster 1, dst.) tidak diubah.
KETERANGAN_KLASTER = {
    "K-Means": {
        "Klaster 0": "Wilayah dengan Kondisi Sosial Ekonomi Relatif Lebih Baik",
        "Klaster 1": "Wilayah dengan Dimensi Pertumbuhan Ekonomi Sangat Menonjol",
        "Klaster 2": "Wilayah dengan Kondisi Sosial Ekonomi Lebih Relatif Rendah",
    },
    "DBSCAN": {
        "Klaster 0": "Wilayah dengan Kondisi Sosial Ekonomi Relatif Lebih Baik",
        "Klaster 1": "Wilayah dengan Kondisi Sosial Ekonomi Relatif Lebih Rendah",
        "Noise": "Wilayah yang Tidak Tergabung dalam Klaster Substantif",
    },
    "GMM": {
        "Klaster 0": "Kelompok Mayoritas Wilayah 3T",
        "Klaster 1": "Wilayah dengan Pertumbuhan Ekonomi Sangat Menonjol",
    },
}


def nama_klaster(x):
    return "Noise" if int(x) == -1 else f"Klaster {int(x)}"


def hex_ke_rgba(hex_warna, alpha):
    h = hex_warna.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def svg_ikon(isi, warna):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
        f'viewBox="0 0 24 24" fill="none" stroke="{warna}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">{isi}</svg>'
    )


# Ikon garis sederhana (gaya Feather)
IKON_PETA = (
    '<polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/>'
    '<line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/>'
)
IKON_KLASTER = (
    '<circle cx="7" cy="8" r="3"/><circle cx="17" cy="9" r="3"/>'
    '<circle cx="12" cy="17" r="3"/>'
)
IKON_NOISE = (
    '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 '
    '3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/>'
    '<line x1="12" y1="17" x2="12.01" y2="17"/>'
)
IKON_METODE = (
    '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/>'
    '<line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/>'
    '<line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/>'
    '<line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/>'
    '<line x1="17" y1="16" x2="23" y2="16"/>'
)

# Ikon tambahan untuk KPI metrik evaluasi
IKON_SILHOUETTE = (
    '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/>'
    '<circle cx="12" cy="12" r="2"/>'
)

# =========================================================
# CUSTOM STYLE
# =========================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, .stApp, [data-testid="stMarkdownContainer"], input, textarea {
    font-family: 'Plus Jakarta Sans', sans-serif;
}

/* Pastikan ikon bawaan Streamlit tetap tampil sebagai ikon */
[data-testid="stIconMaterial"], span[class*="material"] {
    font-family: "Material Symbols Rounded", "Material Icons" !important;
}

.stApp {
    background-color: #F5F8FC;
}

/* ===== KUNCI 1 HALAMAN: tidak bisa scroll ke samping maupun ke bawah ===== */
html, body {
    overflow: hidden !important;
    height: 100vh;
    max-width: 100vw;
}
.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
section.main {
    overflow: hidden !important;
    max-width: 100vw;
    height: 100vh;
}

#MainMenu, footer, .stAppDeployButton {display: none !important;}
header[data-testid="stHeader"] {background: transparent;}

.block-container {
    max-width: 100%;
    padding-top: 2.6rem;
    padding-bottom: 0.4rem;
    padding-left: 1.6rem;
    padding-right: 1.6rem;
}

/* ================= SIDEBAR ================= */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0A1A33 0%, #0E2447 100%);
    border-right: 1px solid #1B3358;
}

/* Warna putih HANYA untuk label & teks sidebar (bukan isi kotak dropdown) */
[data-testid="stSidebar"] [data-testid="stWidgetLabel"],
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] *,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] label p {
    color: #FFFFFF !important;
    font-weight: 600;
    font-size: 0.88rem;
}

[data-testid="stSidebar"] hr {
    border-color: #223A60;
    margin: 1.4rem 0;
}

/* Jarak antarkomponen sidebar dibuat lega karena ruang sidebar masih luas */
[data-testid="stSidebarUserContent"] {
    padding-top: 1.6rem;
}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
    gap: 1.1rem;
}

/* Tombol buka/tutup sidebar harus selalu terlihat */
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarCollapseButton"] * {
    visibility: visible !important;
    opacity: 1 !important;
    color: #FFFFFF !important;
}
[data-testid="stExpandSidebarButton"],
[data-testid="stExpandSidebarButton"] *,
[data-testid="collapsedControl"],
[data-testid="collapsedControl"] * {
    visibility: visible !important;
    opacity: 1 !important;
    color: #0F2747 !important;
}

.side-brand {
    display: flex;
    align-items: center;
    gap: 12px;
}
.side-brand .pin {font-size: 1.7rem; line-height: 1;}
.side-brand .txt {
    font-weight: 800;
    font-size: 0.98rem;
    line-height: 1.25;
    letter-spacing: 0.3px;
    color: #FFFFFF;
}
.side-heading {
    font-weight: 700;
    font-size: 0.85rem;
    letter-spacing: 1.2px;
    color: #FFFFFF;
    margin: 0 0 10px 0;
}
.side-text {
    font-size: 0.92rem;
    line-height: 1.7;
    color: #CBD5E1;
}
.side-text b {color: #FFFFFF;}
.side-accent {
    font-weight: 700;
    color: #4DA3FF;
    font-size: 0.9rem;
}
.side-box {
    border: 1px solid #2D4670;
    border-radius: 10px;
    padding: 10px 12px;
    font-size: 0.86rem;
    line-height: 1.5;
    color: #CBD5E1;
    background: rgba(255, 255, 255, 0.03);
    margin-top: 6px;
}

/* Kotak dropdown: latar putih, teks biru tua (terbaca jelas) */
[data-testid="stSidebar"] [data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
    border-radius: 8px !important;
}
[data-testid="stSidebar"] [data-baseweb="select"] *,
[data-testid="stSidebar"] [data-testid="stSelectbox"] div[data-baseweb] * {
    color: #17365D !important;
    -webkit-text-fill-color: #17365D !important;
    opacity: 1 !important;
    font-weight: 600;
}
[data-testid="stSidebar"] [data-baseweb="select"] svg {
    fill: #17365D !important;
}

/* Daftar pilihan dropdown */
div[data-baseweb="popover"] li[role="option"],
div[data-baseweb="popover"] li[role="option"] * {
    color: #17365D !important;
    -webkit-text-fill-color: #17365D !important;
}
div[data-baseweb="popover"] li[role="option"]:hover {
    background-color: #EAF2FA !important;
}

/* ================= JUDUL & KPI ================= */
.head-wrap {
    padding-bottom: 4px;
}
.judul-box {
    text-align: center;
    background: #FFFFFF;
    border: 1px solid #DCE5EF;
    border-top: 4px solid #2563EB;
    border-radius: 14px;
    padding: 8px 24px 7px 24px;
    box-shadow: 0 3px 12px rgba(15, 35, 60, 0.06);
}
.judul {
    font-size: 1.9rem;
    font-weight: 800;
    color: #0F2747;
    letter-spacing: -0.6px;
    line-height: 1.25;
}
.sub-judul {
    color: #475569;
    font-size: 1.02rem;
    margin-top: 2px;
    line-height: 1.4;
}

.kpi-grid {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: 10px;
    margin-top: 10px;
}
.kpi-card {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 12px;
    border-radius: 12px;
    border: 1px solid;
    height: 70px;
    box-sizing: border-box;
    min-width: 0;
}
.kpi-icon {
    width: 40px;
    height: 40px;
    min-width: 40px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
}
.kpi-value {
    font-size: 1.4rem;
    font-weight: 800;
    color: #0F2747;
    line-height: 1.1;
}
.kpi-label {
    font-size: 0.84rem;
    font-weight: 700;
    color: #1E293B;
    line-height: 1.3;
}
.kpi-label span {
    font-weight: 500;
    color: #64748B;
}

/* ================= KARTU / CONTAINER ================= */
div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #FFFFFF;
    border: 1px solid #E1E8F1 !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 10px rgba(15, 35, 60, 0.05);
    padding: 0.2rem 0.5rem;
}

.card-title {
    font-size: 1.22rem;
    font-weight: 700;
    color: #0F2747;
    line-height: 1.3;
    text-align: center;
    padding: 2px 0 6px 0;
    position: relative;
    z-index: 5;
}
.map-note {
    text-align: center;
    font-size: 0.8rem;
    color: #64748B;
    line-height: 1.35;
    padding: 0 12px 2px 12px;
}
.card-sub {
    font-weight: 500;
    font-size: 0.98rem;
    color: #64748B;
}

/* ================= PENJELASAN PROFIL KLASTER ================= */
.prof-wrap {
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 9px;
    padding-right: 6px;
}
.prof-note {
    font-size: 0.78rem;
    color: #64748B;
    font-style: italic;
    line-height: 1.3;
}
.prof-item {
    display: flex;
    align-items: flex-start;
    gap: 9px;
}
.prof-dot {
    width: 11px;
    height: 11px;
    min-width: 11px;
    border-radius: 50%;
    margin-top: 5px;
}
.prof-name {
    font-size: 0.88rem;
    font-weight: 700;
    color: #0F2747;
    line-height: 1.3;
}
.prof-name span {
    font-weight: 500;
    color: #64748B;
}
.prof-detail {
    font-size: 0.8rem;
    color: #475569;
    line-height: 1.35;
}

/* ================= TOMBOL DOWNLOAD ================= */
.stDownloadButton button,
[data-testid="stPopover"] button {
    background-color: #FFFFFF;
    color: #17365D;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    font-weight: 600;
    padding: 0.2rem 0.8rem;
    min-height: 0;
}
.stDownloadButton button:hover,
[data-testid="stPopover"] button:hover {
    background-color: #17365D;
    color: #FFFFFF;
    border-color: #17365D;
}

[data-testid="stDataFrame"] {
    border: 1px solid #E1E8F1;
    border-radius: 8px;
    overflow: hidden;
}

[data-testid="stVerticalBlock"] {
    gap: 0.5rem;
}
</style>
""", unsafe_allow_html=True)


# =========================================================
# MEMBACA DATA
# =========================================================

def _samakan_nama_kolom(df):
    """File data terbaru memakai kolom 'Provinsi' & 'Kabupaten' (huruf besar).
    Bagian kode lain memakai 'provinsi' & 'kabupaten', jadi disamakan di sini
    supaya kode lainnya tidak perlu diubah."""
    return df.rename(columns={"Provinsi": "provinsi", "Kabupaten": "kabupaten"})


@st.cache_data
def muat_data():
    # Metode GMM memakai hasil GMM Optimal (K=2, Diag, reg=0.001)
    return (
        _samakan_nama_kolom(pd.read_csv("data/kmeans_lengkap.csv")),
        _samakan_nama_kolom(pd.read_csv("data/dbscan_lengkap.csv")),
        _samakan_nama_kolom(pd.read_csv("data/gmm_optimal_lengkap.csv")),
    )


@st.cache_data
def muat_peta():
    return gpd.read_file("data/gadm41_IDN_2.json")


df_kmeans, df_dbscan, df_gmm = muat_data()

# =========================================================
# SIDEBAR
# =========================================================

st.sidebar.markdown(
    '<div class="side-brand"><div class="pin">📍</div>'
    '<div class="txt">HASIL KLASTERISASI<br>WILAYAH 3T</div></div>',
    unsafe_allow_html=True
)

st.sidebar.divider()
st.sidebar.markdown('<div class="side-heading">FILTER</div>', unsafe_allow_html=True)

metode = st.sidebar.selectbox(
    "Pilih Metode Klasterisasi",
    ["K-Means", "DBSCAN", "GMM"]
)

# Warna khusus per metode (menimpa palet dasar di atas).
# K-Means: Klaster 1 berwarna ungu. Badge di tabel ikut disesuaikan.
if metode == "K-Means":
    WARNA["Klaster 1"] = "#8B5CF6"
    BADGE[1] = ("#EDE9FE", "#6D28D9")

if metode == "K-Means":
    df_aktif = df_kmeans
elif metode == "DBSCAN":
    df_aktif = df_dbscan
else:
    df_aktif = df_gmm

# ---- Filter wilayah & klaster ----
# Wadah provinsi + kabupaten dibuat dulu supaya posisinya di atas filter
# klaster, tetapi isinya diisi setelah klaster dipilih, sehingga daftar
# provinsi/kabupaten otomatis menyesuaikan klaster yang dipilih.
wadah_wilayah = st.sidebar.container()

daftar_label_klaster = [
    nama_klaster(k)
    for k in sorted(df_aktif["Cluster"].unique(), key=lambda x: (x == -1, x))
]

klaster_pilih = st.sidebar.selectbox(
    "Pilih Klaster",
    ["Semua Klaster"] + daftar_label_klaster
)

data_filter_klaster = df_aktif.copy()

if klaster_pilih != "Semua Klaster":
    data_filter_klaster = data_filter_klaster[
        data_filter_klaster["Cluster"].apply(nama_klaster) == klaster_pilih
    ]

with wadah_wilayah:
    daftar_provinsi = ["Semua Provinsi"] + sorted(
        data_filter_klaster["provinsi"].dropna().unique().tolist()
    )

    provinsi_pilih = st.selectbox("Pilih Provinsi", daftar_provinsi)

    if provinsi_pilih == "Semua Provinsi":
        data_filter_kabupaten = data_filter_klaster.copy()
    else:
        data_filter_kabupaten = data_filter_klaster[
            data_filter_klaster["provinsi"] == provinsi_pilih
        ]

    daftar_kabupaten = ["Semua Kabupaten"] + sorted(
        data_filter_kabupaten["kabupaten"].dropna().unique().tolist()
    )

    kabupaten_pilih = st.selectbox("Pilih Kabupaten", daftar_kabupaten)

df_tampil = data_filter_kabupaten.copy()

if kabupaten_pilih != "Semua Kabupaten":
    df_tampil = df_tampil[df_tampil["kabupaten"] == kabupaten_pilih]

# ---- Informasi model & sumber data ----
st.sidebar.divider()
st.sidebar.markdown(
    '<div class="side-heading">INFORMASI MODEL</div>'
    f'<div class="side-text"><b>Metode aktif: {metode}</b></div>'
    '<div class="side-text" style="margin-top:6px;">Peta, grafik, dan '
    'tabel mengikuti metode serta filter wilayah yang dipilih.</div>',
    unsafe_allow_html=True
)

st.sidebar.divider()

st.sidebar.markdown(
    '<div class="side-heading">SUMBER DATA</div>'
    '<div class="side-text">• Badan Pusat Statistik (BPS), 2024.</div>'
    '<div class="side-text">• Peraturan Presiden Nomor 63 Tahun 2020 sebagai dasar penetapan daerah tertinggal.</div>'
    '<div class="side-text">• GADM 4.1 untuk batas administrasi Indonesia.</div>',
    unsafe_allow_html=True
)

st.sidebar.divider()

st.sidebar.markdown(
    f'<div class="side-box">ⓘ Wilayah 3T terdiri dari {len(df_aktif)} kabupaten '
    f'yang tersebar di {df_aktif["provinsi"].nunique()} provinsi di Indonesia.</div>',
    unsafe_allow_html=True
)

# =========================================================
# JUDUL + KPI (satu blok HTML supaya tidak saling menimpa)
# =========================================================

if df_tampil.empty:
    st.warning("Tidak ada kabupaten yang sesuai dengan filter yang dipilih.")
    st.stop()

jumlah_kabupaten = len(df_tampil)

jumlah_noise = (
    int((df_tampil["Cluster"] == -1).sum())
    if metode == "DBSCAN"
    else 0
)

jumlah_klaster = df_tampil.loc[
    df_tampil["Cluster"] != -1, "Cluster"
].nunique()


def kpi_card(ikon_svg, nilai, label, sub, bg, border, ikon_bg):
    return (
        f'<div class="kpi-card" style="background:{bg}; border-color:{border};">'
        f'<div class="kpi-icon" style="background:{ikon_bg};">{ikon_svg}</div>'
        f'<div><div class="kpi-value">{nilai}</div>'
        f'<div class="kpi-label">{label} <span>· {sub}</span></div></div></div>'
    )


nilai_silhouette, ket_silhouette = SILHOUETTE[metode]

kartu_kpi = (
    kpi_card(svg_ikon(IKON_PETA, "#2563EB"), jumlah_kabupaten,
             "Kabupaten", "Wilayah 3T", "#F3F7FE", "#D3E0F7", "#DCE8FB")
    + kpi_card(svg_ikon(IKON_KLASTER, "#7C3AED"), jumlah_klaster,
               "Klaster", "Terbentuk", "#F8F5FE", "#E1D6F7", "#EADFFB")
    + kpi_card(svg_ikon(IKON_NOISE, "#E11D48"), jumlah_noise,
               "Noise", "Kabupaten outlier", "#FFF5F6", "#FBD5DB", "#FFE1E6")
    + kpi_card(svg_ikon(IKON_METODE, "#D97706"), metode,
               "Metode Aktif", "Klasterisasi", "#FFF8EE", "#F8E0BC", "#FDEBD0")
    + kpi_card(svg_ikon(IKON_SILHOUETTE, "#0891B2"), f"{nilai_silhouette:.4f}",
               "Silhouette Score", ket_silhouette,
               "#F0FAFC", "#CBEAF1", "#D5F1F7")
)

st.markdown(
    '<div class="head-wrap">'
    '<div class="judul-box">'
    '<div class="judul">Dashboard Klasterisasi Wilayah 3T Indonesia</div>'
    f'<div class="sub-judul">Visualisasi Hasil Klasterisasi {len(df_aktif)} kabupaten '
    'Wilayah Tertinggal, Terdepan, dan Terluar (3T) di Indonesia</div>'
    '</div>'
    f'<div class="kpi-grid">{kartu_kpi}</div>'
    '</div>',
    unsafe_allow_html=True
)

# =========================================================
# DATA PETA
# =========================================================

gdf_peta = muat_peta().copy()


def normalisasi_nama(nama):
    return "".join(
        karakter.lower()
        for karakter in str(nama)
        if karakter.isalnum()
    )


gdf_peta["key_peta"] = gdf_peta["NAME_2"].apply(normalisasi_nama)

mapping_nama_khusus = {
    "musirawasutara": "musirawas",
    "pesisirbarat": "lampungbarat",
    "malaka": "belu",
    "kepulauantanimbar": "malukutenggarabarat",
    "pulautaliabu": "kepulauansula",
    "manokwariselatan": "manokwari",
    "pegununganarfak": "manokwari"
}

df_peta = df_tampil.copy()

df_peta["key_kabupaten"] = df_peta["kabupaten"].apply(normalisasi_nama)

df_peta["key_peta_tujuan"] = (
    df_peta["key_kabupaten"].replace(mapping_nama_khusus)
)


def tentukan_cluster_peta(labels):
    labels_unik = sorted(set(int(x) for x in labels))

    if len(labels_unik) > 1:
        return "Konflik"

    label = labels_unik[0]

    if label == -1:
        return "Noise"

    return f"Klaster {label}"


# ---------------------------------------------------------
# Keterangan pop-up (hover) peta
# ---------------------------------------------------------
indikator_popup = [
    "AHH", "AMH", "TPAK", "TPT",
    "Kemiskinan", "Pertumbuhan_Ekonomi"
]

# Rata-rata & simpangan baku seluruh kabupaten pada metode aktif
rata_indikator = df_aktif[indikator_popup].mean()
simpang_indikator = df_aktif[indikator_popup].std().replace(0, 1).fillna(1)


def indikator_menyimpang(baris):
    """Indikator yang paling menyimpang dari rata-rata seluruh kabupaten."""
    z = (baris[indikator_popup].astype(float) - rata_indikator) / simpang_indikator
    urut = z.abs().sort_values(ascending=False)

    terpilih = [v for v in urut.index if urut[v] >= AMBANG_OUTLIER]
    terpilih = terpilih[:MAKS_INDIKATOR_POPUP] or list(urut.index[:2])

    baris_teks = []
    for v in terpilih:
        arah = "tinggi" if z[v] > 0 else "rendah"
        baris_teks.append(
            f"• {LABEL_INDIKATOR[v][0]} {arah} "
            f"({float(baris[v]):.2f} vs rata-rata {rata_indikator[v]:.2f})"
        )
    return baris_teks


def warna_nama_klaster(label):
    return WARNA["Noise"] if label == -1 else WARNA.get(f"Klaster {label}", "#2563EB")


def blok_popup(baris):
    """Pop-up lengkap untuk satu kabupaten."""
    label = int(baris["Cluster"])

    bagian = [
        f"<b>{baris['kabupaten']}</b>",
        f"Provinsi {baris['provinsi']}",
        f'Klaster: <span style="color:{warna_nama_klaster(label)}">'
        f"<b>{nama_klaster(label)}</b></span>",
        "",
    ]

    for v in indikator_popup:
        nama, satuan = LABEL_INDIKATOR[v]
        bagian.append(f"{nama} ({satuan}): <b>{float(baris[v]):.2f}</b>")

    if label == -1:
        bagian.append("")
        bagian.append("<b>Terdeteksi noise (outlier) pada:</b>")
        bagian.extend(indikator_menyimpang(baris))

    return "<br>".join(bagian)


df_peta["Blok_Popup"] = df_peta.apply(blok_popup, axis=1)

def blok_ringkas(baris):
    """Versi padat (3 baris) untuk poligon yang mewakili beberapa kabupaten."""
    label = int(baris["Cluster"])
    nilai = [
        f"{LABEL_INDIKATOR[v][0]} {float(baris[v]):.2f}"
        for v in indikator_popup
    ]
    return (
        f"• <b>{baris['kabupaten']}</b> ({baris['provinsi']}) → "
        f'<span style="color:{warna_nama_klaster(label)}">'
        f"<b>{nama_klaster(label)}</b></span><br>"
        + " · ".join(nilai[:3]) + "<br>" + " · ".join(nilai[3:])
    )


df_peta["Baris_Ringkas"] = df_peta.apply(blok_ringkas, axis=1)

df_map = (
    df_peta
    .groupby("key_peta_tujuan")
    .agg(
        Kabupaten_Pada_Peta=("kabupaten", lambda x: ", ".join(x)),
        Cluster_Peta=("Cluster", tentukan_cluster_peta),
        Jumlah_Kab=("kabupaten", "count"),
        Blok_Popup=("Blok_Popup", lambda x: "<br><br>".join(x)),
        Baris_Ringkas=("Baris_Ringkas", lambda x: "<br>".join(x))
    )
    .reset_index()
)


def susun_popup(baris):
    # Satu poligon = satu kabupaten: tampilkan detail lengkap
    if baris["Jumlah_Kab"] == 1:
        return baris["Blok_Popup"]

    # Satu poligon mewakili beberapa kabupaten: tampilkan ringkasan klaster
    if baris["Cluster_Peta"] == "Konflik":
        judul = (
            "<b>Konflik klaster</b><br>"
            "Poligon ini mewakili beberapa kabupaten dengan klaster berbeda:"
        )
    else:
        judul = "<b>Poligon ini mewakili beberapa kabupaten:</b>"

    return judul + "<br>" + baris["Baris_Ringkas"]


df_map["Detail_Popup"] = df_map.apply(susun_popup, axis=1)
df_map = df_map.drop(columns=["Jumlah_Kab", "Blok_Popup", "Baris_Ringkas"])

gdf_map = gdf_peta.merge(
    df_map,
    left_on="key_peta",
    right_on="key_peta_tujuan",
    how="left"
).reset_index(drop=True)

gdf_map["Kategori_Peta"] = gdf_map["Cluster_Peta"].fillna("Bukan wilayah 3T")
gdf_map["Kabupaten_Pada_Peta"] = gdf_map["Kabupaten_Pada_Peta"].fillna("-")

# Pop-up untuk wilayah yang bukan 3T
gdf_map["Detail_Popup"] = gdf_map.apply(
    lambda b: b["Detail_Popup"]
    if isinstance(b["Detail_Popup"], str)
    else (
        f"<b>{b['NAME_2']}</b><br>Provinsi {b['NAME_1']}"
        "<br>Bukan wilayah 3T"
    ),
    axis=1
)

geojson_map = json.loads(gdf_map.to_json())

# Poligon besar sebagai "laut" berwarna biru muda
geojson_laut = {
    "type": "FeatureCollection",
    "features": [{
        "type": "Feature",
        "properties": {},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-180, -80], [180, -80], [180, 80], [-180, 80], [-180, -80]
            ]]
        }
    }]
}

fig_map = px.choropleth_map(
    gdf_map,
    geojson=geojson_map,
    locations=gdf_map.index.astype(str),
    featureidkey="id",
    color="Kategori_Peta",
    category_orders={
        "Kategori_Peta": [
            "Klaster 0", "Klaster 1", "Klaster 2",
            "Noise", "Konflik", "Bukan wilayah 3T"
        ]
    },
    color_discrete_map=WARNA,
    hover_name="NAME_2",
    hover_data={
        "Detail_Popup": True
    },
    center={"lat": -2.5, "lon": 118},
    zoom=ZOOM_PETA,
    map_style="white-bg",
    opacity=1
)

fig_map.update_traces(
    marker_line_color="#FFFFFF",
    marker_line_width=0.6,
    hovertemplate="%{customdata[0]}<extra></extra>"
)

# Tambahkan keterangan klaster pada label legenda peta
keterangan_klaster = KETERANGAN_KLASTER.get(metode, {})

fig_map.for_each_trace(
    lambda t: t.update(
        name=(
            f"{t.name} ({keterangan_klaster[t.name]})"
            if t.name in keterangan_klaster
            else t.name
        )
    )
)

fig_map.update_layout(
    autosize=True,
    margin=dict(l=0, r=0, t=0, b=0),
    hoverlabel=dict(
        bgcolor="#FFFFFF",
        bordercolor="#CBD5E1",
        align="left",
        font=dict(family=FONT, size=13, color="#1E293B")
    ),
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family=FONT, size=11, color="#334155"),
    legend=dict(
        title=dict(text=""),
        orientation="v",
        yanchor="bottom",
        y=0.03,
        xanchor="left",
        x=0.01,
        bgcolor="rgba(255,255,255,0.95)",
        bordercolor="#E2E8F0",
        borderwidth=1,
        font=dict(size=12)
    ),
    map=dict(
        bearing=0,
        pitch=0,
        layers=[dict(
            sourcetype="geojson",
            source=geojson_laut,
            type="fill",
            color="#CFE3F5",
            opacity=1,
            below="traces"
        )]
    )
)

# =========================================================
# BARIS 1: PETA (LEBAR PENUH)
# =========================================================

# Peta ditampilkan dalam halaman HTML sendiri supaya bisa punya tombol
# + / - dan tombol layar penuh (Esc atau klik ikon untuk keluar).
TEMPLATE_PETA = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');
html, body {
    margin: 0; padding: 0; background: transparent; overflow: hidden;
    font-family: 'Plus Jakarta Sans', Arial, sans-serif;
}
#wrap {
    position: relative; width: 100%; height: __TINGGI__px;
    background: #CFE3F5; overflow: hidden;
}
#wrap:fullscreen { height: 100vh !important; }
#wrap:-webkit-full-screen { height: 100vh !important; }
#peta { width: 100%; height: 100%; }
.ctrl {
    position: absolute; top: 10px; left: 10px; z-index: 20;
    display: flex; flex-direction: column;
    background: #FFFFFF; border-radius: 10px; overflow: hidden;
    box-shadow: 0 2px 8px rgba(15, 35, 60, 0.28);
}
.ctrl button {
    width: 36px; height: 36px; border: 0; padding: 0; cursor: pointer;
    background: #FFFFFF; color: #17365D; font-size: 22px; font-weight: 600;
    display: flex; align-items: center; justify-content: center;
}
.ctrl button + button { border-top: 1px solid #E2E8F0; }
.ctrl button:hover { background: #EAF2FA; }
.hint {
    position: absolute; top: 12px; left: 56px; z-index: 20; display: none;
    background: rgba(15, 39, 71, 0.88); color: #FFFFFF;
    font-size: 12px; padding: 6px 10px; border-radius: 8px;
}
#wrap:fullscreen .hint { display: block; }
#wrap:-webkit-full-screen .hint { display: block; }
</style>
</head>
<body>
<div id="wrap">
    __PLOT__
    <div class="ctrl">
        <button id="zin" title="Perbesar">+</button>
        <button id="zout" title="Perkecil">&minus;</button>
        <button id="fs" title="Layar penuh"></button>
    </div>
    <div class="hint">Tekan Esc atau klik ikon untuk keluar dari layar penuh</div>
</div>
<script>
(function () {
    var wrap = document.getElementById('wrap');
    var gd = document.getElementById('peta');
    var btnFs = document.getElementById('fs');
    var ZOOM_AWAL = __ZOOM__;
    var PUSAT_AWAL = {lat: -2.5, lon: 118};

    var SVG_AWAL = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">';
    var IKON_BESAR = SVG_AWAL + '<polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>';
    var IKON_KECIL = SVG_AWAL + '<polyline points="4 14 10 14 10 20"/><polyline points="20 10 14 10 14 4"/><line x1="14" y1="10" x2="21" y2="3"/><line x1="3" y1="21" x2="10" y2="14"/></svg>';
    btnFs.innerHTML = IKON_BESAR;

    function zoomSaatIni() {
        try { return gd._fullLayout.map.zoom; } catch (e) { return ZOOM_AWAL; }
    }
    function ubahZoom(d) {
        Plotly.relayout(gd, {'map.zoom': zoomSaatIni() + d});
    }
    document.getElementById('zin').onclick = function () { ubahZoom(0.5); };
    document.getElementById('zout').onclick = function () { ubahZoom(-0.5); };

    function sedangFullscreen() {
        return document.fullscreenElement || document.webkitFullscreenElement;
    }

    btnFs.onclick = function () {
        if (sedangFullscreen()) {
            if (document.exitFullscreen) { document.exitFullscreen(); }
            else if (document.webkitExitFullscreen) { document.webkitExitFullscreen(); }
        } else {
            if (wrap.requestFullscreen) { wrap.requestFullscreen(); }
            else if (wrap.webkitRequestFullscreen) { wrap.webkitRequestFullscreen(); }
        }
    };

    // Zoom yang pas agar seluruh Indonesia (sekitar 46 x 17.5 derajat) muat di layar
    function zoomMuat(lebar, tinggi) {
        var ppd = Math.min(lebar / (46 * 1.08), tinggi / (17.5 * 1.12));
        return Math.log2(ppd * 360 / 512);
    }

    function saatFullscreenBerubah() {
        var fs = !!sedangFullscreen();
        btnFs.innerHTML = fs ? IKON_KECIL : IKON_BESAR;
        btnFs.title = fs ? 'Keluar dari layar penuh (Esc)' : 'Layar penuh';
        setTimeout(function () {
            Plotly.Plots.resize(gd);
            var z = fs ? zoomMuat(window.innerWidth, window.innerHeight) : ZOOM_AWAL;
            Plotly.relayout(gd, {'map.zoom': z, 'map.center': PUSAT_AWAL});
        }, 200);
    }
    document.addEventListener('fullscreenchange', saatFullscreenBerubah);
    document.addEventListener('webkitfullscreenchange', saatFullscreenBerubah);
})();
</script>
</body>
</html>
"""

with st.container(border=True):
    st.markdown(
        f'<div class="card-title">Peta Hasil Klasterisasi '
        f'<span class="card-sub">(Metode: {metode})</span></div>',
        unsafe_allow_html=True
    )

    plot_peta = fig_map.to_html(
        full_html=False,
        include_plotlyjs="cdn",
        div_id="peta",
        default_height="100%",
        default_width="100%",
        config={
            "displayModeBar": False,
            "scrollZoom": True,
            "responsive": True
        }
    )

    html_peta = (
        TEMPLATE_PETA
        .replace("__TINGGI__", str(TINGGI_PETA))
        .replace("__ZOOM__", str(ZOOM_PETA))
        .replace("__PLOT__", plot_peta)
    )

    components.html(html_peta, height=TINGGI_PETA, scrolling=False)
    # Catatan peta menyesuaikan metode yang dipilih
    catatan_peta = (
        "<b>Catatan:</b> Peta menggunakan batas administrasi wilayah dari GADM 4.1. "
        "Beberapa kabupaten ditampilkan menggunakan poligon pendekatan karena terdapat "
        "perbedaan cakupan dan pembagian wilayah administrasi antara data penelitian yang "
        "terdiri atas 62 kabupaten wilayah 3T dengan data geografis GADM 4.1."
    )

    if metode in ("K-Means", "GMM"):
        catatan_peta += (
            "<br><b>Konflik</b> (abu-abu gelap): poligon peta yang mewakili lebih dari satu kabupaten "
            "dengan hasil klaster berbeda, sehingga tidak dapat ditampilkan menggunakan "
            "satu warna klaster secara tunggal. Arahkan kursor ke poligon untuk melihat klaster tiap kabupaten."
        )
    elif metode == "DBSCAN":
        catatan_peta += (
            "<br><b>Noise</b> (merah): kabupaten yang dikategorikan sebagai noise oleh algoritma "
            "DBSCAN karena tidak memenuhi kriteria kepadatan untuk dimasukkan "
            "ke dalam klaster mana pun. Arahkan kursor ke poligon untuk melihat indikator yang menyimpang."
        )

    st.markdown(
        f'<div class="map-note">{catatan_peta}</div>',
        unsafe_allow_html=True
    )

# =========================================================
# BARIS 2: PIE | RADAR
# =========================================================

col_pie, col_radar = st.columns(2, gap="small")

# ---------------------- PIE ----------------------
with col_pie:
    with st.container(border=True):
        urutan_cluster = [0, 1, 2, -1]

        distribusi = (
            df_tampil["Cluster"]
            .value_counts()
            .reindex(urutan_cluster, fill_value=0)
        )
        distribusi = distribusi[distribusi > 0]

        st.markdown(
            '<div class="card-title">Distribusi Jumlah Kabupaten per Klaster '
            f'<span class="card-sub">(Total {int(distribusi.sum())})</span></div>',
            unsafe_allow_html=True
        )

        df_distribusi = pd.DataFrame({
            "Klaster": [nama_klaster(k) for k in distribusi.index],
            "Jumlah Kabupaten": distribusi.values
        })

        fig_pie = px.pie(
            df_distribusi,
            names="Klaster",
            values="Jumlah Kabupaten",
            hole=0,
            color="Klaster",
            category_orders={
                "Klaster": ["Klaster 0", "Klaster 1", "Klaster 2", "Noise"]
            },
            color_discrete_map=WARNA
        )

        fig_pie.update_traces(
            sort=False,
            textposition="auto",
            insidetextorientation="horizontal",
            texttemplate="<b>%{value}</b> (%{percent})",
            insidetextfont=dict(size=14, color="white", family=FONT),
            outsidetextfont=dict(size=13, color="#334155", family=FONT),
            marker=dict(line=dict(color="white", width=2)),
            hovertemplate=(
                "<b>%{label}</b><br>"
                "Jumlah Kabupaten: %{value}<br>"
                "Persentase: %{percent}"
                "<extra></extra>"
            )
        )

        fig_pie.update_layout(
            height=TINGGI_BAWAH,
            margin=dict(l=60, r=60, t=15, b=55),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family=FONT, size=11, color="#334155"),
            legend=dict(
                orientation="h",
                yanchor="top",
                y=-0.02,
                xanchor="center",
                x=0.5,
                font=dict(size=13)
            ),
            showlegend=True
        )

        st.plotly_chart(
            fig_pie,
            use_container_width=True,
            config={"displayModeBar": False}
        )

# ---------------------- RADAR ----------------------
with col_radar:
    with st.container(border=True):
        indikator = [
            "AHH", "AMH", "TPAK", "TPT",
            "Kemiskinan", "Pertumbuhan_Ekonomi"
        ]

        # Normalisasi 0-100 berdasarkan seluruh kabupaten pada metode aktif
        nilai_min = df_aktif[indikator].min()
        nilai_max = df_aktif[indikator].max()
        rentang = (nilai_max - nilai_min).replace(0, 1)

        df_normalisasi = df_tampil.copy()
        df_normalisasi[indikator] = (
            (df_normalisasi[indikator] - nilai_min) / rentang * 100
        )

        if len(df_tampil) == 1:
            data_kabupaten = df_normalisasi[
                df_normalisasi["kabupaten"] == df_tampil.iloc[0]["kabupaten"]
            ]

            nama_kabupaten = df_tampil.iloc[0]["kabupaten"]
            nama_provinsi = df_tampil.iloc[0]["provinsi"]
            nama_cluster = nama_klaster(df_tampil.iloc[0]["Cluster"])

            st.markdown(
                '<div class="card-title">Profil Karakteristik Wilayah '
                f'<span class="card-sub">({nama_kabupaten}, {nama_provinsi} — '
                f'{nama_cluster})</span></div>',
                unsafe_allow_html=True
            )

            df_radar = data_kabupaten[indikator].melt(
                var_name="Indikator",
                value_name="Nilai"
            )
            df_radar["Indikator"] = df_radar["Indikator"].str.replace("_", " ")

            fig_radar = px.line_polar(
                df_radar,
                r="Nilai",
                theta="Indikator",
                line_close=True,
                range_r=[0, 100]
            )

            fig_radar.data[0].name = nama_cluster

        else:
            st.markdown(
                '<div class="card-title">Profil Karakteristik Klaster '
                '<span class="card-sub">(Rata-rata indikator)</span></div>',
                unsafe_allow_html=True
            )

            df_normalisasi["Nama_Klaster"] = df_normalisasi["Cluster"].apply(
                nama_klaster
            )

            df_profil = (
                df_normalisasi.groupby("Nama_Klaster")[indikator]
                .mean()
                .reset_index()
            )

            df_radar = df_profil.melt(
                id_vars="Nama_Klaster",
                var_name="Indikator",
                value_name="Nilai"
            )
            df_radar["Indikator"] = df_radar["Indikator"].str.replace("_", " ")

            fig_radar = px.line_polar(
                df_radar,
                r="Nilai",
                theta="Indikator",
                color="Nama_Klaster",
                line_close=True,
                range_r=[0, 100],
                color_discrete_map=WARNA
            )

        # Garis tegas + isi transparan supaya tiap klaster mudah dibedakan
        for trace in fig_radar.data:
            warna = WARNA.get(trace.name, "#2563EB")
            trace.update(
                mode="lines+markers",
                fill="toself",
                fillcolor=hex_ke_rgba(warna, 0.14),
                line=dict(color=warna, width=3),
                marker=dict(color=warna, size=6),
                opacity=1,
                hovertemplate=(
                    "<b>%{fullData.name}</b><br>"
                    "%{theta}: %{r:.2f}"
                    "<extra></extra>"
                )
            )

        fig_radar.update_layout(
            height=TINGGI_BAWAH,
            margin=dict(l=85, r=85, t=25, b=30),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family=FONT, size=12, color="#334155"),
            polar=dict(
                bgcolor="#FFFFFF",
                radialaxis=dict(
                    visible=True,
                    range=[0, 100],
                    tickvals=[0, 25, 50, 75, 100],
                    tickfont=dict(size=10, color="#64748B"),
                    gridcolor="#DCE4EF",
                    linecolor="#DCE4EF"
                ),
                angularaxis=dict(
                    tickfont=dict(size=12, color="#334155"),
                    gridcolor="#DCE4EF",
                    linecolor="#DCE4EF"
                )
            ),
            showlegend=False
        )

        # ---- Penjelasan profil (menggantikan legenda radar) ----
        norm_total = (
            (df_aktif[indikator] - nilai_min) / rentang * 100
        ).mean()

        def ringkas_profil(rata_norm):
            selisih = (rata_norm - norm_total).sort_values()
            rendah = [
                LABEL_INDIKATOR[v][0]
                for v in selisih.index[:2] if selisih[v] < 0
            ]
            tinggi = [
                LABEL_INDIKATOR[v][0]
                for v in selisih.index[::-1][:2] if selisih[v] > 0
            ]
            baris_teks = []
            if tinggi:
                baris_teks.append("Lebih tinggi: " + ", ".join(tinggi))
            if rendah:
                baris_teks.append("Lebih rendah: " + ", ".join(rendah))
            return "<br>".join(baris_teks) or "Mendekati rata-rata keseluruhan"

        item_profil = []
        if len(df_tampil) == 1:
            item_profil.append((
                nama_cluster,
                "1 kabupaten",
                df_normalisasi.iloc[0][indikator].astype(float)
            ))
        else:
            jumlah_per_klaster = df_normalisasi["Nama_Klaster"].value_counts()
            for _, baris_profil in df_profil.iterrows():
                nama = baris_profil["Nama_Klaster"]
                item_profil.append((
                    nama,
                    f"{int(jumlah_per_klaster[nama])} kabupaten",
                    baris_profil[indikator].astype(float)
                ))

        html_profil = (
            f'<div class="prof-wrap" style="height:{TINGGI_BAWAH - 25}px;">'
            '<div class="prof-note">Dibandingkan rata-rata seluruh '
            'kabupaten 3T</div>'
        )
        for nama, jumlah, rata in item_profil:
            warna_item = WARNA.get(nama, "#2563EB")
            html_profil += (
                '<div class="prof-item">'
                f'<span class="prof-dot" style="background:{warna_item};"></span>'
                f'<div><div class="prof-name">{nama} <span>· {jumlah}</span></div>'
                f'<div class="prof-detail">{ringkas_profil(rata)}</div></div>'
                '</div>'
            )
        html_profil += "</div>"

        kolom_radar, kolom_info = st.columns([3, 2], gap="small")

        with kolom_radar:
            st.plotly_chart(
                fig_radar,
                use_container_width=True,
                config={"displayModeBar": False}
            )

        with kolom_info:
            st.markdown(html_profil, unsafe_allow_html=True)

# =========================================================
# BARIS 3: TABEL
# =========================================================

kolom_tabel = [
    "provinsi", "kabupaten",
    "AHH", "AMH", "TPAK", "TPT",
    "Kemiskinan", "Pertumbuhan_Ekonomi", "Cluster"
]

df_tabel = df_tampil[kolom_tabel].copy().reset_index(drop=True)

# Kolom nomor urut (menggantikan kode kabupaten)
df_tabel.insert(0, "No", range(1, len(df_tabel) + 1))

# Nama kolom lengkap untuk tabel (juga dipakai di file CSV/Excel)
NAMA_KOLOM_TABEL = {
    "provinsi": "Provinsi",
    "kabupaten": "Kabupaten",
    "AHH": "Angka Harapan Hidup",
    "AMH": "Angka Melek Huruf Usia 15+",
    "TPAK": "Tingkat Partisipasi Angkatan Kerja",
    "TPT": "Tingkat Pengangguran Terbuka",
    "Kemiskinan": "Persentase Penduduk Miskin",
    "Pertumbuhan_Ekonomi": "Laju Pertumbuhan Ekonomi",
}

df_tabel = df_tabel.rename(columns=NAMA_KOLOM_TABEL)

csv = df_tabel.to_csv(index=False).encode("utf-8-sig")


def buat_excel(df):
    """Mengubah tabel menjadi file Excel (butuh paket openpyxl)."""
    try:
        buffer = BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Hasil Klasterisasi")
        return buffer.getvalue()
    except ImportError:
        return None


excel = buat_excel(df_tabel)
nama_file = f"hasil_klasterisasi_{metode.lower().replace(' ', '_')}"


def warna_cluster(v):
    bg, fg = BADGE.get(int(v), ("#F1F5F9", "#334155"))
    return (
        f"background-color: {bg}; color: {fg}; "
        "font-weight: 700; text-align: center"
    )


styler = df_tabel.style
aplikasi = getattr(styler, "map", None) or styler.applymap
styler = aplikasi(warna_cluster, subset=["Cluster"])
styler = styler.format(
    {NAMA_KOLOM_TABEL[k]: "{:.2f}" for k in
     ["AHH", "AMH", "TPAK", "TPT", "Kemiskinan", "Pertumbuhan_Ekonomi"]}
)

with st.container(border=True):
    _, tengah, kanan = st.columns([1, 4, 1])

    with tengah:
        st.markdown(
            '<div class="card-title">Tabel Hasil Klasterisasi '
            f'<span class="card-sub">(Total {len(df_tabel)} kabupaten)</span></div>',
            unsafe_allow_html=True
        )

    with kanan:
        # Satu tombol "Unduh" yang membuka pilihan format (CSV / Excel)
        with st.popover("📥 Unduh", use_container_width=True):
            st.download_button(
                label="📄 Unduh CSV",
                data=csv,
                file_name=f"{nama_file}.csv",
                mime="text/csv",
                use_container_width=True
            )

            st.download_button(
                label="📊 Unduh Excel",
                data=excel if excel is not None else b"",
                file_name=f"{nama_file}.xlsx",
                mime=(
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                ),
                use_container_width=True,
                disabled=excel is None,
                help=None if excel is not None
                else "Pasang paket openpyxl dulu: pip install openpyxl"
            )

    st.dataframe(
        styler,
        use_container_width=True,
        hide_index=True,
        height=TINGGI_TABEL
    )