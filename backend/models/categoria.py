from database.connection import get_db_connection

class CategoriaMaterial:
    def __init__(self, COD_CAT_MATERIAL=None, 
        DES_CAT_MATERIAL=None, TIPO_CAT_MATERIAL = None, 
        COD_PROV = None ):
        self.COD_CAT_MATERIAL = COD_CAT_MATERIAL
        self.DES_CAT_MATERIAL = DES_CAT_MATERIAL
        self.TIPO_CAT_MATERIAL = TIPO_CAT_MATERIAL
        self.COD_PROV = COD_PROV
        
    @staticmethod
    def get_all():
        """Obtener todas las categorías de SAP"""
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT [COD_CAT_MATERIAL], [DES_CAT_MATERIAL], [TIPO_CAT_MATERIAL]
            FROM [GLB_CATEGORIA_MATERIAL] ORDER BY [COD_CAT_MATERIAL]
        ''')
        
        categorias = []
        for row in cursor.fetchall():
            categorias.append(CategoriaMaterial(
                COD_CAT_MATERIAL=row[0], DES_CAT_MATERIAL=row[1], TIPO_CAT_MATERIAL=row[2]))
        
        cursor.close()
        conn.close()
        return categorias
    
    @staticmethod
    def get_by_cod_prov():
        """Obtener todas las categorías de SAP"""
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT DISTINCT A.COD_PROV, B.COD_CAT_MATERIAL FROM GLB_PROVEEDOR A
            JOIN ORDEN_COMPRA B ON A.COD_PROV = B.COD_PROV
            WHERE ESTADO_OC <> 'X' 
            GROUP BY A.COD_PROV, B.COD_CAT_MATERIAL 
            ORDER BY 1
        ''')
        
        categorias_cod_prov = []
        for row in cursor.fetchall():
            categorias_cod_prov.append(CategoriaMaterial(
                COD_PROV=row[0], COD_CAT_MATERIAL=row[1]))
        
        cursor.close()
        conn.close()
        return categorias_cod_prov