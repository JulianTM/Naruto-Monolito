# ------------------------------
# Librerías que usa el proyecto
# ------------------------------
# Flask: para la parte web (rutas, plantillas, alertas, etc.)
# SQLAlchemy: para manejar la base de datos sin escribir SQL directamente.
# enum: para manejar valores fijos (rango, tipo, etc.)
# io, csv y make_response: los usamos luego para exportar información (reportes en CSV).
from flask import Flask, render_template, request, redirect, url_for, flash, make_response
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint
import enum
import io
import csv
import os

# ------------------------------
# Configuración inicial del proyecto
# ------------------------------
# Creamos la app Flask y le decimos cómo conectarse a la base de datos.
app = Flask(__name__)
app.config["SECRET_KEY"] = "dev"  # Sirve para manejar las sesiones y mensajes flash (si fuera en producción, se cambia)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///naruto.db"  # La base de datos local (SQLite)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False  # Desactiva notificaciones internas para ahorrar recursos
db = SQLAlchemy(app)  # Conectamos Flask con SQLAlchemy

# ------------------------------
# Enumeraciones (valores fijos)
# ------------------------------
# En vez de escribir “Genin” o “Jōnin” a mano, se define como Enum
# Así se evita que alguien escriba mal un rango.
class RangoNinja(enum.Enum):
    Genin = "Genin"
    Chunin = "Chūnin"
    Jonin = "Jōnin"

# Rango de dificultad de las misiones (de D a S)
class RangoMision(enum.Enum):
    D = "D"
    C = "C"
    B = "B"
    A = "A"
    S = "S"

# ------------------------------
# Relación muchos a muchos (Ninja ↔ Jutsu)
# ------------------------------
# Un ninja puede tener varios jutsus y un jutsu puede pertenecer a varios ninjas.
# Para eso se usa esta tabla intermedia llamada “ninja_jutsu”.
ninja_jutsu = db.Table(
    "ninja_jutsu",
    db.Column("ninja_id", db.Integer, db.ForeignKey("ninja.id"), primary_key=True),
    db.Column("jutsu_id", db.Integer, db.ForeignKey("jutsu.id"), primary_key=True),
)

# ------------------------------
# Modelo: Aldea
# ------------------------------
# Representa una aldea (como Konoha, Suna, etc.)
class Aldea(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), unique=True, nullable=False)
    # Una aldea puede tener varios ninjas (relación 1 a muchos)
    # Si se borra la aldea, también se borran sus ninjas.
    ninjas = db.relationship("Ninja", back_populates="aldea", cascade="all, delete", lazy="dynamic")

# ------------------------------
# Modelo: Jutsu
# ------------------------------
# Lista los jutsus (técnicas) que los ninjas pueden aprender.
class Jutsu(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), unique=True, nullable=False)
    descripcion = db.Column(db.Text, default="")  # Descripción corta del jutsu

