from database.connection import get_db_connection

class Proveedor:
    def __init__(self, prov_cod=None, prov_ruc=None, prov_nombre=None, prov_des=None,
                 prov_web=None, prov_celular=None, prov_correo=None, prov_direccion=None,
                 prov_estado=None, fecha_creacion=None, fecha_actualizacion=None):
        self.prov_cod = prov_cod
        self.prov_ruc = prov_ruc
        self.prov_nombre = prov_nombre
        self.prov_des = prov_des
        self.prov_web = prov_web
        self.prov_celular = prov_celular
        self.prov_correo = prov_correo
        self.prov_direccion = prov_direccion
        self.prov_estado = prov_estado
        self.fecha_creacion = fecha_creacion
        self.fecha_actualizacion = fecha_actualizacion

    @staticmethod
    def get_all():
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT PROV_COD, PROV_RUC, PROV_NOMBRE, PROV_DES, PROV_WEB, PROV_CELULAR,
                   PROV_CORREO, PROV_DIRECCION, PROV_ESTADO, FECHA_CREACION, FECHA_ACTUALIZACION
            FROM GLB_PROV_PROVEEDOR
            WHERE PROV_ESTADO = 1
            ORDER BY PROV_NOMBRE
        """)
        out = [Proveedor(*row) for row in cur.fetchall()]
        cur.close(); conn.close()
        return out

    @staticmethod
    def get_by_cod(prov_cod: str):
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT PROV_COD, PROV_RUC, PROV_NOMBRE, PROV_DES, PROV_WEB, PROV_CELULAR,
                   PROV_CORREO, PROV_DIRECCION, PROV_ESTADO, FECHA_CREACION, FECHA_ACTUALIZACION
            FROM GLB_PROV_PROVEEDOR
            WHERE PROV_COD = ?
        """, (prov_cod,))
        row = cur.fetchone()
        cur.close(); conn.close()
        return Proveedor(*row) if row else None

    def save(self):
        """
        UPSERT por PROV_COD.
        - Si existe, actualiza y setea FECHA_ACTUALIZACION = GETDATE()
        - Si no existe, inserta y setea FECHA_CREACION = GETDATE()
        """
        if not self.prov_cod:
            raise ValueError("prov_cod es obligatorio para guardar proveedor")

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            IF EXISTS (SELECT 1 FROM GLB_PROV_PROVEEDOR WHERE PROV_COD = ?)
            BEGIN
                UPDATE GLB_PROV_PROVEEDOR
                   SET PROV_RUC = ?, PROV_NOMBRE = ?, PROV_DES = ?, PROV_WEB = ?,
                       PROV_CELULAR = ?, PROV_CORREO = ?, PROV_DIRECCION = ?,
                       PROV_ESTADO = ?, FECHA_ACTUALIZACION = GETDATE()
                 WHERE PROV_COD = ?
            END
            ELSE
            BEGIN
                INSERT INTO GLB_PROV_PROVEEDOR
                    (PROV_COD, PROV_RUC, PROV_NOMBRE, PROV_DES, PROV_WEB,
                     PROV_CELULAR, PROV_CORREO, PROV_DIRECCION, PROV_ESTADO, FECHA_CREACION)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
            END
        """, (
            # EXISTS / UPDATE params
            self.prov_cod, self.prov_ruc, self.prov_nombre, self.prov_des, self.prov_web,
            self.prov_celular, self.prov_correo, self.prov_direccion, self.prov_estado, self.prov_cod,
            # INSERT params
            self.prov_cod, self.prov_ruc, self.prov_nombre, self.prov_des, self.prov_web,
            self.prov_celular, self.prov_correo, self.prov_direccion, self.prov_estado
        ))
        conn.commit(); cur.close(); conn.close()

    def delete(self):
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            UPDATE GLB_PROV_PROVEEDOR
               SET PROV_ESTADO = 0, FECHA_ACTUALIZACION = GETDATE()
             WHERE PROV_COD = ?
        """, (self.prov_cod,))
        conn.commit(); cur.close(); conn.close()


