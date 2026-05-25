import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import csv
import webbrowser
import urllib.request
import urllib.parse
import datetime
import json
import io
import ssl
import threading
import os
from typing import Dict, List
from PIL import Image, ImageTk
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image as RLImage
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

# ============================================================================
# ⚙️ CONFIGURACIÓN DE MODO
# ============================================================================
# ✅ MODO_ADMIN = True  → Desarrollo / Edición completa (código fuente)
# 🔒 MODO_ADMIN = True → Producción / Solo lectura (archivo .exe)
MODO_ADMIN = True
# ============================================================================

# ============================================================================
# CAPA DE DATOS: SQLite
# ============================================================================
class BaseDeDatosSQLite:
    def __init__(self, db_file='embajadas.db'):
        self.db_file = db_file
        try:
            if not MODO_ADMIN:
                self.conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True, check_same_thread=False)
            else:
                self.conn = sqlite3.connect(db_file, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            if MODO_ADMIN:
                self.conn.execute("PRAGMA foreign_keys = ON")
                self.crear_tablas()
                self.semilla_datos_iniciales()
        except Exception as e:
            print(f"Error al conectar a la BD: {e}")
            raise e
    
    def crear_tablas(self):
        c = self.conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS paises (nombre TEXT PRIMARY KEY)''')
        c.execute('''CREATE TABLE IF NOT EXISTS embajadas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pais_origen TEXT NOT NULL,
            pais_destino TEXT NOT NULL,
            tipo TEXT NOT NULL,
            ciudad TEXT,
            codigo_postal TEXT,
            direccion TEXT,
            telefono TEXT,
            email TEXT,
            web TEXT,
            latitud REAL,
            longitud REAL,
            foto_path TEXT, 
            FOREIGN KEY(pais_origen) REFERENCES paises(nombre),
            FOREIGN KEY(pais_destino) REFERENCES paises(nombre)
        )''')
        c.execute('''CREATE INDEX IF NOT EXISTS idx_busqueda ON embajadas(pais_origen, pais_destino, tipo, ciudad, codigo_postal)''')
        c.execute('''CREATE TABLE IF NOT EXISTS historial_busquedas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            pais_origen TEXT,
            pais_destino TEXT,
            tipo TEXT,
            ciudad TEXT,
            codigo_postal TEXT,
            resultados INTEGER
        )''')
        self.conn.commit()

    def semilla_datos_iniciales(self):
        if self.conn.execute("SELECT COUNT(*) FROM paises").fetchone()[0] == 0:
            paises = ["España", "México", "Colombia", "Argentina", "Chile", "Perú", "Estados Unidos", "Francia", "Alemania", "Italia"]
            self.conn.executemany("INSERT OR IGNORE INTO paises VALUES (?)", [(p,) for p in paises])
            embajadas = [
                ("España", "México", "Embajada", "Ciudad de México", "06600", "Paseo de la Reforma 1, Cuauhtémoc", "+52 55 5729 4700", "emb.mexico@maec.es", "https://www.exteriores.gob.es/Embajadas/mexico", 19.4326, -99.1332, ""),
                ("España", "México", "Consulado", "Guadalajara", "44130", "Av. Vallarta 2445, Arcos Vallarta", "+52 33 3648 5444", "cons.gdl@maec.es", "", 20.6737, -103.3922, ""),
                ("Colombia", "España", "Embajada", "Madrid", "28027", "Calle de Alcalá 431", "+34 917 820 690", "embamadrid@cancilleria.gov.co", "https://madrid.embajada.gov.co", 40.4378, -3.6775, "")
            ]
            self.conn.executemany('''INSERT INTO embajadas (pais_origen, pais_destino, tipo, ciudad, codigo_postal, direccion, telefono, email, web, latitud, longitud, foto_path) 
                                     VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''', embajadas)
            self.conn.commit()

    def obtener_paises(self) -> List[str]:
        return [row['nombre'] for row in self.conn.execute("SELECT nombre FROM paises ORDER BY nombre")]

    def registrar_pais(self, nombre: str):
        if MODO_ADMIN:
            self.conn.execute("INSERT OR IGNORE INTO paises VALUES (?)", (nombre,))
            self.conn.commit()

    def buscar_embajadas(self, pais_origen: str, pais_destino: str, 
                         tipo: str = "Todos", ciudad: str = "", codigo_postal: str = "") -> List[Dict]:
        query = "SELECT * FROM embajadas WHERE pais_origen = ? AND pais_destino = ?"
        params = [pais_origen, pais_destino]
        if tipo != "Todos":
            query += " AND tipo = ?"
            params.append(tipo)
        if ciudad.strip():
            query += " AND LOWER(ciudad) = ?"
            params.append(ciudad.strip().lower())
        if codigo_postal.strip():
            query += " AND codigo_postal = ?"
            params.append(codigo_postal.strip())
        query += " ORDER BY tipo, ciudad"
        return [dict(row) for row in self.conn.execute(query, params)]

    def agregar_embajada(self, data: Dict) -> bool:
        if not MODO_ADMIN: return False
        try:
            self.registrar_pais(data["pais_origen"])
            self.registrar_pais(data["pais_destino"])
            self.conn.execute('''INSERT INTO embajadas (pais_origen, pais_destino, tipo, ciudad, codigo_postal, direccion, telefono, email, web, latitud, longitud, foto_path)
                                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                (data["pais_origen"], data["pais_destino"], data["tipo"], data["ciudad"], 
                 data.get("codigo_postal",""), data["direccion"], data["telefono"], data["email"],
                 data.get("web",""), data.get("latitud"), data.get("longitud"), data.get("foto_path","")))
            self.conn.commit()
            return True
        except Exception as e:
            self.conn.rollback()
            raise e

    def editar_embajada(self, id_embajada: int, data: Dict) -> bool:
        if not MODO_ADMIN: return False
        try:
            self.registrar_pais(data["pais_origen"])
            self.registrar_pais(data["pais_destino"])
            self.conn.execute('''UPDATE embajadas SET pais_origen=?, pais_destino=?, tipo=?, ciudad=?, codigo_postal=?,
                                 direccion=?, telefono=?, email=?, web=?, latitud=?, longitud=?, foto_path=?
                                 WHERE id=?''',
                (data["pais_origen"], data["pais_destino"], data["tipo"], data["ciudad"],
                 data.get("codigo_postal",""), data["direccion"], data["telefono"], data["email"],
                 data.get("web",""), data.get("latitud"), data.get("longitud"), data.get("foto_path",""), id_embajada))
            self.conn.commit()
            return True
        except Exception as e:
            self.conn.rollback()
            raise e

    def eliminar_embajada(self, id_embajada: int) -> bool:
        if not MODO_ADMIN: return False
        try:
            self.conn.execute("DELETE FROM embajadas WHERE id=?", (id_embajada,))
            self.conn.commit()
            return self.conn.total_changes > 0
        except Exception:
            self.conn.rollback()
            return False

    def guardar_en_historial(self, filtros: Dict, resultados_count: int):
        # ✅ CORRECCIÓN: En modo solo lectura, NO intentamos escribir en la BD
        if not MODO_ADMIN: return
        
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute('''INSERT INTO historial_busquedas (fecha, pais_origen, pais_destino, tipo, ciudad, codigo_postal, resultados)
                             VALUES (?,?,?,?,?,?,?)''',
                          (now, filtros.get("pais_origen",""), filtros.get("pais_destino",""),
                           filtros.get("tipo","Todos"), filtros.get("ciudad",""),
                           filtros.get("codigo_postal",""), resultados_count))
        self.conn.commit()

    def obtener_historial(self) -> List[Dict]:
        return [dict(row) for row in self.conn.execute("SELECT * FROM historial_busquedas ORDER BY fecha DESC LIMIT 100")]

    def limpiar_historial(self):
        if MODO_ADMIN:
            self.conn.execute("DELETE FROM historial_busquedas")
            self.conn.commit()

    @staticmethod
    def exportar_a_csv(resultados: List[Dict], filepath: str) -> bool:
        if not resultados: return False
        fieldnames = ["ID", "Tipo", "País Origen", "País Destino", "Ciudad", "Código Postal", 
                      "Dirección", "Teléfono", "Email", "Web", "Latitud", "Longitud"]
        try:
            with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for emb in resultados:
                    writer.writerow({k: emb.get(k, "") for k in fieldnames})
            return True
        except Exception as e:
            print(f"Error al exportar CSV: {e}")
            return False

    def cerrar(self):
        if self.conn:
            self.conn.close()


