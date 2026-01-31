from database.connection import get_db_connection

class ProveedorSAP:
    def __init__(self, cod_prov=None, des_prov=None, pais=None, incoterm=None, email=None,
                 direccion=None, condicion_pago=None, fecha_creacion=None, usuario_creacion=None,
                 esquema=None, ciudad=None, moneda=None, telefono1=None, peticion_borrado=None,
                 bloq_contable=None, bloq_org_compra=None, bloq_borrado=None, bloq_pago=None,
                 bloqueado=None, monto_total_usd=None, cant_oc=None, cant_oc_pendiente=None,
                 fecha_creacion_reg=None, fecha_actualizacion=None, prov_origen=None):
        self.cod_prov = cod_prov; self.des_prov = des_prov; self.pais = pais
        self.incoterm = incoterm; self.email = email; self.direccion = direccion
        self.condicion_pago = condicion_pago; self.fecha_creacion = fecha_creacion
        self.usuario_creacion = usuario_creacion; self.esquema = esquema; self.ciudad = ciudad
        self.moneda = moneda; self.telefono1 = telefono1; self.peticion_borrado = peticion_borrado
        self.bloq_contable = bloq_contable; self.bloq_org_compra = bloq_org_compra
        self.bloq_borrado = bloq_borrado; self.bloq_pago = bloq_pago; self.bloqueado = bloqueado
        self.monto_total_usd = monto_total_usd; self.cant_oc = cant_oc; self.cant_oc_pendiente = cant_oc_pendiente
        self.fecha_creacion_reg = fecha_creacion_reg; self.fecha_actualizacion = fecha_actualizacion
        self.prov_origen = prov_origen

    @staticmethod
    def get_all():
        conn = get_db_connection(); cur = conn.cursor()
        cur.execute("""
            SELECT COD_PROV, DES_PROV, PAIS, INCOTERM, EMAIL, DIRECCION, CONDICION_PAGO,
                   FECHA_CREACION, USUARIO_CREACION, ESQUEMA, CIUDAD, MONEDA, TELEFONO1,
                   PETICION_BORRADO, BLOQ_CONTABLE, BLOQ_ORG_COMPRA, BLOQ_BORRADO, BLOQ_PAGO,
                   BLOQUEADO, MONTO_TOTAL_USD, CANT_OC, CANT_OC_PENDIENTE, PROV_ORIGEN,
                   FECHA_CREACION_REG, FECHA_ACTUALIZACION
              FROM GLB_PROVEEDOR
            ORDER BY DES_PROV
        """)
        rows = cur.fetchall(); cur.close(); conn.close()
        out = []
        for r in rows:
            out.append(ProveedorSAP(
                cod_prov=r[0], des_prov=r[1], pais=r[2], incoterm=r[3], email=r[4], direccion=r[5],
                condicion_pago=r[6], fecha_creacion=r[7], usuario_creacion=r[8], esquema=r[9],
                ciudad=r[10], moneda=r[11], telefono1=r[12], peticion_borrado=r[13],
                bloq_contable=r[14], bloq_org_compra=r[15], bloq_borrado=r[16], bloq_pago=r[17],
                bloqueado=r[18], monto_total_usd=r[19], cant_oc=r[20], cant_oc_pendiente=r[21],
                prov_origen=r[22], fecha_creacion_reg=r[23], fecha_actualizacion=r[24]
            ))
        return out

    @staticmethod
    def get_by_cod_prov(cod_prov: str):
        conn = get_db_connection(); cur = conn.cursor()
        cur.execute("""
            SELECT COD_PROV, DES_PROV, PAIS, INCOTERM, EMAIL, DIRECCION, CONDICION_PAGO,
                   FECHA_CREACION, USUARIO_CREACION, ESQUEMA, CIUDAD, MONEDA, TELEFONO1,
                   PETICION_BORRADO, BLOQ_CONTABLE, BLOQ_ORG_COMPRA, BLOQ_BORRADO, BLOQ_PAGO,
                   BLOQUEADO, MONTO_TOTAL_USD, CANT_OC, CANT_OC_PENDIENTE, PROV_ORIGEN,
                   FECHA_CREACION_REG, FECHA_ACTUALIZACION
              FROM GLB_PROVEEDOR
             WHERE COD_PROV = ?
        """, (cod_prov,))
        r = cur.fetchone(); cur.close(); conn.close()
        if not r: return None
        return ProveedorSAP(
            cod_prov=r[0], des_prov=r[1], pais=r[2], incoterm=r[3], email=r[4], direccion=r[5],
            condicion_pago=r[6], fecha_creacion=r[7], usuario_creacion=r[8], esquema=r[9],
            ciudad=r[10], moneda=r[11], telefono1=r[12], peticion_borrado=r[13],
            bloq_contable=r[14], bloq_org_compra=r[15], bloq_borrado=r[16], bloq_pago=r[17],
            bloqueado=r[18], monto_total_usd=r[19], cant_oc=r[20], cant_oc_pendiente=r[21],
            prov_origen=r[22], fecha_creacion_reg=r[23], fecha_actualizacion=r[24]
        )
