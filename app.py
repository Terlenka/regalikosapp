import streamlit as st
import pandas as pd
import requests
import time
from PIL import Image, ImageOps, ImageDraw, ImageFont
from io import BytesIO
import barcode
from barcode.writer import ImageWriter

# --- CONFIGURACIÓN DE URLs ---
DPI = 300
URL_IMPRESION = "https://docs.google.com/spreadsheets/d/10UjbpBWMsYD7Hz9e0a3Qou5QYw45Rd5s7_ofdjRFBDg/export?format=csv&gid=0"
URL_PRODUCTOS = "https://docs.google.com/spreadsheets/d/1YJuJrK6-M-mKf3Uix2nVYTKE7czFZQlAPEW-EmE1H8w/export?format=csv&gid=0"
URL_PREPARACION = "https://docs.google.com/spreadsheets/d/1YJuJrK6-M-mKf3Uix2nVYTKE7czFZQlAPEW-EmE1H8w/export?format=csv&gid=1838582631"
N8N_URL = "https://reservada-n8n.0ixaln.easypanel.host/webhook/identificador-impresion"

st.set_page_config(page_title="Regalikos Production", page_icon="🎁", layout="wide")

# --- ESTILOS CSS TÁCTILES ---
st.markdown("""
    <style>
    .stButton > button { height: 100px; font-size: 20px; font-weight: bold; border-radius: 10px; }
    div[data-testid="stHorizontalBlock"] button[kind="primary"] { background-color: #28a745 !important; color: white !important; }
    </style>
    """, unsafe_allow_html=True)

# --- FUNCIONES DE APOYO ---
def generar_barcode_img(texto):
    COD128 = barcode.get_barcode_class('code128')
    options = {"module_height": 5, "module_width": 0.2, "font_size": 1, "text_distance": 1, "quiet_zone": 1}
    writer = ImageWriter()
    buffer = BytesIO()
    COD128(texto, writer=writer).write(buffer, options=options)
    return Image.open(buffer)

def anadir_trazo_y_sangrado(img, bleed_mm=3, outline_width_px=2):
    img = img.convert("RGBA")
    try: border_color = img.getpixel((15, 15))
    except: border_color = (255, 255, 255, 255)
    w_orig, h_orig = img.size
    w_out, h_out = w_orig + 2*outline_width_px, h_orig + 2*outline_width_px
    img_outline = Image.new("RGBA", (w_out, h_out), "black")
    img_outline.paste(img, (outline_width_px, outline_width_px), mask=img)
    bleed_px = int((bleed_mm * DPI) / 25.4)
    w_f, h_f = w_out + 2*bleed_px, h_out + 2*bleed_px
    img_final = Image.new("RGBA", (w_f, h_f), border_color)
    img_final.paste(img_outline, (bleed_px, bleed_px), mask=img_outline)
    return img_final

@st.cache_data(ttl=5)
def load_data(url):
    try:
        response = requests.get(url)
        df = pd.read_csv(BytesIO(response.content))
        df.columns = df.columns.str.strip().str.upper()
        return df
    except: return pd.DataFrame()

# --- INICIALIZACIÓN DE SESIÓN ---
if "processing_ids" not in st.session_state:
    st.session_state.processing_ids = []

# --- NAVEGACIÓN LATERAL ---
with st.sidebar:
    st.title("🏭 Centro de Control")
    menu = st.radio("Selecciona Estación:", ["🎨 Estación de Impresión", "📦 Estación de Embalaje"])
    st.divider()
    if st.button("🔄 Sincronizar Todo"):
        st.session_state.processing_ids = []
        st.cache_data.clear()
        st.rerun()

