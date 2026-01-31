# routes/indicadores_routes.py
from flask import Blueprint, jsonify, request
from database.connection import get_db_connection
from auth_jwt import verify_jwt_required
from datetime import datetime
from models.usuario import Usuario  

indicadores_bp = Blueprint('indicadores', __name__)


def _parse_date(arg_name: str):
    """Parsea fecha YYYY-MM-DD desde querystring, retorna datetime.date o None."""
    val = request.args.get(arg_name)
    if not val:
        return None
    try:
        return datetime.strptime(val, "%Y-%m-%d").date()
    except Exception:
        return None


def _build_filters_from_request(permitir_cod_usuario: bool, permitir_grupo_compra: bool):
    """
    Construye filtros comunes a partir de los query params.
    - fecha_desde, fecha_hasta  (sobre FECHA_CONTA)
    - cod_gerencia, cod_planta, cod_area, cod_usuario, grupo_compra
    """
    fecha_desde = _parse_date("fecha_desde")
    fecha_hasta = _parse_date("fecha_hasta")

    cod_gerencia = request.args.get("cod_gerencia") or None
    cod_planta = request.args.get("cod_planta") or None  # COD_CENTRO / PLA_COD
    cod_area = request.args.get("cod_area") or None
    grupo_compra = request.args.get("grupo_compra") or None
    cod_usuario = request.args.get("cod_usuario") or None

    # por seguridad, sólo se usa cod_usuario/grupo_compra si el endpoint lo permite
    if not permitir_cod_usuario:
        cod_usuario = None
    if not permitir_grupo_compra:
        grupo_compra = None

    return {
        "fecha_desde": fecha_desde,
        "fecha_hasta": fecha_hasta,
        "cod_gerencia": cod_gerencia,
        "cod_planta": cod_planta,
        "cod_area": cod_area,
        "cod_usuario": cod_usuario,
        "grupo_compra": grupo_compra,
    }


