import streamlit as st
import pandas as pd
import geopandas as gpd
from shapely.geometry import Polygon
import math
import folium
from streamlit_folium import st_folium
from pyproj import Transformer
import io
import zipfile
import os
import tempfile

# --- KONFIGURASI HALAMAN ---
st.set_page_config(page_title="MyLot Surveyor Pro", layout="wide", page_icon="🗺️")

# --- SISTEM LOGIN ---
def login():
    st.markdown("""
        <style>
        .login-box {
            padding: 2rem;
            border-radius: 10px;
            background-color: #f0f2f6;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
            max-width: 400px;
            margin: auto;
        }
        </style>
    """, unsafe_allow_html=True)

    users_db = {
        "1": "SITI ZULAIKA",
        "2": "NUR FADILAH",
        "3": "NUR JAZZRENE"
    }

    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown("## 🔐 MyLot Surveyor")
        with st.container():
            username = st.text_input("ID Pengguna ")
            password = st.text_input("Kata Laluan", type="password")
            submit = st.button("Log Masuk", use_container_width=True)

            if submit:
                if username in users_db and password == "admin123":
                    st.session_state["logged_in"] = True
                    st.session_state["current_user"] = users_db[username]
                    st.success(f"Selamat Datang, {users_db[username]}!")
                    st.rerun()
                elif username not in users_db:
                    st.error("ID Pengguna tidak dijumpai.")
                else:
                    st.error("Kata laluan salah. Sila cuba lagi.")

def dd_to_dms(dd):
    dd = float(dd) % 360
    degrees = int(dd)
    minutes_full = (dd - degrees) * 60
    minutes = int(minutes_full)
    seconds = int((minutes_full - minutes) * 60)
    return f"{degrees}°{minutes}'{seconds}\""