# ------------------------------
# Modelo: Ninja
# ------------------------------
# Aquí guardamos la información de cada ninja (nombre, rango, aldea, etc.)
class Ninja(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    rango = db.Column(db.Enum(RangoNinja), nullable=False, default=RangoNinja.Genin)
    ataque = db.Column(db.Integer, nullable=False, default=10)
    defensa = db.Column(db.Integer, nullable=False, default=10)
    chakra = db.Column(db.Integer, nullable=False, default=10)
    
    # Relación con la aldea (cada ninja pertenece a una)
    aldea_id = db.Column(db.Integer, db.ForeignKey("aldea.id"), nullable=False)
    aldea = db.relationship("Aldea", back_populates="ninjas")

    # Relación con los jutsus (tabla intermedia)
    jutsus = db.relationship("Jutsu", secondary=ninja_jutsu, lazy="subquery")

    # Relación con asignaciones (misiones que tiene ese ninja)
    asignaciones = db.relationship("Asignacion", back_populates="ninja", cascade="all, delete-orphan")

    # Restricción que evita poner valores negativos en ataque, defensa o chakra.
    __table_args__ = (
        CheckConstraint("ataque >= 0 AND defensa >= 0 AND chakra >= 0", name="stats_no_negativas"),
    )


# ------------------------------
# Modelo: Misión
# ------------------------------
# Guarda las misiones del sistema. Cada misión tiene un rango (D..S),
# una recompensa y un requisito mínimo de rango que debe cumplir el ninja.
class Mision(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)  # nombre visible de la misión
    rango = db.Column(db.Enum(RangoMision), nullable=False, default=RangoMision.D)  # dificultad
    recompensa = db.Column(db.Integer, nullable=False, default=0)  # pago/recompensa
    requisito_minimo = db.Column(db.Enum(RangoNinja), nullable=False, default=RangoNinja.Genin)  # filtro por rango
    # Relación 1:N con Asignacion. Si borro la misión, caen sus asignaciones (limpieza).
    asignaciones = db.relationship("Asignacion", back_populates="mision", cascade="all, delete-orphan")

# ------------------------------
# Enum: Estado de la Asignación
# ------------------------------
# Simple: cuando se crea queda "Asignada" y luego la puedes marcar "Completada".
class EstadoAsignacion(enum.Enum):
    Asignada = "Asignada"
    Completada = "Completada"

# ------------------------------
# Modelo: Asignación (Ninja ↔ Misión)
# ------------------------------
# Representa que un ninja X tiene la misión Y con un estado.
class Asignacion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    # Claves foráneas (lo amarran a Ninja y Mision)
    ninja_id = db.Column(db.Integer, db.ForeignKey("ninja.id"), nullable=False)
    mision_id = db.Column(db.Integer, db.ForeignKey("mision.id"), nullable=False)
    # Estado actual (Asignada / Completada)
    estado = db.Column(db.Enum(EstadoAsignacion), nullable=False, default=EstadoAsignacion.Asignada)
    # Relaciones inversas para navegar fácil desde Python
    ninja = db.relationship("Ninja", back_populates="asignaciones")
    mision = db.relationship("Mision", back_populates="asignaciones")

# ------------------------------
# Helper: convertir rango a “número” para comparar
# ------------------------------
# Ej: Genin(0) < Chunin(1) < Jonin(2). Con esto verifico si un ninja
# cumple el requisito de una misión.
def rango_ninja_orden(r: RangoNinja) -> int:
    orden = [RangoNinja.Genin, RangoNinja.Chunin, RangoNinja.Jonin]
    return orden.index(r)

# ------------------------------
# Rutas (vistas web)
# ------------------------------

# Home sencillo (landing con links a los módulos)
@app.route("/")
def index():
    return render_template("index.html")

# ---------- Aldeas ----------
@app.route("/aldeas")
def aldeas_list():
    # Traigo las aldeas ordenadas por nombre para verlas bonito en la tabla
    aldeas = Aldea.query.order_by(Aldea.nombre).all()
    return render_template("aldeas.html", aldeas=aldeas)

@app.route("/aldeas/new", methods=["POST"])
def aldeas_new():
    # Tomo el nombre del formulario y le quito espacios de más
    nombre = request.form.get("nombre", "").strip()

    # Validación básica: no dejarlo vacío
    if not nombre:
        flash("El nombre es obligatorio", "error")
    else:
        # Evito duplicados por nombre
        if not Aldea.query.filter_by(nombre=nombre).first():
            db.session.add(Aldea(nombre=nombre))
            db.session.commit()
            flash("Aldea creada", "success")
        else:
            flash("Ya existe una aldea con ese nombre", "error")

    # Siempre regreso al listado (patrón PRG: Post/Redirect/Get)
    return redirect(url_for("aldeas_list"))

# ---------- Jutsus ----------
@app.route("/jutsus")
def jutsus_list():
    jutsus = Jutsu.query.order_by(Jutsu.nombre).all()
    return render_template("jutsus.html", jutsus=jutsus)

@app.route("/jutsus/new", methods=["POST"])
def jutsus_new():
    nombre = request.form.get("nombre", "").strip()
    descripcion = request.form.get("descripcion", "").strip()

    if not nombre:
        flash("El nombre es obligatorio", "error")
    else:
        # Evito crear dos jutsus con el mismo nombre
        if not Jutsu.query.filter_by(nombre=nombre).first():
            db.session.add(Jutsu(nombre=nombre, descripcion=descripcion))
            db.session.commit()
            flash("Jutsu creado", "success")
        else:
            flash("Ya existe un jutsu con ese nombre", "error")

    return redirect(url_for("jutsus_list"))

# ---------- NINJAS ----------
@app.route("/ninjas")
def ninjas_list():
    # Traigo todos los ninjas ordenados por nombre para la tabla
    ninjas = Ninja.query.order_by(Ninja.nombre).all()
    # También las aldeas (las necesito para el combo al crear un ninja)
    aldeas = Aldea.query.order_by(Aldea.nombre).all()
    # Paso además el Enum RangoNinja para llenar el <select> en la vista
    return render_template("ninjas.html", ninjas=ninjas, aldeas=aldeas, RangoNinja=RangoNinja)

@app.route("/ninjas/new", methods=["POST"])
def ninjas_new():
    # Leo los campos del formulario
    nombre = request.form.get("nombre")
    rango = request.form.get("rango")  # viene como string con el nombre del Enum (Genin/Chunin/Jonin)
    ataque = int(request.form.get("ataque") or 10)   # si viene vacío, dejo 10 por defecto
    defensa = int(request.form.get("defensa") or 10)
    chakra  = int(request.form.get("chakra") or 10)
    aldea_id = int(request.form.get("aldea_id"))     # id de la FK hacia Aldea

    # Validación básica: no dejar crear sin nombre
    if not nombre:
        flash("El nombre es obligatorio", "error")
        return redirect(url_for("ninjas_list"))

    # Creo el objeto Ninja. Nota: convierto el string 'rango' al Enum real: RangoNinja[rango]
    ninja = Ninja(
        nombre=nombre.strip(),
        rango=RangoNinja[rango],
        ataque=ataque, defensa=defensa, chakra=chakra,
        aldea_id=aldea_id
    )

    # Persiste en BD
    db.session.add(ninja)
    db.session.commit()

    flash("Ninja registrado", "success")
    return redirect(url_for("ninjas_list"))


# ---------- MISIONES ----------
@app.route("/misiones")
def misiones_list():
    # Listo todas las misiones (las más recientes primero por id desc)
    misiones = Mision.query.order_by(Mision.id.desc()).all()
    # Paso los Enums para dibujar los selects (rango misión y requisito mínimo)
    return render_template("misiones.html", misiones=misiones, RangoMision=RangoMision, RangoNinja=RangoNinja)

@app.route("/misiones/new", methods=["POST"])
def misiones_new():
    # Campos del formulario
    nombre = request.form.get("nombre")
    rango = request.form.get("rango")  # texto con nombre del Enum (D/C/B/A/S)
    recompensa = int(request.form.get("recompensa") or 0)
    requisito = request.form.get("requisito_minimo")  # texto del Enum (Genin/Chunin/Jonin)

    # Validación mínima
    if not nombre:
        flash("El nombre es obligatorio", "error")
        return redirect(url_for("misiones_list"))

    # Creo la misión. Convierto strings a Enums igual que arriba.
    m = Mision(
        nombre=nombre.strip(),
        rango=RangoMision[rango],
        recompensa=recompensa,
        requisito_minimo=RangoNinja[requisito]
    )

    db.session.add(m)
    db.session.commit()

    flash("Misión creada", "success")
    return redirect(url_for("misiones_list"))


# ---------- ASIGNACIONES ----------
@app.route("/asignaciones")
def asignaciones_list():
    # Traigo todas las asignaciones para mostrar el historial/estado
    asignaciones = Asignacion.query.all()
    # Y necesito ninjas y misiones para armar los combos del formulario
    ninjas = Ninja.query.order_by(Ninja.nombre).all()
    misiones = Mision.query.order_by(Mision.nombre).all()
    return render_template("asignaciones.html", asignaciones=asignaciones, ninjas=ninjas, misiones=misiones)

@app.route("/asignaciones/new", methods=["POST"])
def asignaciones_new():
    # Tomo los IDs elegidos en los selects
    ninja_id = int(request.form.get("ninja_id"))
    mision_id = int(request.form.get("mision_id"))

    # Busco los objetos reales en BD
    ninja = Ninja.query.get(ninja_id)
    mision = Mision.query.get(mision_id)

    # --- Validación clave: rango suficiente ---
    # Comparo “orden numérico” de rangos: Genin(0) < Chunin(1) < Jonin(2)
    if rango_ninja_orden(ninja.rango) < rango_ninja_orden(mision.requisito_minimo):
        flash("El ninja no cumple el requisito mínimo de rango para esta misión.", "error")
        return redirect(url_for("asignaciones_list"))

    # Si cumple, creo la asignación en estado por defecto: Asignada
    asignacion = Asignacion(ninja=ninja, mision=mision)
    db.session.add(asignacion)
    db.session.commit()

    flash("Misión asignada", "success")
    return redirect(url_for("asignaciones_list"))

@app.route("/asignaciones/<int:asig_id>/completar", methods=["POST"])
def asignaciones_completar(asig_id):
    # Busco la asignación; si no existe, 404
    a = Asignacion.query.get_or_404(asig_id)
    # Actualizo estado a Completada
    a.estado = EstadoAsignacion.Completada
    db.session.commit()

    flash("Misión marcada como completada", "success")
    return redirect(url_for("asignaciones_list"))

# --- Reportes (exportación de información) ---
# Estas dos rutas permiten descargar listados (reportes) directamente del servidor
# en formato CSV. Todo lo que se muestra en la web (Ninjas y Misiones)
# también se puede exportar con estos enlaces.

@app.route("/report/ninjas/csv")
def report_ninjas_csv():
    # Traigo todos los ninjas desde la base de datos
    ninjas = Ninja.query.all()
    # Creo un archivo temporal en memoria (sin guardar nada en disco)
    output = io.StringIO()
    writer = csv.writer(output)

    # Escribo el encabezado del archivo CSV
    writer.writerow(["ID", "Nombre", "Rango", "Aldea", "Ataque", "Defensa", "Chakra"])

    # Recorro los ninjas y escribo sus datos línea por línea
    for n in ninjas:
        writer.writerow([
            n.id, n.nombre, n.rango.value,
            n.aldea.nombre, n.ataque, n.defensa, n.chakra
        ])

    # Preparo la respuesta HTTP para que el navegador lo descargue
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=ninjas.csv"
    response.headers["Content-type"] = "text/csv"
    return response


@app.route("/report/misiones/csv")
def report_misiones_csv():
    # Igual que el anterior, pero para misiones
    misiones = Mision.query.all()
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["ID", "Nombre", "Rango", "Recompensa", "Requisito mínimo"])
    for m in misiones:
        writer.writerow([
            m.id, m.nombre, m.rango.value,
            m.recompensa, m.requisito_minimo.value
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=misiones.csv"
    response.headers["Content-type"] = "text/csv"
    return response

# --- Bootstrap DB with sample data ---
# Estos comandos sirven para crear la base de datos (init-db)
# y llenarla con algunos datos de ejemplo (seed).
# Se usan desde la terminal con:
#    flask --app app.py init-db
#    flask --app app.py seed

@app.cli.command("seed")
def seed():
    """flask seed"""
    # Si no hay aldeas, agrego las principales
    if not Aldea.query.first():
        aldeas = ["Konohagakure", "Sunagakure", "Kirigakure", "Iwagakure", "Kumogakure"]
        for n in aldeas:
            db.session.add(Aldea(nombre=n))

    # Si no hay jutsus, agrego algunos conocidos
    if not Jutsu.query.first():
        for j in ["Rasengan", "Chidori", "Kage Bunshin no Jutsu"]:
            db.session.add(Jutsu(nombre=j))
    db.session.commit()

    # Si no hay ninjas, creo a Naruto y Kakashi
    if not Ninja.query.first():
        konoha = Aldea.query.filter_by(nombre="Konohagakure").first()
        n1 = Ninja(nombre="Naruto Uzumaki", rango=RangoNinja.Genin, ataque=80, defensa=60, chakra=100, aldea=konoha)
        n2 = Ninja(nombre="Kakashi Hatake", rango=RangoNinja.Jonin, ataque=85, defensa=80, chakra=90, aldea=konoha)
        db.session.add_all([n1, n2])
        db.session.commit()

    # Si no hay misiones, creo un par de ejemplo
    if not Mision.query.first():
        m1 = Mision(nombre="Escoltar al constructor Tazuna", rango=RangoMision.C, recompensa=500, requisito_minimo=RangoNinja.Genin)
        m2 = Mision(nombre="Capturar nukenin", rango=RangoMision.A, recompensa=3000, requisito_minimo=RangoNinja.Jonin)
        db.session.add_all([m1, m2])
        db.session.commit()

    print("Base de datos cargada con datos de ejemplo.")
    
# --- Init DB command ---
@app.cli.command("init-db")
def init_db():
    """flask init-db"""
    # Crea todas las tablas (aldeas, ninjas, misiones, etc.)
    db.create_all()
    print("BD creada (sqlite naruto.db)")

# --- Main ---
# Este bloque solo se ejecuta si corres el archivo directamente (python app.py)
if __name__ == "__main__":
    with app.app_context():
        db.create_all()  # se asegura de que la BD exista antes de arrancar
    app.run(debug=True)
