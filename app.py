import os
import libsql
from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)

TURSO_URL = os.environ.get("TURSO_DATABASE_URL", "libsql://TU-BASE.turso.io")
TURSO_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "TU_TOKEN_AQUI")


def get_conn():
    return libsql.connect(TURSO_URL, auth_token=TURSO_TOKEN)


def init_db():
    conn = get_conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS estudiantes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                medio_ciclo REAL NOT NULL,
                fin_ciclo REAL NOT NULL,
                asistencia REAL NOT NULL,
                promedio REAL NOT NULL,
                nota_recuperacion REAL,
                nota_final REAL NOT NULL,
                estado TEXT NOT NULL,
                aprobo INTEGER NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def evaluar_estudiante(medio_ciclo, fin_ciclo, asistencia, nota_rec=None):
    promedio = (medio_ciclo + fin_ciclo) / 2.0

    if asistencia < 70:
        return promedio, None, promedio, "REPRUEBA POR FALTAS", 0
    if promedio >= 7:
        return promedio, None, promedio, "APRUEBA", 1
    if 5 <= promedio < 7:
        if nota_rec is None:
            return promedio, None, promedio, "REQUIERE RECUPERACION", 0
        promedio_final = (promedio + nota_rec) / 2.0
        if promedio_final >= 7:
            return promedio, nota_rec, promedio_final, "APRUEBA EN RECUPERACION", 1
        return promedio, nota_rec, promedio_final, "REPRUEBA EN RECUPERACION", 0

    return promedio, None, promedio, "REPRUEBA POR NOTAS", 0


init_db()


@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    datos_previos = {}

    if request.method == "POST":
        nombre = (request.form.get("nombre") or "").strip()
        datos_previos = {
            "nombre": nombre,
            "medio_ciclo": request.form.get("medio_ciclo", ""),
            "fin_ciclo": request.form.get("fin_ciclo", ""),
            "asistencia": request.form.get("asistencia", ""),
            "nota_recuperacion": request.form.get("nota_recuperacion", ""),
        }

        try:
            mc = float(datos_previos["medio_ciclo"])
            fc = float(datos_previos["fin_ciclo"])
            asistencia = float(datos_previos["asistencia"])
            if not nombre:
                raise ValueError("Ingresa el nombre del estudiante.")
            if not (0 <= mc <= 10 and 0 <= fc <= 10 and 0 <= asistencia <= 100):
                raise ValueError("Revisa los rangos: notas 0-10 y asistencia 0-100.")

            promedio = (mc + fc) / 2.0
            necesita_rec = asistencia >= 70 and 5 <= promedio < 7
            rec_raw = datos_previos["nota_recuperacion"].strip()

            if necesita_rec and rec_raw == "":
                error = (
                    f"El promedio de {nombre} es {promedio:.2f} (asistencia {asistencia:.1f}%). "
                    "Ingresa la nota de recuperación (0-10) y presiona Guardar."
                )
                datos_previos["pedir_recuperacion"] = True
            else:
                nota_rec = float(rec_raw) if rec_raw != "" else None
                if nota_rec is not None and not (0 <= nota_rec <= 10):
                    raise ValueError("La nota de recuperación debe estar entre 0 y 10.")

                prom, rec_val, final_val, estado, aprobo = evaluar_estudiante(
                    mc, fc, asistencia, nota_rec
                )

                conn = get_conn()
                try:
                    conn.execute(
                        """
                        INSERT INTO estudiantes (
                            nombre, medio_ciclo, fin_ciclo, asistencia,
                            promedio, nota_recuperacion, nota_final, estado, aprobo
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (nombre, mc, fc, asistencia, prom, rec_val, final_val, estado, aprobo),
                    )
                    conn.commit()
                finally:
                    conn.close()

                return redirect(url_for("index"))
        except ValueError as exc:
            error = str(exc)

    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT id, nombre, medio_ciclo, fin_ciclo, asistencia,
                   promedio, nota_recuperacion, nota_final, estado, aprobo
            FROM estudiantes
            ORDER BY id DESC
            """
        ).fetchall()
    finally:
        conn.close()

    estudiantes = [
        {
            "id": r[0],
            "nombre": r[1],
            "medio_ciclo": r[2],
            "fin_ciclo": r[3],
            "asistencia": r[4],
            "promedio": r[5],
            "nota_recuperacion": r[6],
            "nota_final": r[7],
            "estado": r[8],
            "aprobo": r[9],
        }
        for r in rows
    ]

    total = len(estudiantes)
    aprobados = sum(1 for e in estudiantes if e["aprobo"] == 1)
    reprobados = total - aprobados

    return render_template(
        "index.html",
        estudiantes=estudiantes,
        total=total,
        aprobados=aprobados,
        reprobados=reprobados,
        error=error,
        prev=datos_previos,
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