# ============================================================================
# FUNCIONES AUXILIARES
# ============================================================================
def geocodificar_direccion(direccion: str, ciudad: str, pais: str) -> tuple:
    if not all([direccion, ciudad, pais]): 
        return None, None
    
    query = f"{direccion}, {ciudad}, {pais}"
    url_base = "https://nominatim.openstreetmap.org/search"
    params = {'q': query, 'format': 'json', 'limit': 1}
    url = f"{url_base}?{urllib.parse.urlencode(params)}"
    
    req = urllib.request.Request(url, headers={'User-Agent': 'EmbassyDirectoryApp/1.0'})
    
    try:
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=10, context=ctx) as response:
            json_data = json.loads(response.read().decode())
            if len(json_data) > 0:
                lat = float(json_data[0]['lat'])
                lon = float(json_data[0]['lon'])
                return lat, lon
    except Exception as e:
        print(f"Geocoding error: {e}")
        pass
    
    return None, None


# ============================================================================
# GENERADOR DE PDF CON FOTOS
# ============================================================================
class GeneradorPDF:
    PLACEHOLDER_DATA = b'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="120" height="90" viewBox="0 0 120 90">
  <rect width="120" height="90" fill="#ecf0f1"/>
  <circle cx="60" cy="35" r="15" fill="#bdc3c7"/>
  <rect x="30" y="55" width="60" height="25" rx="3" fill="#bdc3c7"/>
  <text x="60" y="82" font-family="Arial" font-size="8" fill="#7f8c8d" text-anchor="middle">Sin foto</text>