# --- APLIKASI UTAMA ---
def main_app():
    user_name = st.session_state.get("current_user", "Pengguna")
    st.sidebar.markdown(f"👤 **Pengguna: {user_name}**")
    
    if st.sidebar.button("🚪 Log Keluar"):
        st.session_state["logged_in"] = False
        st.session_state["current_user"] = None
        st.rerun()

    # --- HEADER DENGAN LOGO ---
    col_logo, col_title = st.columns([0.1, 0.9])
    with col_logo:
        # Pastikan fail imej 'logo poli.jpg' berada dalam folder yang sama
        try:
            st.image("logo poli.png", width=80)
        except:
            st.error("Logo tidak dijumpai")
            
    with col_title:
        st.title("MYLOT SURVEYOR PRO")

    # --- SIDEBAR SETTINGS ---
    st.sidebar.markdown("### ⚙️ Tetapan Peta")
    show_satelite = st.sidebar.toggle("🌍 Layer Satelit", value=True)
    
    st.sidebar.info("Sistem perlukan Kod EPSG untuk transformasi koordinat.")
    epsg_code = st.sidebar.text_input("Kod EPSG (Cth: 4390, 3386, 3168):", value="4390")
    
    st.sidebar.markdown("🔍 **Zum Keluar (Margin Meter)**")
    margin_val = st.sidebar.slider("", 0, 100, 10, label_visibility="collapsed")

    st.sidebar.divider()
    
    st.sidebar.markdown("### 🏷️ Tetapan Label")
    show_stn = st.sidebar.checkbox("Papar Label Stesen (STN)", value=True)
    show_labels = st.sidebar.checkbox("Papar Bering & Jarak", value=True)
    
    uploaded_file = st.file_uploader("Muat naik CSV (Format: STN, E, N)", type=['csv'])

    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
        df.columns = df.columns.str.strip() 
        
        if 'E' in df.columns and 'N' in df.columns and 'STN' in df.columns:
            df['E'] = pd.to_numeric(df['E'], errors='coerce')
            df['N'] = pd.to_numeric(df['N'], errors='coerce')
            df = df.dropna(subset=['E', 'N'])

            try:
                transformer = Transformer.from_crs(f"EPSG:{epsg_code}", "EPSG:4326", always_xy=True)
                df['lon'], df['lat'] = transformer.transform(df['E'].values, df['N'].values)
            except Exception as e:
                st.error(f"Ralat Kod EPSG: {e}")
                return

            # 1. Bina Poligon & Kira Atribut
            coords_latlon = [[row['lat'], row['lon']] for _, row in df.iterrows()]
            poly_meter = Polygon(list(zip(df['E'], df['N'])))
            area_val = poly_meter.area
            perimeter_val = poly_meter.length
            
            poly_geo = Polygon(list(zip(df['lon'], df['lat'])))
            cx, cy = poly_geo.centroid.y, poly_geo.centroid.x
            
            # 2. Sediakan Peta
            tiles_url = 'https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}' if show_satelite else 'openstreetmap'
            m = folium.Map(location=[cx, cy], zoom_start=20, max_zoom=22, tiles=tiles_url, attr='Google')

            # 3. Logik Margin
            lat_margin = margin_val * 0.000009
            lon_margin = margin_val * 0.000009 / math.cos(math.radians(cx))
            m.fit_bounds([[df['lat'].min() - lat_margin, df['lon'].min() - lon_margin], 
                          [df['lat'].max() + lat_margin, df['lon'].max() + lon_margin]])

            fg_poly = folium.FeatureGroup(name="Poligon Lot").add_to(m)
            fg_stn = folium.FeatureGroup(name="Label Stesen").add_to(m)
            fg_brg = folium.FeatureGroup(name="Bering & Jarak").add_to(m)

            # --- 📍 POPUP INFO LOT ---
            popup_lot_content = f"""
            <div style="font-family: Arial, sans-serif; min-width: 180px;">
                <h4 style="margin: 0 0 10px 0; color: #1E88E5; border-bottom: 1px solid #ccc; padding-bottom: 5px;">📍 Info Lot</h4>
                <table style="width: 100%; border-collapse: collapse;">
                    <tr><td><b>Surveyor:</b></td><td>{user_name}</td></tr>
                    <tr><td><b>Luas:</b></td><td>{area_val:.3f} m²</td></tr>
                    <tr><td><b>Perimeter:</b></td><td>{perimeter_val:.3f} m</td></tr>
                </table>
            </div>
            """
            
            folium.Polygon(
                locations=coords_latlon,
                color="#FFFF00", weight=3, fill=True, fill_color="#FFFF00", fill_opacity=0.15,
                popup=folium.Popup(popup_lot_content, max_width=300)
            ).add_to(fg_poly)

            # 4. Loop Data
            table_rows = []
            for i in range(len(df)):
                p1, p2 = df.iloc[i], df.iloc[(i + 1) % len(df)]
                de, dn = p2['E'] - p1['E'], p2['N'] - p1['N']
                dist = math.sqrt(de**2 + dn**2)
                brg = math.degrees(math.atan2(de, dn)) % 360
                
                table_rows.append({
                    "DARI STN": int(p1['STN']), "KE STN": int(p2['STN']),
                    "BERING": dd_to_dms(brg), "JARAK (m)": f"{dist:.3f}"
                })

                # --- Marker Stesen dengan Popup Koordinat ---
                if show_stn:
                    stn_num = int(p1['STN'])
                    popup_stn_html = f"<b>STESEN {stn_num}</b><br>E: {p1['E']:.3f}<br>N: {p1['N']:.3f}"
                    folium.Marker(
                        location=[p1['lat'], p1['lon']],
                        icon=folium.DivIcon(html=f"""
                            <div style="background: red; border: 2px solid white; border-radius: 50%; 
                            color: white; font-weight: bold; font-size: 10pt; width: 22px; height: 22px; 
                            display: flex; align-items: center; justify-content: center;
                            transform: translate(-11px, -11px); box-shadow: 0 0 5px black;">
                            {stn_num}</div>"""),
                        popup=folium.Popup(popup_stn_html, max_width=200)
                    ).add_to(fg_stn)

                # --- LABEL BERING & JARAK ---
                if show_labels:
                    mid_lat, mid_lon = (p1['lat'] + p2['lat']) / 2, (p1['lon'] + p2['lon']) / 2
                    
                    label_html = f"""
                    <div style="
                        color: #FFFF00; 
                        font-family: 'Arial Black', Gadget, sans-serif; 
                        font-size: 10pt; 
                        font-weight: 900;
                        text-align: center; 
                        width: 150px; 
                        margin-left: -75px; 
                        text-shadow: 2px 2px 2px #000, -1px -1px 2px #000, 1px -1px 2px #000, -1px 1px 2px #000;
                        line-height: 1.2;
                    ">
                        {dd_to_dms(brg)}<br>
                        {dist:.3f}m
                    </div>
                    """
                    folium.Marker(
                        location=[mid_lat, mid_lon], 
                        icon=folium.DivIcon(html=label_html)
                    ).add_to(fg_brg)

            # 5. Papar Peta
            st_folium(m, width=1200, height=600, returned_objects=[])

            # 6. Jadual Atribut
            st.markdown("---")
            st.subheader("📋 Jadual Atribut Lot")
            st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)
            
            col_m1, col_m2 = st.columns(2)
            col_m1.metric("Jumlah Stesen", len(df))
            col_m2.metric("Anggaran Luas (m²)", f"{area_val:.3f}")

            # --- 📥 EKSPORT DATA ---
            st.sidebar.divider()
            st.sidebar.markdown("### 📥 Eksport Data")
            
            gdf = gpd.GeoDataFrame(
                {'surveyor': [user_name], 'area_m2': [area_val], 'perim_m': [perimeter_val]}, 
                geometry=[poly_geo], 
                crs="EPSG:4326"
            )

            st.sidebar.download_button(
                label="🌐 Export GeoJSON",
                data=gdf.to_json(),
                file_name=f"lot_{user_name}.geojson",
                mime="application/json"
            )

            if st.sidebar.button("📦 Generate Shapefile (ZIP)"):
                with tempfile.TemporaryDirectory() as tmp_dir:
                    file_name = f"lot_{user_name}"
                    path = os.path.join(tmp_dir, f"{file_name}.shp")
                    gdf.to_file(path)
                    
                    zip_buffer = io.BytesIO()
                    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                        for root, dirs, files in os.walk(tmp_dir):
                            for file in files:
                                zip_file.write(os.path.join(root, file), file)
                    
                    st.sidebar.download_button(
                        label="⬇️ Download Shapefile ZIP",
                        data=zip_buffer.getvalue(),
                        file_name=f"{file_name}.zip",
                        mime="application/zip"
                    )

# --- JALANKAN APP ---
if "logged_in" not in st.session_state: st.session_state["logged_in"] = False
if not st.session_state["logged_in"]: login()
else: main_app()