# ==========================================
# 🎨 ESTACIÓN DE IMPRESIÓN
# ==========================================
if menu == "🎨 Estación de Impresión":
    st.title("🎨 Estación de Impresión")
    
    with st.sidebar:
        tipo_p = st.selectbox("Papel", ["A4", "A3"])
        W_PX = int((210 * DPI) / 25.4) if tipo_p == "A4" else int((297 * DPI) / 25.4)
        H_PX = int((297 * DPI) / 25.4) if tipo_p == "A4" else int((420 * DPI) / 25.4)
        if st.button("🗑️ Limpiar Selección"):
            for k in list(st.session_state.keys()):
                if k.startswith("cb_"): st.session_state[k] = False
            st.rerun()

    df_raw = load_data(URL_IMPRESION)
    if not df_raw.empty:
        df_imp = df_raw.copy()
        df_imp.columns = df_imp.columns.str.lower()
        df_imp['order_id'] = df_imp['order_id'].astype(str)
        df_imp['estado_clean'] = df_imp['estado'].astype(str).str.lower().str.strip()
        
        def clasificar(row):
            if row['ancho_mm'] == 150: return "Acrílico Grande (15x20)"
            if row['ancho_mm'] == 90: return "Acrílico Pequeño (9x12)"
            return "Cartas Estándar / Otros"
        df_imp['categoria'] = df_imp.apply(clasificar, axis=1)

        # Filtro de seguridad para no mostrar lo que se acaba de mandar a imprimir
        pendientes = df_imp[(df_imp['estado_clean'] == 'pendiente') & (~df_imp['order_id'].isin(st.session_state.processing_ids))]
        en_proceso = df_imp[df_imp['estado_clean'] == 'imprimiendo']

        c1, c2, c3, c4 = st.columns(4)
        if 'tab_imp' not in st.session_state: st.session_state.tab_imp = 0
        if c1.button("🖼️ 15x20", use_container_width=True): st.session_state.tab_imp = 0
        if c2.button("📱 9x12", use_container_width=True): st.session_state.tab_imp = 1
        if c3.button("🃏 Estándar", use_container_width=True): st.session_state.tab_imp = 2
        if c4.button("🔍 En Proceso", use_container_width=True): st.session_state.tab_imp = 3

        def render_seccion(df_cat):
            if df_cat.empty: st.info("Sin pedidos"); return
            for sku in df_cat['sku'].unique():
                with st.expander(f"📦 SKU: {sku}", expanded=True):
                    df_sku = df_cat[df_cat['sku'] == sku]
                    if st.button(f"✅ Marcar todo {sku}", key=f"btn_{sku}"):
                        for oid in df_sku['order_id']: st.session_state[f"cb_{oid}"] = True
                        st.rerun()
                    cols = st.columns(6)
                    for i, (idx, row) in enumerate(df_sku.iterrows()):
                        with cols[i % 6]:
                            st.image(row['url_diseno'], width=100)
                            if str(row.get('para_regalo', 'NO')).upper() == "SI": st.error("🎁 REGALO")
                            st.checkbox(f"ID: {row['order_id']}", key=f"cb_{row['order_id']}")

        if st.session_state.tab_imp == 0: render_seccion(pendientes[pendientes['categoria'] == "Acrílico Grande (15x20)"])
        elif st.session_state.tab_imp == 1: render_seccion(pendientes[pendientes['categoria'] == "Acrílico Pequeño (9x12)"])
        elif st.session_state.tab_imp == 2: render_seccion(pendientes[pendientes['categoria'] == "Cartas Estándar / Otros"])
        elif st.session_state.tab_imp == 3:
            st.subheader("Pedidos en cola de impresión (impresos no empaquetados)")
            if en_proceso.empty: st.success("¡Todo empaquetado!")
            else: st.table(en_proceso[['order_id', 'sku', 'categoria']])

        ids_sel = [k.split("cb_")[1] for k, v in st.session_state.items() if k.startswith("cb_") and v]
        if ids_sel:
            st.divider()
            if st.button(f"🚀 GENERAR PDF ({len(ids_sel)} DISEÑOS)"):
                with st.spinner("Preparando PDF..."):
                    st.session_state.processing_ids.extend(ids_sel)
                    try: requests.post(N8N_URL, json={"order_ids": ids_sel, "operacion": "marcar_imprimiendo"})
                    except: pass
                    
                    time.sleep(2) # Buffer para Google Sheets
                    
                    items_p = df_imp[df_imp['order_id'].isin(ids_sel)]
                    paginas, canvas = [], Image.new('RGB', (W_PX, H_PX), 'white')
                    draw = ImageDraw.Draw(canvas)
                    margin, spacing = 60, 50
                    x, y, max_row_h, acr_peq_cnt = margin, margin, 0, 0
                    has_content = False
                    try: font = ImageFont.truetype("arial.ttf", 30)
                    except: font = ImageFont.load_default()

                    for _, p in items_p.iterrows():
                        res = requests.get(p['url_diseno'])
                        img = Image.open(BytesIO(res.content)).convert("RGBA")
                        if p['ancho_mm'] == 85:
                            fondo = Image.new("RGBA", img.size, "white"); img = Image.alpha_composite(fondo, img)
                        if str(p.get('espejo', 'Si')).lower() in ['si', 'sí']: img = ImageOps.mirror(img)
                        w_px, h_px = int((p['ancho_mm'] * DPI) / 25.4), int((p['alto_mm'] * DPI) / 25.4)
                        img = img.resize((w_px, h_px), Image.Resampling.LANCZOS)
                        if p['ancho_mm'] in [63, 90, 150]:
                            img = anadir_trazo_y_sangrado(img, bleed_mm=3); w_px, h_px = img.size
                        bc_img = generar_barcode_img(p['order_id']).resize((200, 60))

                        def colocar_con_labels(c, ix, iy, iw, ih, row_data):
                            c.paste(img, (ix, iy), mask=img if img.mode == 'RGBA' else None)
                            draw.text((ix, iy + ih + 10), f"ID: {row_data['order_id']}", fill="black", font=font)
                            c.paste(bc_img, (ix + 210, iy + ih + 5))
                            if str(row_data.get('para_regalo', 'NO')).upper() == "SI":
                                draw.text((ix, iy + ih + 60), "REGALO", fill="red", font=font)

                        if p['ancho_mm'] == 150:
                            if has_content or acr_peq_cnt > 0:
                                paginas.append(canvas); canvas = Image.new('RGB', (W_PX, H_PX), 'white'); draw = ImageDraw.Draw(canvas)
                            colocar_con_labels(canvas, (W_PX - w_px) // 2, (H_PX - h_px) // 2, w_px, h_px, p)
                            paginas.append(canvas); canvas = Image.new('RGB', (W_PX, H_PX), 'white'); draw = ImageDraw.Draw(canvas)
                            has_content, acr_peq_cnt = False, 0
                            continue
                        if p['ancho_mm'] == 90:
                            if has_content:
                                paginas.append(canvas); canvas = Image.new('RGB', (W_PX, H_PX), 'white'); draw = ImageDraw.Draw(canvas); has_content, acr_peq_cnt = False, 0
                            img_rot = img.rotate(90, expand=True)
                            rw, rh = img_rot.size
                            px, py = (W_PX-rw)//2, (H_PX//2-rh)//2 if acr_peq_cnt == 0 else H_PX//2 + (H_PX//2-rh)//2
                            canvas.paste(img_rot, (px, py), mask=img_rot if img_rot.mode == 'RGBA' else None)
                            draw.text((px, py + rh + 10), f"ID: {p['order_id']}", fill="black", font=font)
                            canvas.paste(bc_img, (px + 210, py + rh + 5))
                            if str(p.get('para_regalo','NO')).upper()=="SI": draw.text((px, py + rh + 60), "🎁 REGALO", fill="red", font=font)
                            acr_peq_cnt += 1
                            if acr_peq_cnt == 2:
                                paginas.append(canvas); canvas = Image.new('RGB', (W_PX, H_PX), 'white'); draw = ImageDraw.Draw(canvas); acr_peq_cnt = 0
                            continue
                        if x + w_px + 200 > W_PX - margin: x, y, max_row_h = margin, y + max_row_h + 180, 0
                        if y + h_px + 180 > H_PX - margin:
                            paginas.append(canvas); canvas = Image.new('RGB', (W_PX, H_PX), 'white'); draw = ImageDraw.Draw(canvas); x, y, max_row_h = margin, margin, 0
                        colocar_con_labels(canvas, x, y, w_px, h_px, p)
                        x, max_row_h, has_content = x + w_px + spacing + 150, max(max_row_h, h_px), True

                    if has_content or acr_peq_cnt > 0: paginas.append(canvas)
                    pdf_b = BytesIO()
                    paginas[0].save(pdf_b, format="PDF", resolution=300.0, save_all=True, append_images=paginas[1:])
                    st.download_button("📥 DESCARGAR PDF", data=pdf_b.getvalue(), file_name="pedidos.pdf")
                    st.cache_data.clear()

# ==========================================
# 📦 ESTACIÓN DE EMBALAJE (Webhook Corregido)
# ==========================================
elif menu == "📦 Estación de Embalaje":
    st.title("📦 Estación de Embalaje")
    
    # Reset automático
    if st.session_state.get("clear_packing_station"):
        st.session_state["order_input"] = ""
        st.session_state["active_order"] = ""
        st.session_state["clear_packing_station"] = False

    col_search, _ = st.columns([2, 2])
    with col_search:
        order_to_search = st.text_input("🔍 Escanear o Escribir Pedido:", key="order_input").strip()

    if order_to_search:
        # WEBHOOK 1: "preparando" - Se envía al escanear el pedido por primera vez
        if st.session_state.get('active_order') != order_to_search:
            try:
                # Enviamos el aviso a n8n para que empiece a generar la etiqueta si es necesario
                requests.post(N8N_URL, json={"order_id": order_to_search, "operacion": "preparando"})
                st.session_state['active_order'] = order_to_search
                st.toast(f"Iniciando preparación de {order_to_search}")
            except Exception as e:
                st.error(f"Error al conectar con el servidor: {e}")

        df_prod = load_data(URL_PRODUCTOS)
        items_pedido = df_prod[df_prod['NUMERO DE PEDIDO'].astype(str) == order_to_search]
        
        if not items_pedido.empty:
            st.subheader(f"Productos del pedido: {order_to_search}")
            if f"status_{order_to_search}" not in st.session_state:
                st.session_state[f"status_{order_to_search}"] = {}

            cols = st.columns(3)
            all_picked = True
            for i, (idx, row) in enumerate(items_pedido.iterrows()):
                prod_name = row.get('PRODUCTO', 'Producto')
                item_id = f"{order_to_search}_{idx}"
                is_picked = st.session_state[f"status_{order_to_search}"].get(item_id, False)
                if not is_picked: all_picked = False
                
                with cols[i % 3]:
                    btn_type = "primary" if is_picked else "secondary"
                    if st.button(f"{prod_name}", key=item_id, use_container_width=True, type=btn_type):
                        st.session_state[f"status_{order_to_search}"][item_id] = not is_picked
                        st.rerun()

            st.divider()
            
            # Botón de Finalizar
            if all_picked:
                if st.button("🚀 FINALIZAR E IMPRIMIR ETIQUETA", use_container_width=True, type="primary"):
                    with st.spinner("Procesando pedido..."):
                        # WEBHOOK 2: "preparado" - Indica que el pedido se ha empaquetado
                        try:
                            # Notificamos la finalización antes de buscar la etiqueta
                            requests.post(N8N_URL, json={"order_id": order_to_search, "operacion": "preparado"})
                            
                            # Refrescamos caché para obtener la URL de la etiqueta que n8n acaba de generar
                            st.cache_data.clear()
                            df_prep = load_data(URL_PREPARACION)
                            row_prep = df_prep[df_prep['NUMERO DE PEDIDO'].astype(str) == order_to_search]
                            
                            if not row_prep.empty:
                                url_etiqueta = row_prep.iloc[0].get('ETIQUETA')
                                
                                if pd.notna(url_etiqueta) and str(url_etiqueta).startswith("http"):
                                    # IMPRESIÓN SILENCIOSA
                                    js_silent_print = f"""
                                    <script>
                                    fetch('http://localhost:5000/print?url={url_etiqueta}')
                                    .then(response => {{
                                        if(!response.ok) console.log('Error en script local');
                                    }})
                                    .catch(error => console.error('Script local no detectado'));
                                    </script>
                                    """
                                    st.components.v1.html(js_silent_print, height=0)
                                    
                                    st.success(f"Pedido {order_to_search} FINALIZADO")
                                    # Limpiar sesión
                                    if f"status_{order_to_search}" in st.session_state:
                                        del st.session_state[f"status_{order_to_search}"]
                                    st.session_state["clear_packing_station"] = True
                                    time.sleep(1.5)
                                    st.rerun()
                                else:
                                    st.warning("⏳ Se está generando la etiqueta. Pulsa el botón de nuevo en 3 segundos.")
                            else:
                                st.error("No se encontró el registro de este pedido en la hoja de preparación.")
                        except Exception as e:
                            st.error(f"Error de red: {e}")
            else:
                st.warning("⚠️ Debes marcar todos los productos antes de poder finalizar.")
        else:
            st.error("El pedido no se encuentra en el listado de productos.")