class ContactoProveedor:
    def __init__(self, cont_id=None, cont_num_doc=None, cont_nombre=None, cont_correo=None,
                 cont_celular=None, cargo_id=None, cont_estado=None, prov_cod=None,
                 cargo_nombre=None):
        self.cont_id = cont_id
        self.cont_num_doc = cont_num_doc
        self.cont_nombre = cont_nombre
        self.cont_correo = cont_correo
        self.cont_celular = cont_celular
        self.cargo_id = cargo_id
        self.cont_estado = cont_estado
        self.prov_cod = prov_cod
        self.cargo_nombre = cargo_nombre  # denormalizado para respuesta

    @staticmethod
    def get_by_id(cont_id: int):
        conn = get_db_connection(); cur = conn.cursor()
        cur.execute("""
            SELECT C.CONT_ID, C.CONT_NUM_DOC, C.CONT_NOMBRE, C.CONT_CORREO, C.CONT_CELULAR,
                   C.CARGO_ID, C.CONT_ESTADO, C.PROV_COD, CG.CARGO_NOMBRE
              FROM GLB_PROV_CONTACTO C
              LEFT JOIN GLB_PROV_CONTACTO_CARGO CG ON CG.CARGO_ID = C.CARGO_ID
             WHERE C.CONT_ID = ?
        """, (cont_id,))
        row = cur.fetchone(); cur.close(); conn.close()
        if not row: return None
        return ContactoProveedor(*row[:8], cargo_nombre=row[8])

    @staticmethod
    def get_by_proveedor(prov_cod: str):
        conn = get_db_connection(); cur = conn.cursor()
        cur.execute("""
            SELECT C.CONT_ID, C.CONT_NUM_DOC, C.CONT_NOMBRE, C.CONT_CORREO, C.CONT_CELULAR,
                   C.CARGO_ID, C.CONT_ESTADO, C.PROV_COD, CG.CARGO_NOMBRE
              FROM GLB_PROV_CONTACTO C
              LEFT JOIN GLB_PROV_CONTACTO_CARGO CG ON CG.CARGO_ID = C.CARGO_ID
             WHERE C.PROV_COD = ? AND C.CONT_ESTADO = 1
             ORDER BY C.CONT_NOMBRE
        """, (prov_cod,))
        rows = cur.fetchall(); cur.close(); conn.close()
        return [ContactoProveedor(*r[:8], cargo_nombre=r[8]) for r in rows]

    def save(self):
        # Validaciones mínimas por NOT NULL
        if not self.prov_cod:
            raise ValueError("prov_cod es obligatorio")
        if not self.cont_nombre:
            raise ValueError("cont_nombre es obligatorio")
        if not self.cont_correo:
            raise ValueError("cont_correo es obligatorio")
        if not self.cont_celular:
            raise ValueError("cont_celular es obligatorio")

        conn = get_db_connection(); cur = conn.cursor()
        if self.cont_id:
            cur.execute("""
                UPDATE GLB_PROV_CONTACTO
                   SET CONT_NUM_DOC = ?, CONT_NOMBRE = ?, CONT_CORREO = ?,
                       CONT_CELULAR = ?, CARGO_ID = ?, CONT_ESTADO = ?
                 WHERE CONT_ID = ?
            """, (self.cont_num_doc, self.cont_nombre, self.cont_correo,
                  self.cont_celular, self.cargo_id, self.cont_estado or 1, self.cont_id))
        else:
            cur.execute("""
                INSERT INTO GLB_PROV_CONTACTO
                    (CONT_NUM_DOC, CONT_NOMBRE, CONT_CORREO, CONT_CELULAR,
                     CARGO_ID, CONT_ESTADO, PROV_COD)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (self.cont_num_doc, self.cont_nombre, self.cont_correo,
                  self.cont_celular, self.cargo_id, self.cont_estado or 1, self.prov_cod))
            cur.execute("SELECT CAST(SCOPE_IDENTITY() AS INT)")
            self.cont_id = cur.fetchone()[0]
        conn.commit(); cur.close(); conn.close()

    def delete(self):
        # Baja lógica = CONT_ESTADO = 0
        conn = get_db_connection(); cur = conn.cursor()
        cur.execute("""
            UPDATE GLB_PROV_CONTACTO SET CONT_ESTADO = 0 WHERE CONT_ID = ?
        """, (self.cont_id,))
        conn.commit(); cur.close(); conn.close()

class ContactoCargo:
    def __init__(self, cargo_id=None, cargo_nombre=None):
        self.cargo_id = cargo_id
        self.cargo_nombre = cargo_nombre

    @staticmethod
    def get_all():
        conn = get_db_connection(); cur = conn.cursor()
        cur.execute("""
            SELECT CARGO_ID, CARGO_NOMBRE
            FROM GLB_PROV_CONTACTO_CARGO
            ORDER BY CARGO_NOMBRE
        """)
        rows = cur.fetchall()
        cur.close(); conn.close()
        return [ContactoCargo(r[0], r[1]) for r in rows]

