# routes/dashboard_routes.py
from flask import Blueprint, jsonify, request
from database.connection import get_db_connection
from auth_jwt import verify_jwt_required
import pandas as pd
from datetime import datetime, timedelta
from models.usuario import Usuario

dashboard_bp = Blueprint('dashboard', __name__)

# Campo de la vista que identifica al usuario dueño de la cesta
# Cambia esto si en tu vista se llama distinto (p. ej. CODIGO_SOLICITANTE)
USUARIO_FIELD = "COD_USUARIO"


@dashboard_bp.route('/api/dashboard/stats', methods=['GET'])
@verify_jwt_required()
def get_dashboard_stats():
    """
    Endpoint principal para estadísticas del dashboard.
    Soporta filtro por usuario mediante el parámetro ?scope=
    - scope=auto (por defecto):
        * si es rol usuario => intenta filtrar por su COD_USUARIO
        * si no tiene cestas propias => devuelve todo
    - scope=own  => fuerza solo sus cestas (si aplica)
    - scope=all  => fuerza ver todas las cestas
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        # ================== IDENTIDAD Y ROL DESDE EL TOKEN ==================
        user = getattr(request, "user", None) or {}
        roles = set((user.get("roles") or []))
        upn = user.get("upn")

        is_admin = "admin" in roles
        is_analista = "analista" in roles
        is_usuario = "usuario" in roles or (not is_admin and not is_analista)

        # scope=auto|own|all
        scope = (request.args.get("scope") or "auto").lower()
        if scope not in ("auto", "own", "all"):
            scope = "auto"

        # ============== RESOLVER COD_USUARIO PARA EL FILTRO ================
        cod_usuario = None
        aplicar_filtro_usuario = False

        if is_usuario and scope in ("auto", "own") and upn:
            u_db = Usuario.get_by_correo(upn)
            if u_db and getattr(u_db, "cod_usuario", None):
                cod_usuario = u_db.cod_usuario
                aplicar_filtro_usuario = True

        where_user = ""
        params_user: list = []
        if aplicar_filtro_usuario and cod_usuario:
            where_user = f" AND {USUARIO_FIELD} = ?"
            params_user.append(cod_usuario)
        else:
            aplicar_filtro_usuario = False

        # ===================== 1. Estadísticas de cestas ====================
        # Primero intentamos con filtro (si aplica)
        cur.execute(f"""
            SELECT 
                COUNT(*) as total_cestas,
                SUM(CASE WHEN CODIGO_ESTADO = 1 THEN 1 ELSE 0 END) as pendientes_aprobacion,
                SUM(CASE WHEN CODIGO_ESTADO IN (2, 4, 5) THEN 1 ELSE 0 END) as en_proceso,
                SUM(CASE WHEN CODIGO_ESTADO IN (6, 7) THEN 1 ELSE 0 END) as entregadas,
                SUM(CASE WHEN CODIGO_ESTADO = 3 THEN 1 ELSE 0 END) as rechazadas
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO
            WHERE YEAR(FECHA_CESTA_CREACION) >= YEAR(GETDATE()) - 1
            {where_user}
        """, params_user)
        cestas_stats = cur.fetchone()

        # Si estaba en auto, es usuario, y no tiene cestas propias => fallback a "todo"
        if aplicar_filtro_usuario and scope == "auto":
            total_filtrado = cestas_stats[0] if cestas_stats else 0
            if not total_filtrado:
                aplicar_filtro_usuario = False
                where_user = ""
                params_user = []
                cur.execute("""
                    SELECT 
                        COUNT(*) as total_cestas,
                        SUM(CASE WHEN CODIGO_ESTADO = 1 THEN 1 ELSE 0 END) as pendientes_aprobacion,
                        SUM(CASE WHEN CODIGO_ESTADO IN (2, 4, 5) THEN 1 ELSE 0 END) as en_proceso,
                        SUM(CASE WHEN CODIGO_ESTADO IN (6, 7) THEN 1 ELSE 0 END) as entregadas,
                        SUM(CASE WHEN CODIGO_ESTADO = 3 THEN 1 ELSE 0 END) as rechazadas
                    FROM dbo.VW_CABECERA_CESTA_CON_ESTADO
                    WHERE YEAR(FECHA_CESTA_CREACION) >= YEAR(GETDATE()) - 1
                """)
                cestas_stats = cur.fetchone()
                # Para el front: en la práctica el scope aplicado es "all"
                scope_aplicado = "all"
            else:
                scope_aplicado = "own"
        else:
            # Si no se aplica filtro, el scope real es "all"
            scope_aplicado = "own" if aplicar_filtro_usuario else "all" if scope != "auto" else "all"

        # ==================== 2. Proveedores activos ========================
        cur.execute("""
            SELECT COUNT(DISTINCT COD_PROV) as proveedores_activos
            FROM dbo.CMP_ORDEN_COMPRA 
            WHERE FECHA_OC >= DATEADD(MONTH, -6, GETDATE())
            AND ESTADO_OC != 'X'
        """)
        proveedores_count = cur.fetchone()[0]

        # ================= 3. Órdenes de compra pendientes ==================
        cur.execute("""
            SELECT 
                COUNT(*) as oc_pendientes,
                SUM(CASE WHEN CANTIDAD_X_INGRESAR > 0 THEN 1 ELSE 0 END) as oc_pendientes_entrega,
                ISNULL(SUM(MONTO_TOTAL_USD), 0) as monto_total_pendiente
            FROM dbo.CMP_ORDEN_COMPRA
            WHERE ESTADO_OC != 'X'
            AND (CANTIDAD_X_INGRESAR > 0 OR CANTIDAD_X_FACTURAR > 0)
            AND FECHA_OC >= DATEADD(MONTH, -3, GETDATE())
        """)
        oc_stats = cur.fetchone()

        # ============= 4. Cestas por estado (para el gráfico) ==============
        cur.execute(f"""
            SELECT ESTADO, COUNT(*) as total
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO
            WHERE YEAR(FECHA_CESTA_CREACION) >= YEAR(GETDATE()) - 1
            {where_user}
            GROUP BY ESTADO
            ORDER BY total DESC
        """, params_user)
        estados_rows = cur.fetchall()
        estados_cestas = [{"estado": row[0], "total": row[1]} for row in estados_rows]

        # =========== 5. Cestas recientes (últimas 5 del periodo) ===========
        cur.execute(f"""
            SELECT TOP 5 
                CESTA, 
                NOMBRE_CESTA, 
                FECHA_CESTA_CREACION,
                ESTADO
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO
            WHERE FECHA_CESTA_CREACION >= DATEADD(MONTH, -1, GETDATE())
            {where_user}
            ORDER BY FECHA_CESTA_CREACION DESC
        """, params_user)
        cestas_recientes = []
        for row in cur.fetchall():
            cestas_recientes.append({
                "cesta": row[0],
                "nombre": row[1],
                "fecha_creacion": row[2].strftime('%Y-%m-%d') if row[2] else None,
                "estado": row[3]
            })

        # =================== 6. Métricas de rendimiento =====================
        cur.execute(f"""
            SELECT 
                AVG(DATEDIFF(day, FECHA_CESTA_CREACION, FECHA_CESTA_APROBACION)) as avg_dias_aprobacion,
                COUNT(CASE WHEN DATEDIFF(day, FECHA_CESTA_CREACION, FECHA_CESTA_APROBACION) <= 3 THEN 1 END) as aprobadas_rapidas
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO
            WHERE FECHA_CESTA_APROBACION IS NOT NULL
            AND FECHA_CESTA_APROBACION >= DATEADD(MONTH, -3, GETDATE())
            {where_user}
        """, params_user)
        rendimiento_stats = cur.fetchone()

        stats = {
            "cestas": {
                "total": cestas_stats[0] if cestas_stats else 0,
                "pendientes_aprobacion": cestas_stats[1] if cestas_stats else 0,
                "en_proceso": cestas_stats[2] if cestas_stats else 0,
                "entregadas": cestas_stats[3] if cestas_stats else 0,
                "rechazadas": cestas_stats[4] if cestas_stats else 0
            },
            "proveedores": {
                "activos": proveedores_count
            },
            "ordenes_compra": {
                "pendientes": oc_stats[0] if oc_stats else 0,
                "pendientes_entrega": oc_stats[1] if oc_stats else 0,
                "monto_total_pendiente_usd": float(oc_stats[2]) if oc_stats else 0
            },
            "estados_cestas": estados_cestas,
            "cestas_recientes": cestas_recientes,
            "rendimiento": {
                "avg_dias_aprobacion": rendimiento_stats[0] if rendimiento_stats and rendimiento_stats[0] else 0,
                "aprobadas_rapidas": rendimiento_stats[1] if rendimiento_stats else 0,
                "tasa_aprobacion_rapida": round(
                    (rendimiento_stats[1] / cestas_stats[0] * 100), 1
                ) if cestas_stats and cestas_stats[0] > 0 and rendimiento_stats else 0
            },
            "filtro": {
                "scope_solicitado": scope,
                "scope_aplicado": scope_aplicado,
                "filtro_por_usuario": aplicar_filtro_usuario,
            },
            "timestamp": datetime.now().isoformat()
        }

        return jsonify({"success": True, "data": stats})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
            if conn: conn.close()
        except:
            pass


@dashboard_bp.route('/api/dashboard/tendencias', methods=['GET'])
@verify_jwt_required()
def get_tendencias():
    """
    Endpoint para datos de tendencias mensuales.
    Aplica el mismo filtro por usuario (COD_USUARIO) si:
    - el rol es 'usuario' y
    - scope=auto u own
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        # Mismo criterio de filtro que en /stats
        user = getattr(request, "user", None) or {}
        roles = set((user.get("roles") or []))
        upn = user.get("upn")

        is_admin = "admin" in roles
        is_analista = "analista" in roles
        is_usuario = "usuario" in roles or (not is_admin and not is_analista)

        scope = (request.args.get("scope") or "auto").lower()
        if scope not in ("auto", "own", "all"):
            scope = "auto"

        cod_usuario = None
        aplicar_filtro_usuario = False

        if is_usuario and scope in ("auto", "own") and upn:
            u_db = Usuario.get_by_correo(upn)
            if u_db and getattr(u_db, "cod_usuario", None):
                cod_usuario = u_db.cod_usuario
                aplicar_filtro_usuario = True

        where_user = ""
        params_user: list = []
        if aplicar_filtro_usuario and cod_usuario:
            where_user = f" AND {USUARIO_FIELD} = ?"
            params_user.append(cod_usuario)

        # Cestas creadas por mes (últimos 6 meses)
        cur.execute(f"""
            SELECT 
                FORMAT(FECHA_CESTA_CREACION, 'yyyy-MM') as mes,
                COUNT(*) as total_cestas,
                SUM(CASE WHEN CODIGO_ESTADO IN (6,7) THEN 1 ELSE 0 END) as cestas_entregadas
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO
            WHERE FECHA_CESTA_CREACION >= DATEADD(MONTH, -6, GETDATE())
            {where_user}
            GROUP BY FORMAT(FECHA_CESTA_CREACION, 'yyyy-MM')
            ORDER BY mes
        """, params_user)

        tendencias_data = []
        for row in cur.fetchall():
            tendencias_data.append({
                "mes": row[0],
                "total_cestas": row[1],
                "cestas_entregadas": row[2]
            })

        return jsonify({"success": True, "data": tendencias_data})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
            if conn: conn.close()
        except:
            pass


