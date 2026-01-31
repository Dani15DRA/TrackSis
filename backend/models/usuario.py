# models/usuario.py
from database.connection import get_db_connection

class Usuario:
    def __init__(
        self,
        cod_usuario=None,
        nombre_usuario=None,
        codigo_sap=None,
        correo=None,
        roles=None,
        cod_area=None,
        des_area=None,
        pla_cod=None,
        pla_des=None,
        ger_cod=None,
        ger_des=None,
    ):
        self.cod_usuario = cod_usuario
        self.nombre_usuario = nombre_usuario
        self.codigo_sap = codigo_sap
        self.correo = correo
        self.roles = roles or []
        self.cod_area = cod_area
        self.des_area = des_area
        self.pla_cod = pla_cod
        self.pla_des = pla_des
        self.ger_cod = ger_cod
        self.ger_des = ger_des

    @staticmethod
    def get_by_correo(correo: str) -> "Usuario | None":
        if not correo:
            return None

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT COD_USUARIO,
                   NOMBRE_USUARIO,
                   CODIGO_SAP,
                   CORREO
            FROM GLB_USUARIO
            WHERE CORREO = ?
        """, (correo,))
        row = cur.fetchone()
        cur.close()
        conn.close()

        if not row:
            return None

        return Usuario(
            cod_usuario=row[0],
            nombre_usuario=row[1],
            codigo_sap=row[2],
            correo=row[3]
        )

    @staticmethod
    def get_roles_by_correo(correo: str) -> list[str]:
        if not correo:
            return ["usuario"]

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT R.COD_ROL
            FROM GLB_USUARIO U
            INNER JOIN GLB_USUARIO_ROL UR
                ON U.COD_USUARIO = UR.COD_USUARIO
            INNER JOIN GLB_ROLES R
                ON UR.COD_ROL = R.COD_ROL
            WHERE U.CORREO = ?
        """, (correo,))
        rows = cur.fetchall()
        cur.close()
        conn.close()

        if not rows:
            return ["usuario"]

        return [r[0].lower() for r in rows]

    # ========= LISTAR USUARIOS CON ROLES + AREA/PLANTA/GERENCIA =========
    @staticmethod
    def get_all_with_roles() -> list["Usuario"]:
        """
        Devuelve todos los usuarios de GLB_USUARIO con sus roles y
        su área / planta / gerencia actual (GLB_AREA_USUARIO.FECHA_FIN IS NULL).
        """
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                U.COD_USUARIO,
                U.NOMBRE_USUARIO,
                U.CODIGO_SAP,
                U.CORREO,
                R.COD_ROL,
                A.COD_AREA,
                A.DES_AREA,
                P.PLA_COD,
                P.PLA_DES,
                G.GER_COD,
                G.GER_DES
            FROM GLB_USUARIO U
            LEFT JOIN GLB_USUARIO_ROL UR
                ON U.COD_USUARIO = UR.COD_USUARIO
            LEFT JOIN GLB_ROLES R
                ON UR.COD_ROL = R.COD_ROL
            LEFT JOIN GLB_AREA_USUARIO AU
                ON U.COD_USUARIO = AU.COD_USUARIO
            LEFT JOIN GLB_AREA A
                ON AU.COD_AREA = A.COD_AREA
            LEFT JOIN GLB_PLANTA P
                ON A.PLA_COD = P.PLA_COD
            LEFT JOIN GLB_GERENCIA G
                ON P.GER_COD = G.GER_COD
            ORDER BY U.NOMBRE_USUARIO
        """)
        rows = cur.fetchall()
        cur.close()
        conn.close()

        usuarios_dict: dict[str, Usuario] = {}

        for (
            cod_usuario,
            nombre,
            codigo_sap,
            correo,
            cod_rol,
            cod_area,
            des_area,
            pla_cod,
            pla_des,
            ger_cod,
            ger_des
        ) in rows:
            if cod_usuario not in usuarios_dict:
                usuarios_dict[cod_usuario] = Usuario(
                    cod_usuario=cod_usuario,
                    nombre_usuario=nombre,
                    codigo_sap=codigo_sap,
                    correo=correo,
                    roles=[],
                    cod_area=cod_area,
                    des_area=des_area,
                    pla_cod=pla_cod,
                    pla_des=pla_des,
                    ger_cod=ger_cod,
                    ger_des=ger_des
                )
            if cod_rol:
                usuarios_dict[cod_usuario].roles.append(cod_rol.lower())

        return list(usuarios_dict.values())

    # ========= ROLES =========
    @staticmethod
    def set_roles(cod_usuario: str, roles: list[str]) -> None:
        if not cod_usuario:
            return

        normalized_roles = sorted(set((roles or [])))

        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("""
            DELETE FROM GLB_USUARIO_ROL
            WHERE COD_USUARIO = ?
        """, (cod_usuario,))

        for rol in normalized_roles:
            cur.execute("""
                INSERT INTO GLB_USUARIO_ROL (COD_USUARIO, COD_ROL)
                VALUES (?, ?)
            """, (cod_usuario, rol))

        conn.commit()
        cur.close()
        conn.close()

    # ========= ACTUALIZAR CORREO =========
    @staticmethod
    def update_correo(cod_usuario: str, nuevo_correo: str | None) -> None:
        if not cod_usuario:
            return

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            UPDATE GLB_USUARIO
            SET CORREO = ?
            WHERE COD_USUARIO = ?
        """, (nuevo_correo, cod_usuario))
        conn.commit()
        cur.close()
        conn.close()