def _get_indicadores_puntualidad(
    cur,
    cod_usuario: str | None = None,
    fecha_desde=None,
    fecha_hasta=None,
    cod_gerencia: str | None = None,
    cod_planta: str | None = None,
    cod_area: str | None = None,
    grupo_compra: str | None = None,
):
    """
    Calcula indicadores de puntualidad a partir de REP_PUNTUALIDAD,
    con opción de filtros:

    - rango fechas (fecha_desde / fecha_hasta) en FECHA_CONTA
    - cod_gerencia (vía join a GLB_AREA/GLB_PLANTA/GLB_GERENCIA)
    - cod_planta   (PLA_COD / centro)
    - cod_area     (COD_AREA en REP_PUNTUALIDAD / CMP_CESTA_COMPRA)
    - cod_usuario  (COD_USUARIO en REP_PUNTUALIDAD)
    - grupo_compra (GRUPO_COMPRA en REP_PUNTUALIDAD / CMP_ORDEN_COMPRA)

    También genera alertas para toma de decisiones.
    """

    # ======================= ARMAR FROM + WHERE ===========================
    base_from = """
        FROM dbo.REP_PUNTUALIDAD R
        LEFT JOIN dbo.CMP_ORDEN_COMPRA OC
            ON R.OC = OC.OC AND R.OC_POS = OC.OC_POS
        LEFT JOIN dbo.GLB_AREA A
            ON R.COD_AREA = A.COD_AREA
        LEFT JOIN dbo.GLB_PLANTA P
            ON A.PLA_COD = P.PLA_COD
        LEFT JOIN dbo.GLB_GERENCIA G
            ON P.GER_COD = G.GER_COD
        LEFT JOIN dbo.GLB_PROVEEDOR PRO
            ON PRO.COD_PROV = R.COD_PROV
    """

    where_clauses = []
    params: list = []

    # Rango de fechas por FECHA_CONTA
    if fecha_desde:
        where_clauses.append("R.FECHA_CONTA >= ?")
        params.append(fecha_desde)
    else:
        # default: últimos 12 meses si no viene fecha_desde
        where_clauses.append("R.FECHA_CONTA >= DATEADD(MONTH, -12, GETDATE())")

    if fecha_hasta:
        where_clauses.append("R.FECHA_CONTA <= ?")
        params.append(fecha_hasta)

    # Filtros jerárquicos
    if cod_gerencia:
        where_clauses.append("G.GER_COD = ?")
        params.append(cod_gerencia)

    if cod_planta:
        where_clauses.append("P.PLA_COD = ?")
        params.append(cod_planta)

    if cod_area:
        where_clauses.append("R.COD_AREA = ?")
        params.append(cod_area)

    if cod_usuario:
        where_clauses.append("R.COD_USUARIO = ?")
        params.append(cod_usuario)

    if grupo_compra:
        # REP_PUNTUALIDAD ya tiene GRUPO_COMPRA, pero también está en OC
        where_clauses.append("(R.GRUPO_COMPRA = ? OR OC.GRUPO_COMPRA = ?)")
        params.append(grupo_compra)
        params.append(grupo_compra)

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    # ============================ 1) KPIs ================================
    cur.execute(f"""
        SELECT
            COUNT(*) AS total_lineas,
            SUM(CASE WHEN R.PUNTUAL = 1 THEN 1 ELSE 0 END) AS puntuales_solicitado,
            SUM(CASE WHEN R.PUNTUAL_PROV = 1 THEN 1 ELSE 0 END) AS puntuales_prov
        {base_from}
        {where_sql}
    """, params)

    row = cur.fetchone()

    total_lineas = row[0] if row and row[0] is not None else 0
    puntuales_solicitado = row[1] if row and row[1] is not None else 0
    puntuales_prov = row[2] if row and row[2] is not None else 0

    def _pct(num, den):
        return round((num / den * 100), 1) if den and den > 0 else 0.0

    tasa_solic = _pct(puntuales_solicitado, total_lineas)
    tasa_prov = _pct(puntuales_prov, total_lineas)
    brecha = round(tasa_solic - tasa_prov, 1)

    kpis = {
        "total_lineas": int(total_lineas),
        "puntuales_solicitado": int(puntuales_solicitado),
        "puntuales_prov": int(puntuales_prov),
        "tasa_puntual_solicitada": tasa_solic,
        "tasa_puntual_proveedor": tasa_prov,
        "brecha_puntualidad": brecha,
    }

    # ===================== 2) Serie mensual ==========================
    cur.execute(f"""
        SELECT
            FORMAT(R.FECHA_CONTA, 'yyyy-MM') AS mes,
            COUNT(*) AS total,
            SUM(CASE WHEN R.PUNTUAL = 1 THEN 1 ELSE 0 END) AS puntuales_solicitado,
            SUM(CASE WHEN R.PUNTUAL_PROV = 1 THEN 1 ELSE 0 END) AS puntuales_prov
        {base_from}
        {where_sql}
        GROUP BY FORMAT(R.FECHA_CONTA, 'yyyy-MM')
        ORDER BY mes
    """, params)

    mensual = []
    for r in cur.fetchall():
        total = r[1] or 0
        punt_solic = r[2] or 0
        punt_prov = r[3] or 0
        mensual.append({
            "mes": r[0],
            "total": int(total),
            "tasa_puntual_solicitada": _pct(punt_solic, total),
            "tasa_puntual_proveedor": _pct(punt_prov, total),
        })

    # =================== 3) Serie por área (TOP 10) ==================
    cur.execute(f"""
        SELECT TOP 10
            ISNULL(R.COD_AREA, 'SIN_AREA') AS cod_area,
            MAX(ISNULL(A.DES_AREA, 'SIN AREA')) AS des_area,
            COUNT(*) AS total,
            SUM(CASE WHEN R.PUNTUAL = 1 THEN 1 ELSE 0 END) AS puntuales_solicitado,
            SUM(CASE WHEN R.PUNTUAL_PROV = 1 THEN 1 ELSE 0 END) AS puntuales_prov
        {base_from}
        {where_sql}
        GROUP BY R.COD_AREA
        ORDER BY total DESC
    """, params)
    
    por_area = []
    for r in cur.fetchall():
        total = r[2] or 0
        punt_solic = r[3] or 0
        punt_prov = r[4] or 0
        por_area.append({
            "cod_area": r[0],
            "des_area": r[1],
            "total": int(total),
            "tasa_puntual_solicitada": _pct(punt_solic, total),
            "tasa_puntual_proveedor": _pct(punt_prov, total),
        })

    # ============== 4) Serie por proveedor (TOP 10) ==================
       # ============== 4) Serie por proveedor (TOP 10) ==================
    cur.execute(f"""
        SELECT TOP 10
            ISNULL(R.COD_PROV, 'SIN_PROV') AS cod_prov,
            COUNT(*) AS total,
            SUM(CASE WHEN R.PUNTUAL = 1 THEN 1 ELSE 0 END) AS puntuales_solicitado,
            SUM(CASE WHEN R.PUNTUAL_PROV = 1 THEN 1 ELSE 0 END) AS puntuales_prov,
            MAX(ISNULL(PRO.DES_PROV, 'SIN PROVEEDOR')) AS des_prov
        {base_from}
        {where_sql}
        GROUP BY R.COD_PROV
        ORDER BY total DESC
    """, params)

    por_proveedor = []
    for r in cur.fetchall():
        total = r[1] or 0
        punt_solic = r[2] or 0
        punt_prov = r[3] or 0
        des_prov = r[4]
        por_proveedor.append({
            "cod_prov": r[0],
            "des_prov": des_prov,
            "total": int(total),
            "tasa_puntual_solicitada": _pct(punt_solic, total),
            "tasa_puntual_proveedor": _pct(punt_prov, total),
        })


    # ===================== 5) Alertas de gestión =====================
    alertas = []

    # Alerta: puntualidad proveedor global baja
    if total_lineas > 0 and tasa_prov < 85:
        alertas.append({
            "tipo": "urgente",
            "titulo": "Puntualidad proveedor por debajo del objetivo",
            "descripcion": f"La puntualidad promedio de proveedores es {tasa_prov:.1f}% (objetivo ≥ 85%).",
        })

    # Alerta: brecha alta entre lo solicitado y lo entregado
    if brecha > 5:
        alertas.append({
            "tipo": "advertencia",
            "titulo": "Brecha alta entre fecha solicitada y entrega real",
            "descripcion": f"La brecha entre la puntualidad solicitada ({tasa_solic:.1f}%) "
                           f"y la de proveedores ({tasa_prov:.1f}%) es de {brecha:.1f} puntos.",
        })

    # Áreas con riesgo (baja puntualidad proveedor)
    areas_riesgo = [
        a for a in por_area
        if a["total"] >= 50 and a["tasa_puntual_proveedor"] < 80
    ]
    if areas_riesgo:
        top = sorted(areas_riesgo, key=lambda x: x["tasa_puntual_proveedor"])[:3]
        nombres = ", ".join([f"{a['cod_area']} ({a['tasa_puntual_proveedor']:.1f}%)" for a in top])
        alertas.append({
            "tipo": "advertencia",
            "titulo": "Áreas con baja puntualidad de proveedores",
            "descripcion": f"Se identifican áreas con puntualidad < 80%: {nombres}.",
        })

    # Proveedores con riesgo
    prov_riesgo = [
        p for p in por_proveedor
        if p["total"] >= 30 and p["tasa_puntual_proveedor"] < 75
    ]
    if prov_riesgo:
        top = sorted(prov_riesgo, key=lambda x: x["tasa_puntual_proveedor"])[:3]
        nombres = ", ".join([f"{p['cod_prov']} ({p['tasa_puntual_proveedor']:.1f}%)" for p in top])
        alertas.append({
            "tipo": "info",
            "titulo": "Proveedores con puntualidad crítica",
            "descripcion": f"Proveedores con desempeño < 75%: {nombres}.",
        })

    filtros_aplicados = {
        "fecha_desde": str(fecha_desde) if fecha_desde else None,
        "fecha_hasta": str(fecha_hasta) if fecha_hasta else None,
        "cod_gerencia": cod_gerencia,
        "cod_planta": cod_planta,
        "cod_area": cod_area,
        "cod_usuario": cod_usuario,
        "grupo_compra": grupo_compra,
    }

    return {
        "kpis": kpis,
        "series": {
            "mensual": mensual,
            "por_area": por_area,
            "por_proveedor": por_proveedor,
        },
        "alertas": alertas,
        "filtros_aplicados": filtros_aplicados,
        "timestamp": datetime.now().isoformat()
    }