@dashboard_bp.route('/api/dashboard/proveedores-top', methods=['GET'])
@verify_jwt_required()
def get_proveedores_top():
    """
    Endpoint para top proveedores (visión global).
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("""
            SELECT TOP 10
                OC.COD_PROV,
                P.DES_PROV,
                COUNT(DISTINCT OC.OC) as total_oc,
                SUM(OC.MONTO_TOTAL_USD) as monto_total,
                AVG(DATEDIFF(day, OC.FECHA_OC, MB.FECHA_ENTREGA_REAL)) as avg_tiempo_entrega
            FROM dbo.CMP_ORDEN_COMPRA OC
            LEFT JOIN dbo.GLB_PROVEEDOR P ON OC.COD_PROV = P.COD_PROV
            LEFT JOIN dbo.V_ML_MB51_ENTREGAS MB ON OC.OC = MB.OC AND OC.OC_POS = MB.OC_POS
            WHERE OC.FECHA_OC >= DATEADD(MONTH, -6, GETDATE())
            AND OC.ESTADO_OC != 'X'
            GROUP BY OC.COD_PROV, P.DES_PROV
            HAVING COUNT(DISTINCT OC.OC) > 0
            ORDER BY monto_total DESC
        """)

        proveedores_top = []
        for row in cur.fetchall():
            proveedores_top.append({
                "cod_prov": row[0],
                "nombre": row[1],
                "total_oc": row[2],
                "monto_total_usd": float(row[3]) if row[3] else 0,
                "avg_tiempo_entrega": row[4] if row[4] else 0
            })

        return jsonify({"success": True, "data": proveedores_top})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
            if conn: conn.close()
        except:
            pass


@dashboard_bp.route('/api/dashboard/alertas', methods=['GET'])
@verify_jwt_required()
def get_alertas():
    """
    Endpoint para alertas y elementos que requieren atención (visión global).
    Si quisieras, aquí también podrías aplicar filtro por usuario a las
    alertas de cestas, pero por ahora se mantiene global.
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        alertas = []

        # 1. Cestas pendientes de aprobación por más de 5 días
        cur.execute("""
            SELECT COUNT(*) 
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO
            WHERE CODIGO_ESTADO = 1 
            AND FECHA_CESTA_CREACION <= DATEADD(DAY, -5, GETDATE())
        """)
        cestas_pendientes_urgentes = cur.fetchone()[0]
        if cestas_pendientes_urgentes > 0:
            alertas.append({
                "tipo": "urgente",
                "titulo": "Cestas pendientes de aprobación",
                "descripcion": f"{cestas_pendientes_urgentes} cestas llevan más de 5 días esperando aprobación",
                "accion": "Revisar cestas pendientes",
                "ruta": "/cestas?estado=PENDIENTE"
            })

        # 2. Órdenes de compra con retraso en entrega
        cur.execute("""
            SELECT COUNT(*)
            FROM dbo.CMP_ORDEN_COMPRA OC
            WHERE OC.ESTADO_OC != 'X'
            AND OC.CANTIDAD_X_INGRESAR > 0
            AND OC.FECHA_ENTREGA < GETDATE()
        """)
        oc_con_retraso = cur.fetchone()[0]
        if oc_con_retraso > 0:
            alertas.append({
                "tipo": "advertencia",
                "titulo": "Órdenes con retraso en entrega",
                "descripcion": f"{oc_con_retraso} órdenes de compra tienen fecha de entrega vencida",
                "accion": "Revisar órdenes retrasadas",
                "ruta": "/cestas"
            })

        # 3. Proveedores sin confirmación
        cur.execute("""
            SELECT COUNT(DISTINCT OC.COD_PROV)
            FROM dbo.CMP_ORDEN_COMPRA OC
            LEFT JOIN dbo.CMP_ARIBA_AN_CONFIRMACION C ON OC.OC = C.OC AND OC.OC_POS = C.OC_POS
            WHERE OC.ESTADO_OC != 'X'
            AND OC.CANTIDAD_X_INGRESAR > 0
            AND C.FECHA_CONFIRMACION IS NULL
            AND OC.FECHA_OC <= DATEADD(DAY, -2, GETDATE())
        """)
        proveedores_sin_confirmar = cur.fetchone()[0]
        if proveedores_sin_confirmar > 0:
            alertas.append({
                "tipo": "info",
                "titulo": "Proveedores pendientes de confirmación",
                "descripcion": f"{proveedores_sin_confirmar} proveedores no han confirmado sus órdenes",
                "accion": "Contactar proveedores",
                "ruta": "/rpa-pendientes"
            })

        return jsonify({"success": True, "data": alertas})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
            if conn: conn.close()
        except:
            pass
