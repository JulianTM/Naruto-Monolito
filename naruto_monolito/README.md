
# Naruto Monolito (Flask + SQLite)

Proyecto monolítico **cliente-servidor** con Flask y SQLite para gestionar **Ninjas, Aldeas, Jutsus, Misiones y Asignaciones**, cumpliendo los requerimientos:
- CRUD de ninjas (con rango, stats, aldea, jutsus)
- CRUD de misiones (rango D–S, recompensa, requisito mínimo)
- Asignación de misiones con **validación de rango**
- Listados (reportes) generados desde el servidor
- Cliente web mínimo con HTML simple (plantillas Jinja)

## Requisitos
- Python 3.10+
- pip

## Instalación y ejecución
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Inicializar base de datos y datos de ejemplo
flask --app app.py init-db
flask --app app.py seed

# Ejecutar
flask --app app.py run
# o python app.py
```

Abre `http://127.0.0.1:5000` en el navegador.

## Estructura
```
app.py
templates/
  base.html
  index.html
  aldeas.html
  jutsus.html
  ninjas.html
  misiones.html
  asignaciones.html
requirements.txt
uml.puml          # Diagrama de clases (PlantUML)
erd.mmd           # ERD (Mermaid)
```

## Notas
- Base de datos: SQLite (archivo `naruto.db`).
- El seed crea aldeas, jutsus y dos ninjas de ejemplo.

## Entregables que cubre
- **Código fuente** monolítico en un solo repo.
- **Diagramas** (UML y MER) incluidos como texto.
- **README** con instrucciones para correr.
```