</svg>'''
    
    @staticmethod
    def _preparar_imagen(foto_path: str, width=120, height=90) -> RLImage | None:
        try:
            if not foto_path or not os.path.exists(foto_path):
                return RLImage(io.BytesIO(GeneradorPDF.PLACEHOLDER_DATA), width=width, height=height)
            
            img = Image.open(foto_path)
            if img.mode not in ['RGB', 'RGBA']:
                img = img.convert('RGB')
            img.thumbnail((width, height), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            img.save(buffer, format='JPEG', quality=85)
            buffer.seek(0)
            return RLImage(buffer, width=width, height=height)
        except Exception as e:
            print(f"⚠️ Error procesando imagen: {e}")
            return RLImage(io.BytesIO(GeneradorPDF.PLACEHOLDER_DATA), width=width, height=height)

    @staticmethod
    def exportar_a_pdf(resultados: List[Dict], filtros: Dict, filepath: str) -> bool:
        try:
            doc = SimpleDocTemplate(filepath, pagesize=letter, rightMargin=50, leftMargin=50, topMargin=60, bottomMargin=40)
            elements = []
            styles = getSampleStyleSheet()
            title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], fontSize=22, textColor=colors.HexColor('#2c3e50'), spaceAfter=20, alignment=1, fontName='Helvetica-Bold')
            subtitle_style = ParagraphStyle('Subtitle', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#7f8c8d'), spaceAfter=15, alignment=1)
            heading_style = ParagraphStyle('CardHeading', parent=styles['Heading2'], fontSize=13, textColor=colors.HexColor('#2c3e50'), spaceAfter=8, fontName='Helvetica-Bold')
            normal_style = ParagraphStyle('CardNormal', parent=styles['Normal'], fontSize=9, textColor=colors.black, spaceAfter=4, leading=11)
            
            elements.append(Paragraph("🌍 Directorio de Embajadas y Consulados", title_style))
            filtro_text = f"<b>Búsqueda:</b> {filtros.get('pais_origen','')} → {filtros.get('pais_destino','')}"
            if filtros.get('tipo') and filtros['tipo'] != 'Todos': filtro_text += f" | <b>Tipo:</b> {filtros['tipo']}"
            if filtros.get('ciudad'): filtro_text += f" | <b>Ciudad:</b> {filtros['ciudad']}"
            elements.append(Paragraph(filtro_text, subtitle_style))
            elements.append(Paragraph(f"<b>Total:</b> {len(resultados)} registro(s)", subtitle_style))
            elements.append(Spacer(1, 0.2*inch))
            elements.append(Paragraph("<hr/>", normal_style))
            elements.append(Spacer(1, 0.15*inch))
            
            for i, emb in enumerate(resultados, 1):
                titulo = f"{i}. {emb.get('tipo', '').upper()} — {emb.get('ciudad', '')}"
                if emb.get('codigo_postal'): titulo += f" ({emb['codigo_postal']})"
                elements.append(Paragraph(titulo, heading_style))
                
                foto_path = emb.get('foto_path', '').strip()
                img_obj = GeneradorPDF._preparar_imagen(foto_path, width=110, height=85)
                
                datos = []
                if emb.get('direccion'): datos.append(f"<b>📍 Dirección:</b> {emb['direccion']}")
                if emb.get('telefono'): datos.append(f"<b>📞 Teléfono:</b> {emb['telefono']}")
                if emb.get('email'): datos.append(f"<b>📧 Email:</b> {emb['email']}")
                if emb.get('web'): datos.append(f"<b>🌐 Web:</b> {emb['web'].replace('https://', '').replace('http://', '')[:40]}")
                if emb.get('latitud') and emb.get('longitud'): datos.append(f"<b>🗺️ Coordenadas:</b> {emb['latitud']}, {emb['longitud']}")
                datos_text = "<br/>".join(datos) if datos else "<i>Sin datos de contacto</i>"
                
                tabla_datos = [[img_obj, Paragraph(datos_text, normal_style)]]
                t = Table(tabla_datos, colWidths=[1.4*inch, None])
                t.setStyle(TableStyle([('VALIGN', (0,0), (-1,-1), 'TOP'), ('LEFTPADDING', (0,0), (-1,-1), 0), ('RIGHTPADDING', (0,0), (-1,-1), 0), ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 8)]))
                elements.append(t)
                elements.append(Spacer(1, 0.15*inch))
                if i < len(resultados):
                    elements.append(Paragraph("<hr/>", normal_style))
                    elements.append(Spacer(1, 0.15*inch))
            
            footer = f"<i>Generado el {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')} | Directorio de Embajadas v1.0</i>"
            elements.append(Spacer(1, 0.3*inch))
            elements.append(Paragraph(footer, ParagraphStyle('Footer', parent=styles['Normal'], fontSize=8, textColor=colors.grey, alignment=1)))
            doc.build(elements)
            return True
        except Exception as e:
            print(f"❌ Error al generar PDF: {e}")
            return False


# ============================================================================
# VENTANAS
# ============================================================================
class VentanaHistorial(tk.Toplevel):
    def __init__(self, parent, db: BaseDeDatosSQLite, reload_search_callback):
        super().__init__(parent)
        self.db = db; self.reload_callback = reload_search_callback
        self.title("📜 Historial de Búsquedas"); self.geometry("900x500"); self.configure(bg='#f5f6fa')
        self.transient(parent); self.grab_set()
        tk.Label(self, text="Historial de Búsquedas Recientes", font=('Arial', 14, 'bold'), bg='#f5f6fa').pack(pady=10)
        frame_tree = tk.Frame(self, bg='#f5f6fa'); frame_tree.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        cols = ("id", "fecha", "origen", "destino", "tipo", "ciudad", "cp", "resultados")
        self.tree = ttk.Treeview(frame_tree, columns=cols, show="headings", height=15)
        for c in cols:
            self.tree.heading(c, text=c.capitalize(), anchor=tk.W)
            w = 100 if c not in ["id", "cp", "resultados"] else (30 if c=="id" else (60 if c=="cp" else 40))
            self.tree.column(c, width=w)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll = ttk.Scrollbar(frame_tree, orient="vertical", command=self.tree.yview); scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=scroll.set); self.tree.bind("<Double-1>", self.repetir_busqueda)
        frame_btns = tk.Frame(self, bg='#f5f6fa'); frame_btns.pack(pady=10)
        tk.Button(frame_btns, text="🔄 Actualizar", command=self.cargar_historial, bg='#3498db', fg='white', font=('Arial',10,'bold')).pack(side=tk.LEFT, padx=5)
        tk.Button(frame_btns, text="🗑️ Limpiar", command=self.limpiar, bg='#e74c3c', fg='white', font=('Arial',10,'bold')).pack(side=tk.LEFT, padx=5)
        tk.Button(frame_btns, text="Cerrar", command=self.destroy, bg='#95a5a6', fg='white', font=('Arial',10,'bold')).pack(side=tk.LEFT, padx=5)
        self.cargar_historial()

    def cargar_historial(self):
        for i in self.tree.get_children(): self.tree.delete(i)
        for h in self.db.obtener_historial(): self.tree.insert("", tk.END, iid=h['id'], values=(h['id'], h['fecha'], h['pais_origen'], h['pais_destino'], h['tipo'], h['ciudad'], h['codigo_postal'], h['resultados']))

    def repetir_busqueda(self, event):
        sel = self.tree.selection()
        if not sel: return
        item = self.tree.item(sel[0])['values']
        filtros = {"pais_origen": item[2], "pais_destino": item[3], "tipo": item[4], "ciudad": item[5], "codigo_postal": item[6]}
        self.reload_callback(filtros); self.destroy()

    def limpiar(self):
        if not MODO_ADMIN: return messagebox.showinfo("Info", "Historial de solo lectura")
        if messagebox.askyesno("Confirmar", "¿Borrar todo el historial?"): self.db.limpiar_historial(); self.cargar_historial()


class VentanaFormularioEmbajada(tk.Toplevel):
    def __init__(self, parent, db: BaseDeDatosSQLite, refresh_callback, modo: str = "agregar", datos: Dict = None):
        if not MODO_ADMIN:
            messagebox.showwarning("Acceso Restringido", "La edición de registros está desactivada en esta versión.")
            return
        super().__init__(parent)
        self.db, self.modo, self.datos, self.refresh = db, modo, datos or {}, refresh_callback
        self.title("➕ Agregar Sede" if modo == "agregar" else "✏️ Editar Sede")
        self.geometry("650x720"); self.configure(bg='#f5f6fa'); self.transient(parent); self.grab_set()
        self.ruta_foto_actual = self.datos.get("foto_path", "")
        self.crear_widgets()

    def crear_widgets(self):
        tk.Label(self, text="Información de la Sede Diplomática", font=('Arial', 14, 'bold'), bg='#f5f6fa', fg='#2c3e50').pack(pady=15)
        frm = tk.Frame(self, bg='#f5f6fa'); frm.pack(fill=tk.BOTH, expand=True, padx=25, pady=5)
        self.entries = {}
        key_map = {"pa_origen": "pais_origen", "pa_destino": "pais_destino", "cp": "codigo_postal", "lat": "latitud", "lon": "longitud"}
        campos = [("pa_origen","País Origen*","c_p"),("pa_destino","País Destino*","c_p"),("tipo","Tipo*","c_t"),
                  ("ciudad","Ciudad*","e"),("cp","Código Postal","e"),("direccion","Dirección*","e_g"),
                  ("telefono","Teléfono*","e"),("email","Email*","e"),("web","Sitio Web","e"),
                  ("lat","Latitud","e_c"),("lon","Longitud","e_c")]
        for k,l,t in campos:
            f = tk.Frame(frm, bg='#f5f6fa'); f.pack(fill=tk.X, pady=5)
            tk.Label(f, text=l, bg='#f5f6fa', font=('Arial', 9, 'bold'), width=14, anchor='w').pack(side=tk.LEFT)
            db_key = key_map.get(k, k); raw_val = self.datos.get(db_key); val = str(raw_val) if raw_val not in (None, "") else ""
            if t=="c_p": w = ttk.Combobox(f, values=self.db.obtener_paises(), width=25); w.set(val)
            elif t=="c_t": w = ttk.Combobox(f, values=["Embajada","Consulado","Oficina Comercial","Delegación"], width=25); w.set(val if val else "Embajada")
            elif t=="e_g": 
                w = tk.Entry(f, width=28); w.insert(0, val)
                b = tk.Button(f, text="🌍Geo", command=self.geocodificar, bg='#16a085', fg='white', font=('Arial',8,'bold')); b.pack(side=tk.RIGHT)
                self.btn_geo, self.lbl_geo = b, tk.Label(f, text="", bg='#f5f6fa', font=('Arial',8)); self.lbl_geo.pack(side=tk.RIGHT, padx=5)
            elif t=="e_c": w = tk.Entry(f, width=10, justify=tk.CENTER); w.insert(0, val)
            else: w = tk.Entry(f, width=28); w.insert(0, val)
            w.pack(side=tk.LEFT, padx=3); self.entries[k] = w

        f_foto = tk.Frame(frm, bg='#f5f6fa'); f_foto.pack(fill=tk.X, pady=5)
        tk.Label(f_foto, text="Foto Local:", bg='#f5f6fa', font=('Arial', 9, 'bold'), width=14, anchor='w').pack(side=tk.LEFT)
        nombre_archivo = os.path.basename(self.ruta_foto_actual) if self.ruta_foto_actual else "Ninguna seleccionada"
        self.lbl_ruta_foto = tk.Label(f_foto, text=nombre_archivo, bg='#f5f6fa', fg='#7f8c8d', width=25, anchor='w'); self.lbl_ruta_foto.pack(side=tk.LEFT, padx=3)
        btn_seleccionar = tk.Button(f_foto, text="📂 Seleccionar", command=self.seleccionar_foto, bg='#3498db', fg='white', font=('Arial',8,'bold')); btn_seleccionar.pack(side=tk.LEFT, padx=3)
        btn_borrar = tk.Button(f_foto, text="❌ Borrar", command=self.borrar_foto, bg='#e74c3c', fg='white', font=('Arial',8,'bold')); btn_borrar.pack(side=tk.LEFT, padx=3)

        fb = tk.Frame(self, bg='#f5f6fa'); fb.pack(pady=15)
        tk.Button(fb, text="💾 Guardar" if self.modo=="agregar" else "🔄 Actualizar", command=self.guardar, bg='#27ae60', fg='white', font=('Arial',11,'bold'), padx=15).pack(side=tk.LEFT, padx=5)
        tk.Button(fb, text="❌ Cancelar", command=self.destroy, bg='#e74c3c', fg='white', font=('Arial',11,'bold'), padx=15).pack(side=tk.LEFT, padx=5)

    def seleccionar_foto(self):
        filepath = filedialog.askopenfilename(title="Seleccionar Imagen", filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.bmp *.gif")])
        if filepath: self.ruta_foto_actual = os.path.abspath(filepath.strip()); self.lbl_ruta_foto.config(text=os.path.basename(self.ruta_foto_actual), fg='#2c3e50')

    def borrar_foto(self): self.ruta_foto_actual = ""; self.lbl_ruta_foto.config(text="Ninguna seleccionada", fg='#7f8c8d')

    def geocodificar(self):
        d,c,p = self.entries["direccion"].get().strip(), self.entries["ciudad"].get().strip(), self.entries["pa_origen"].get().strip()
        self.lbl_geo.config(text="⏳ Buscando..."); self.btn_geo.config(state=tk.DISABLED); self.update_idletasks()
        lat, lon = geocodificar_direccion(d,c,p); self.btn_geo.config(state=tk.NORMAL)
        if lat and lon: self.entries["lat"].delete(0, tk.END); self.entries["lat"].insert(0, str(round(lat, 6))); self.entries["lon"].delete(0, tk.END); self.entries["lon"].insert(0, str(round(lon, 6))); self.lbl_geo.config(text="✅ Obtenido", fg='green')
        else: self.lbl_geo.config(text="❌ Fallo", fg='red')

    def guardar(self):
        v = lambda k: self.entries[k].get().strip()
        if not all([v("pa_origen"),v("pa_destino"),v("tipo"),v("ciudad"),v("direccion"),v("telefono"),v("email")]): return messagebox.showerror("Error", "Complete campos obligatorios (*)")
        lat, lon = (float(v("lat")), float(v("lon"))) if v("lat") and v("lon") else (None, None)
        data = {"pais_origen": v("pa_origen").title(), "pais_destino": v("pa_destino").title(), "tipo": v("tipo"), "ciudad": v("ciudad").title(), "codigo_postal": v("cp"), "direccion": v("direccion"), "telefono": v("telefono"), "email": v("email"), "web": v("web") if v("web").startswith('http') else (f"https://{v('web')}" if v("web") else ""), "latitud": lat, "longitud": lon, "foto_path": self.ruta_foto_actual}
        try:
            ok = self.db.agregar_embajada(data) if self.modo=="agregar" else self.db.editar_embajada(self.datos["id"], data)
            if ok: messagebox.showinfo("Éxito", "Guardado correctamente"); self.refresh(); self.destroy()
            else: messagebox.showerror("Error", "No se pudo guardar.")
        except Exception as e: messagebox.showerror("Error de Base de Datos", f"Detalles: {str(e)}")


class VentanaResultados(tk.Toplevel):
    def __init__(self, parent, db: BaseDeDatosSQLite, resultados, filtros, refresh_callback):
        super().__init__(parent)
        self.db, self.resultados, self.filtros, self.refresh = db, resultados, filtros, refresh_callback
        self.imagenes_cache = {}; self.title("Resultados"); self.geometry("980x720"); self.configure(bg='#f0f0f0')
        self.transient(parent); self.grab_set(); self.crear_ui()
    
    def crear_ui(self):
        ft = tk.Frame(self, bg='#2c3e50', height=50); ft.pack(fill=tk.X); ft.pack_propagate(False)
        txt = f"🔍 {self.filtros['pais_origen']} → {self.filtros['pais_destino']}"
        if self.filtros.get('ciudad'): txt += f" | 📍 {self.filtros['ciudad']}"
        if self.filtros.get('codigo_postal'): txt += f" | ✉️ {self.filtros['codigo_postal']}"
        if self.filtros.get('tipo','Todos')!='Todos': txt += f" | 🏛️ {self.filtros['tipo']}"
        tk.Label(ft, text=txt, font=('Arial',12,'bold'), bg='#2c3e50', fg='white').pack(pady=10)
        fm = tk.Frame(self, bg='#f0f0f0'); fm.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)
        self.canvas = tk.Canvas(fm, bg='#f0f0f0', highlightthickness=0)
        sc = ttk.Scrollbar(fm, orient="vertical", command=self.canvas.yview)
        self.fc = tk.Frame(self.canvas, bg='#f0f0f0')
        self.fc.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0,0), window=self.fc, anchor="nw"); self.canvas.configure(yscrollcommand=sc.set)
        self.canvas.pack(side="left", fill="both", expand=True); sc.pack(side="right", fill="y")
        self.mostrar()
        fb = tk.Frame(self, bg='#f0f0f0'); fb.pack(pady=10, fill=tk.X, padx=15)
        tk.Button(fb, text="📥 Exportar CSV", command=self.exportar_csv, bg='#2980b9', fg='white', font=('Arial',10,'bold')).pack(side=tk.LEFT, padx=5)
        tk.Button(fb, text="📄 Exportar PDF", command=self.exportar_pdf, bg='#e74c3c', fg='white', font=('Arial',10,'bold')).pack(side=tk.LEFT, padx=5)
        tk.Button(fb, text="🔄 Refrescar", command=self._refresh, bg='#f39c12', fg='white', font=('Arial',10,'bold')).pack(side=tk.RIGHT, padx=5)
        tk.Button(fb, text="❌ Cerrar", command=self.destroy, bg='#95a5a6', fg='white', font=('Arial',10,'bold')).pack(side=tk.RIGHT, padx=5)

    def cargar_imagen_local(self, path: str) -> ImageTk.PhotoImage | None:
        if path in self.imagenes_cache: return self.imagenes_cache[path]
        if not path or not path.strip(): return None
        path = os.path.normpath(path.strip())
        if not os.path.exists(path):
            print(f"⚠️ FOTO NO ENCONTRADA: '{path}'")
            try:
                script_dir = os.path.dirname(os.path.abspath(__file__))
                fallback_path = os.path.join(script_dir, 'fotos', os.path.basename(path))
                if os.path.exists(fallback_path): path = fallback_path; print(f"✅ Ruta alternativa usada: '{path}'")
                else: print(f"❌ Ruta alternativa tampoco existe: '{fallback_path}'"); return None
            except Exception as e: print(f"❌ Error buscando ruta alternativa: {e}"); return None
        try:
            img = Image.open(path)
            if img.mode != 'RGB': img = img.convert('RGB')
            img = img.resize((140, 100), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(img); self.imagenes_cache[path] = photo; print(f"✅ Imagen cargada correctamente: {os.path.basename(path)}"); return photo
        except Exception as e: print(f"❌ Error PIL cargando '{path}': {e}"); return None

    def mostrar(self):
        for w in self.fc.winfo_children(): w.destroy()
        if not self.resultados: tk.Label(self.fc, text="Sin coincidencias.", font=('Arial',12), bg='#f0f0f0', fg='#7f8c8d').pack(pady=50); return
        for i,e in enumerate(self.resultados,1): self.tarjeta(e,i)

    def tarjeta(self, e: Dict, n: int):
        c = tk.Frame(self.fc, bg='white', relief=tk.RAISED, borderwidth=1); c.pack(fill=tk.X, pady=8, padx=5)
        tk.Frame(c, bg='#3498db', height=30).pack(fill=tk.X)
        tk.Label(c, text=f"{e['tipo'].upper()} #{n} | {e['ciudad']} ({e.get('codigo_postal','CP:-')})", font=('Arial',10,'bold'), bg='#3498db', fg='white', anchor='w', padx=10).pack(fill=tk.X)
        fi = tk.Frame(c, bg='white'); fi.pack(fill=tk.X, padx=10, pady=6)
        for l,v in [("📍 Dir:",e.get('direccion','')),("📞 Tel:",e.get('telefono','')),("📧 Email:",e.get('email','')),("🌐 Web:",e.get('web',''))]:
            if v: f=tk.Frame(fi,bg='white'); f.pack(fill=tk.X,pady=2); tk.Label(f,text=l,bg='white',font=('Arial',9,'bold'),width=10).pack(side=tk.LEFT); tk.Label(f,text=v,bg='white',font=('Arial',9),wraplength=650).pack(side=tk.LEFT, fill=tk.X, expand=True)
        foto_path = e.get('foto_path', '').strip()
        if foto_path:
            f_img = tk.Frame(fi, bg='#f8f9fa', width=145, height=105); f_img.pack(fill=tk.X, pady=5); f_img.pack_propagate(False)
            img = self.cargar_imagen_local(foto_path); self._mostrar_imagen(f_img, img)
        else:
            f_img = tk.Frame(fi, bg='#f8f9fa', width=145, height=105); f_img.pack(fill=tk.X, pady=5); f_img.pack_propagate(False); tk.Label(f_img, text="Sin Foto", bg='#f8f9fa', fg='#95a5a6').place(relx=0.5, rely=0.5, anchor='center')

        fb = tk.Frame(c, bg='white'); fb.pack(fill=tk.X, padx=10, pady=6)
        if MODO_ADMIN:
            tk.Button(fb, text="✏️ Editar", command=lambda: VentanaFormularioEmbajada(self,self.db,self._refresh,"editar",e), bg='#f39c12', fg='white', font=('Arial',9,'bold')).pack(side=tk.LEFT, padx=3)
            tk.Button(fb, text="🗑️ Eliminar", command=lambda: self.eliminar(e['id']), bg='#e74c3c', fg='white', font=('Arial',9,'bold')).pack(side=tk.LEFT, padx=3)
        
        email = e.get('email', '').strip()
        if email: tk.Button(fb, text="📧 Contactar", command=lambda: self.seleccionar_webmail(email), bg='#e67e22', fg='white', font=('Arial',9,'bold')).pack(side=tk.RIGHT, padx=3)
        if foto_path and os.path.exists(foto_path): tk.Button(fb, text="🖼️ Ver Grande", command=lambda: os.startfile(foto_path) if os.name=='nt' else os.system(f'open "{foto_path}"'), bg='#16a085', fg='white', font=('Arial',9,'bold')).pack(side=tk.RIGHT, padx=3)
        if e.get('latitud'): tk.Button(fb, text="🗺️ Maps", command=lambda: webbrowser.open(f"https://maps.google.com/?q={e['latitud']},{e['longitud']}"), bg='#27ae60', fg='white', font=('Arial',9)).pack(side=tk.RIGHT, padx=3)
        if e.get('web'): tk.Button(fb, text="🌐 Web", command=lambda: webbrowser.open(e['web']), bg='#8e44ad', fg='white', font=('Arial',9)).pack(side=tk.RIGHT, padx=3)

    def seleccionar_webmail(self, email: str):
        win = tk.Toplevel(self); win.title("📧 Seleccionar Servicio de Correo"); win.geometry("260x190"); win.configure(bg='#f5f6fa'); win.transient(self); win.grab_set()
        tk.Label(win, text=f"Enviar a:\n{email}", font=('Arial', 10, 'bold'), bg='#f5f6fa', justify=tk.CENTER).pack(pady=8)
        servicios = [("📧 Gmail", f"https://mail.google.com/mail/?view=cm&fs=1&to={urllib.parse.quote(email)}"), ("📧 Outlook", f"https://outlook.live.com/mail/0/deeplink/compose?to={urllib.parse.quote(email)}"), ("📧 Yahoo", f"https://mail.yahoo.com/d/folders/1/messages?compose=1&to={urllib.parse.quote(email)}"), ("💻 Cliente PC", f"mailto:{urllib.parse.quote(email)}")]
        for texto, url in servicios:
            btn = tk.Button(win, text=texto, bg='#3498db', fg='white', font=('Arial', 10), width=22, command=lambda u=url, w=win: (webbrowser.open(u), w.destroy())); btn.pack(pady=3)
            btn.bind("<Enter>", lambda e, b=btn: b.config(bg='#2980b9')); btn.bind("<Leave>", lambda e, b=btn: b.config(bg='#3498db'))

    def exportar_pdf(self):
        if not self.resultados: return messagebox.showwarning("Sin datos", "No hay resultados para exportar")
        filepath = filedialog.asksaveasfilename(title="Guardar PDF", defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile=f"Embajadas_{self.filtros.get('pais_origen','')}_{self.filtros.get('pais_destino','')}.pdf")
        if filepath:
            if GeneradorPDF.exportar_a_pdf(self.resultados, self.filtros, filepath): messagebox.showinfo("Éxito", f"PDF exportado correctamente a:\n{filepath}"); os.startfile(filepath) if os.name == 'nt' else os.system(f'open "{filepath}"')
            else: messagebox.showerror("Error", "No se pudo generar el PDF.")

    def exportar_csv(self):
        if not self.resultados: return messagebox.showwarning("Sin datos", "No hay resultados para exportar")
        filepath = filedialog.asksaveasfilename(title="Guardar CSV", defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile=f"Embajadas_{self.filtros.get('pais_origen','')}_{self.filtros.get('pais_destino','')}.csv")
        if filepath:
            if BaseDeDatosSQLite.exportar_a_csv(self.resultados, filepath): messagebox.showinfo("Éxito", f"CSV exportado correctamente a:\n{filepath}")
            else: messagebox.showerror("Error", "No se pudo exportar el CSV")

    def _mostrar_imagen(self, frame, img):
        for w in frame.winfo_children(): w.destroy()
        if img: lbl = tk.Label(frame, image=img, bg='#f8f9fa'); lbl.image = img; lbl.pack(expand=True)
        else: tk.Label(frame, text="📷 Error/Cargando", bg='#f8f9fa', fg='#95a5a6', font=('Arial',8)).pack(expand=True)

    def eliminar(self, id_e):
        if messagebox.askyesno("Confirmar", "¿Eliminar permanentemente?"):
            if self.db.eliminar_embajada(id_e): messagebox.showinfo("Éxito", "Eliminado"); self._refresh()
            else: messagebox.showerror("Error", "No se pudo eliminar")

    def _refresh(self): self.resultados = self.db.buscar_embajadas(**self.filtros); self.imagenes_cache.clear(); self.mostrar(); self.canvas.configure(scrollregion=self.canvas.bbox("all"))


class AplicacionPrincipal(tk.Tk):
    def __init__(self):
        super().__init__()
        titulo = "🌍 Directorio Mundial de Embajadas" if MODO_ADMIN else "🌍 Directorio Mundial de Embajadas 🔒 Solo Lectura"
        self.title(titulo); self.geometry("820x580"); self.configure(bg='#ecf0f1'); self.resizable(False, False)
        self.db = BaseDeDatosSQLite(); self.ultimos_filtros = {}; self.crear_widgets()
        self.protocol("WM_DELETE_WINDOW", self.cerrar_app)

    def crear_widgets(self):
        tk.Frame(self, bg='#2c3e50', height=70).pack(fill=tk.X)
        tk.Label(self, text="🌍 Directorio de Embajadas y Consulados", font=('Arial',18,'bold'), bg='#2c3e50', fg='white').place(relx=0.5, rely=0.08, anchor='center')
        fs = tk.Frame(self, bg='#ecf0f1'); fs.pack(pady=25, padx=50, fill=tk.X)
        for lbl, attr in [("País Origen:","combo_origen"),("País Destino:","combo_destino")]:
            tk.Label(fs, text=lbl, font=('Arial',11,'bold'), bg='#ecf0f1').pack(anchor='w')
            setattr(self, attr, ttk.Combobox(fs, values=self.db.obtener_paises(), state="readonly", font=('Arial',11)))
            getattr(self, attr).pack(fill=tk.X, pady=(5,12))
        ff = tk.Frame(fs, bg='#ecf0f1'); ff.pack(fill=tk.X, pady=(5,15))
        tk.Label(ff, text="Tipo:", font=('Arial',10,'bold'), bg='#ecf0f1').pack(side=tk.LEFT)
        self.cb_tipo = ttk.Combobox(ff, values=["Todos","Embajada","Consulado","Oficina Comercial"], state="readonly", font=('Arial',10), width=15); self.cb_tipo.set("Todos"); self.cb_tipo.pack(side=tk.LEFT, padx=5)
        tk.Label(ff, text="Ciudad:", font=('Arial',10,'bold'), bg='#ecf0f1').pack(side=tk.LEFT, padx=(15,0)); self.ent_ciudad = tk.Entry(ff, font=('Arial',10), width=18); self.ent_ciudad.pack(side=tk.LEFT, padx=3)
        tk.Label(ff, text="CP:", font=('Arial',10,'bold'), bg='#ecf0f1').pack(side=tk.LEFT, padx=(15,0)); self.ent_cp = tk.Entry(ff, font=('Arial',10), width=10); self.ent_cp.pack(side=tk.LEFT, padx=3)
        
        fb = tk.Frame(self, bg='#ecf0f1'); fb.pack(pady=10)
        tk.Button(fb, text="🔍 Buscar", command=self.buscar, bg='#3498db', fg='white', font=('Arial',12,'bold')).pack(side=tk.LEFT, padx=8)
        if MODO_ADMIN:
            tk.Button(fb, text="➕ Agregar", command=lambda: VentanaFormularioEmbajada(self,self.db,self.act_combos,"agregar"), bg='#27ae60', fg='white', font=('Arial',12,'bold')).pack(side=tk.LEFT, padx=8)
        tk.Button(fb, text="📜 Historial", command=self.ver_historial, bg='#8e44ad', fg='white', font=('Arial',12,'bold')).pack(side=tk.LEFT, padx=8)
        tk.Button(fb, text="🔄 Limpiar", command=self.limpiar, bg='#95a5a6', fg='white', font=('Arial',12,'bold')).pack(side=tk.LEFT, padx=8)

    def act_combos(self): v = self.db.obtener_paises(); self.combo_origen['values'] = v; self.combo_destino['values'] = v

    def buscar(self):
        po, pd = self.combo_origen.get(), self.combo_destino.get()
        if not po or not pd: return messagebox.showwarning("Campos", "Seleccione origen y destino")
        if po == pd: return messagebox.showwarning("Error", "Origen y destino deben ser distintos")
        try:
            self.ultimos_filtros = {
                "pais_origen": po, "pais_destino": pd,
                "tipo": self.cb_tipo.get(), "ciudad": self.ent_ciudad.get(),
                "codigo_postal": self.ent_cp.get()
            }
            res = self.db.buscar_embajadas(**self.ultimos_filtros)
            self.db.guardar_en_historial(self.ultimos_filtros, len(res))
            VentanaResultados(self, self.db, res, self.ultimos_filtros, self._refrescar_busqueda)
        except Exception as e:
            messagebox.showerror("Error al mostrar resultados", 
                f"No se pudo abrir la ventana de resultados.\n\n"
                f"🔍 Diagnóstico rápido:\n"
                f"1. ¿El archivo 'embajadas.db' está en la MISMA carpeta que el .exe?\n"
                f"2. ¿Las rutas de las fotos apuntan a archivos que existen?\n\n"
                f"📄 Detalle técnico:\n{str(e)}")
            import traceback
            traceback.print_exc()

    def _refrescar_busqueda(self): 
        if self.ultimos_filtros: self.buscar()

    def ver_historial(self): VentanaHistorial(self, self.db, self.ejecutar_desde_historial)

    def ejecutar_desde_historial(self, filtros):
        self.combo_origen.set(filtros["pais_origen"]); self.combo_destino.set(filtros["pais_destino"])
        self.cb_tipo.set(filtros.get("tipo","Todos")); self.ent_ciudad.delete(0,tk.END); self.ent_ciudad.insert(0, filtros.get("ciudad",""))
        self.ent_cp.delete(0,tk.END); self.ent_cp.insert(0, filtros.get("codigo_postal","")); self.ultimos_filtros = filtros
        res = self.db.buscar_embajadas(**filtros); VentanaResultados(self, self.db, res, filtros, self._refrescar_busqueda)

    def limpiar(self): self.combo_origen.set(''); self.combo_destino.set(''); self.cb_tipo.set("Todos"); self.ent_ciudad.delete(0,tk.END); self.ent_cp.delete(0,tk.END); self.ultimos_filtros = {}

    def cerrar_app(self): self.db.cerrar(); self.destroy()


if __name__ == "__main__":
    app = AplicacionPrincipal()
    app.mainloop()