def _get_user_from_request():
    """Helper para no repetir lógica de token."""
    user = getattr(request, "user", None) or {}
    roles = set((user.get("roles") or []))
    upn = user.get("upn")
    return user, roles, upn


@indicadores_bp.route('/api/indicadores/filtros', methods=['GET'])
@verify_jwt_required()
def indicadores_filtros():
    """
    Devuelve listas de valores para filtros en cascada:
    - gerencias
    - plantas (con codGerencia)
    - áreas   (con codPlanta)
    - usuarios (con codArea)
    - grupos de compra (analistas)
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        # GERENCIAS
        cur.execute("""
            SELECT G.GER_COD, G.GER_DES
            FROM dbo.GLB_GERENCIA G
            ORDER BY G.GER_COD
        """)
        gerencias = [
            {"codigo": r[0], "nombre": r[1]}
            for r in cur.fetchall()
        ]

        # PLANTAS (relacionadas a GERENCIA)
        cur.execute("""
            SELECT P.PLA_COD, P.PLA_DES, P.GER_COD
            FROM dbo.GLB_PLANTA P
            ORDER BY P.PLA_COD
        """)
        plantas = [
            {
                "codigo": r[0],
                "nombre": r[1],
                "codGerencia": r[2]
            }
            for r in cur.fetchall()
        ]

        # ÁREAS (relacionadas a PLANTA)
        cur.execute("""
            SELECT A.COD_AREA, A.DES_AREA, A.PLA_COD
            FROM dbo.GLB_AREA A
            ORDER BY A.COD_AREA
        """)
        areas = [
            {
                "codigo": r[0],
                "nombre": r[1],
                "codPlanta": r[2]
            }
            for r in cur.fetchall()
        ]

        # USUARIOS (relacionados a ÁREA vía GLB_AREA_USUARIO)
        cur.execute("""
            SELECT U.COD_USUARIO, U.NOMBRE_USUARIO, AU.COD_AREA
            FROM dbo.GLB_USUARIO U
            LEFT JOIN dbo.GLB_AREA_USUARIO AU
                ON U.COD_USUARIO = AU.COD_USUARIO
            ORDER BY U.COD_USUARIO
        """)
        usuarios = [
            {
                "codigo": r[0],
                "nombre": r[1],
                "codArea": r[2]
            }
            for r in cur.fetchall()
        ]

        # GRUPOS DE COMPRA (ANALISTAS)
        cur.execute("""
            SELECT A.CODIGO, A.NOMBRE_ANALISTA
            FROM dbo.GLB_ANALISTAS A
            ORDER BY A.CODIGO
        """)
        grupos_compra = [
            {"codigo": r[0], "nombre": r[1]}
            for r in cur.fetchall()
        ]

        data = {
            "gerencias": gerencias,
            "plantas": plantas,
            "areas": areas,
            "usuarios": usuarios,
            "grupos_compra": grupos_compra,
        }

        return jsonify({"success": True, "data": data})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
            if conn: conn.close()
        except:
            pass


# ================== 1) Indicadores ADMIN (visión global) ==================
@indicadores_bp.route('/api/indicadores/admin', methods=['GET'])
@verify_jwt_required()
def indicadores_admin():
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        user, roles, upn = _get_user_from_request()
        roles_lower = {r.lower() for r in roles}

        if "admin" not in roles_lower:
            return jsonify({"success": False, "error": "Permisos insuficientes para indicadores de administrador"}), 403

        filtros = _build_filters_from_request(
            permitir_cod_usuario=True,
            permitir_grupo_compra=True
        )

        data = _get_indicadores_puntualidad(
            cur,
            cod_usuario=filtros["cod_usuario"],
            fecha_desde=filtros["fecha_desde"],
            fecha_hasta=filtros["fecha_hasta"],
            cod_gerencia=filtros["cod_gerencia"],
            cod_planta=filtros["cod_planta"],
            cod_area=filtros["cod_area"],
            grupo_compra=filtros["grupo_compra"],
        )

        return jsonify({"success": True, "data": data})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
            if conn: conn.close()
        except:
            pass


# =================== 2) Indicadores ANALISTA ==============================
@indicadores_bp.route('/api/indicadores/analista', methods=['GET'])
@verify_jwt_required()
def indicadores_analista():
    """
    Indicadores pensados para analista de compras.
    - NO se filtra por COD_USUARIO
    - Sí permite filtrar por GRUPO_COMPRA (query param grupo_compra)
    - También admite rango de fechas / planta / área / gerencia
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        user, roles, upn = _get_user_from_request()
        roles_lower = {r.lower() for r in roles}

        if "analista" not in roles_lower and "admin" not in roles_lower:
            return jsonify({"success": False, "error": "Permisos insuficientes para indicadores de analista"}), 403

        filtros = _build_filters_from_request(
            permitir_cod_usuario=False,      # aquí NO usamos cod_usuario
            permitir_grupo_compra=True
        )

        data = _get_indicadores_puntualidad(
            cur,
            cod_usuario=None,
            fecha_desde=filtros["fecha_desde"],
            fecha_hasta=filtros["fecha_hasta"],
            cod_gerencia=filtros["cod_gerencia"],
            cod_planta=filtros["cod_planta"],
            cod_area=filtros["cod_area"],
            grupo_compra=filtros["grupo_compra"],
        )

        return jsonify({"success": True, "data": data})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
            if conn: conn.close()
        except:
            pass


# =================== 3) Indicadores USUARIO (solicitante) =================
@indicadores_bp.route('/api/indicadores/usuario', methods=['GET'])
@verify_jwt_required()
def indicadores_usuario():
    """
    Indicadores de puntualidad para el usuario solicitante (COD_USUARIO).
    - Siempre filtra por cod_usuario del token.
    - Además permite acotar por fecha / área / planta / gerencia si se desea.
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        user, roles, upn = _get_user_from_request()
        roles_lower = {r.lower() for r in roles}

        if "usuario" not in roles_lower and "admin" not in roles_lower and "analista" not in roles_lower:
            return jsonify({"success": False, "error": "Permisos insuficientes para indicadores de usuario"}), 403

        filtros = _build_filters_from_request(
            permitir_cod_usuario=False,      # cod_usuario lo obtenemos del token, no del query
            permitir_grupo_compra=False
        )

        cod_usuario = None
        if upn:
            u_db = Usuario.get_by_correo(upn)
            if u_db and getattr(u_db, "cod_usuario", None):
                cod_usuario = u_db.cod_usuario

        data = _get_indicadores_puntualidad(
            cur,
            cod_usuario=cod_usuario,
            fecha_desde=filtros["fecha_desde"],
            fecha_hasta=filtros["fecha_hasta"],
            cod_gerencia=filtros["cod_gerencia"],
            cod_planta=filtros["cod_planta"],
            cod_area=filtros["cod_area"],
            grupo_compra=None,
        )

        return jsonify({"success": True, "data": data})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
            if conn: conn.close()
        except:
            pass
