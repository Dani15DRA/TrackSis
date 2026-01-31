import pandas as pd
import pyodbc
from datetime import datetime
from database.connection import get_db_connection

def limpiar_fecha(fecha):
    """Convierte fechas tipo 31.07.2017 a datetime.date (para SQL Server)."""
    if pd.isna(fecha):
        return None
    try:
        # Si viene como string tipo dd.mm.aaaa
        if isinstance(fecha, str):
            return datetime.strptime(fecha, "%d.%m.%Y").date()
        # Si viene como datetime de Excel
        elif isinstance(fecha, datetime):
            return fecha.date()
    except:
        return None
    return None
def procesar_excel_proveedores(file_path):
    # Leer excel
    df = pd.read_excel(file_path, dtype=str)
    
    # Limpiar datos básicos
    df = df.dropna(subset=['COD_PROV'])
    df = df[df['COD_PROV'].str.strip() != '']
    df.columns = df.columns.str.strip().str.upper()

    # Limpiar fechas
    if "FECHA_CREACION" in df.columns:
        df["FECHA_CREACION"] = df["FECHA_CREACION"].apply(limpiar_fecha)

    conn = get_db_connection()
    cursor = conn.cursor()

    resultado = {"insertados": 0}

    try:
        # 1. ELIMINAR datos existentes 
        cursor.execute("TRUNCATE TABLE GLB_PROVEEDOR")
        print("Datos antiguos eliminados")

        # 2. PREPARAR datos para inserción masiva
        # Solo las columnas que existen en ambos lados (Excel y BD)
        columnas_bd = [
            'COD_PROV', 'DES_PROV', 'PAIS', 'INCOTERM', 'EMAIL', 'DIRECCION',
            'CONDICION_PAGO', 'FECHA_CREACION', 'USUARIO_CREACION', 'ESQUEMA',
            'CIUDAD', 'MONEDA', 'TELEFONO1', 'PETICION_BORRADO', 'BLOQ_CONTABLE',
            'BLOQ_ORG_COMPRA', 'BLOQ_BORRADO', 'BLOQ_PAGO'
        ]

        # Filtrar solo las columnas que existen en el DataFrame
        columnas_existentes = [col for col in columnas_bd if col in df.columns]
        
        # 3. CONSTRUIR consulta SQL dinámica
        placeholders = ', '.join(['?'] * len(columnas_existentes))
        insert_query = f"""
            INSERT INTO GLB_PROVEEDOR ({', '.join(columnas_existentes)})
            VALUES ({placeholders})
        """

        # 4. EJECUTAR inserción masiva con fast_executemany
        cursor.fast_executemany = True
        
        # Preparar datos
        datos = []
        for _, row in df.iterrows():
            fila = []
            for col in columnas_existentes:
                valor = row.get(col, '')
                fila.append(str(valor).strip() if pd.notna(valor) and valor != '' else None)
            datos.append(fila)

        # Insertar TODO de una vez (más rápido)
        cursor.executemany(insert_query, datos)
        resultado["insertados"] = len(datos)
        
        print(f"Datos insertados: {resultado['insertados']} registros")

        # 5. Ejecutar actualizaciones
        ejecutar_actualizaciones(cursor)

        conn.commit()

    except Exception as e:
        conn.rollback()
        print(f"Error: {str(e)}")
        raise e
    finally:
        cursor.close()
        conn.close()

    return resultado

def ejecutar_actualizaciones(cursor):
    """Ejecuta las actualizaciones globales en PROVEEDOR después de la carga."""
    
    try:
        print("Iniciando actualización BLOQUEADO...")
        # BLOQUEADO
        cursor.execute("""
            UPDATE GLB_PROVEEDOR
            SET BLOQUEADO = 
                CASE WHEN PETICION_BORRADO = 'X' OR
                          BLOQ_CONTABLE = 'X' OR
                          BLOQ_ORG_COMPRA = 'X' OR
                          BLOQ_BORRADO = 'X' OR
                          BLOQ_PAGO = 'X' 
                     THEN 'BLOQUEADO' ELSE NULL END
        """)
        print("Actualización BLOQUEADO completada")

        print("Iniciando actualización MONTO_TOTAL_USD...")
        # MONTO_TOTAL_USD - con manejo de nulos
        cursor.execute("""
            UPDATE GLB_PROVEEDOR
            SET MONTO_TOTAL_USD = ISNULL((
                SELECT SUM(ISNULL(MONTO_TOTAL_USD, 0))
                FROM ORDEN_COMPRA
                WHERE ORDEN_COMPRA.COD_PROV = GLB_PROVEEDOR.COD_PROV 
                  AND (ESTADO_OC IS NULL OR ESTADO_OC <> 'X')
                  AND FECHA_OC >= DATEFROMPARTS(YEAR(GETDATE()) - 1, 1, 1)
                  AND FECHA_OC <= GETDATE()
            ), 0)
        """)
        print("Actualización MONTO_TOTAL_USD completada")

        print("Iniciando actualización CANT_OC...")
        # CANT_OC
        cursor.execute("""
            UPDATE GLB_PROVEEDOR
            SET CANT_OC = ISNULL((
                SELECT COUNT(OC)
                FROM ORDEN_COMPRA
                WHERE ORDEN_COMPRA.COD_PROV = GLB_PROVEEDOR.COD_PROV 
                  AND (ESTADO_OC IS NULL OR ESTADO_OC <> 'X')
                  AND FECHA_OC >= DATEFROMPARTS(YEAR(GETDATE()) - 1, 1, 1)
                  AND FECHA_OC <= GETDATE()
            ), 0)
        """)
        print("Actualización CANT_OC completada")

        print("Iniciando actualización CANT_OC_PENDIENTE...")
        # CANT_OC_PENDIENTE
        cursor.execute("""
            UPDATE GLB_PROVEEDOR
            SET CANT_OC_PENDIENTE = ISNULL((
                SELECT COUNT(OC)
                FROM ORDEN_COMPRA
                WHERE ORDEN_COMPRA.COD_PROV = GLB_PROVEEDOR.COD_PROV 
                  AND (ESTADO_OC IS NULL OR ESTADO_OC <> 'X')
                  AND ISNULL(VALOR_X_INGRESAR, 0) <> 0 
                  AND FECHA_OC >= DATEFROMPARTS(YEAR(GETDATE()) - 2, 1, 1)
                  AND FECHA_OC <= GETDATE()
            ), 0)
        """)
        print("Actualización CANT_OC_PENDIENTE completada")

        print("Iniciando actualización CANT_OC_PENDIENTE...")
        # CANT_OC_PENDIENTE
        cursor.execute("""
            UPDATE GLB_PROVEEDOR
            SET PROV_ORIGEN = ISNULL((
                CASE WHEN PAIS = 'PE'
                     THEN 'NACIONAL' ELSE 'IMPORTADO' END
                     ), 0)
        """)
        print("Actualización CANT_OC_PENDIENTE completada")

        cursor.execute("""
            INSERT INTO GLB_PROV_PROVEEDOR ( PROV_COD, PROV_NOMBRE, PROV_ESTADO)
            SELECT A.COD_PROV, A.DES_PROV, 0 FROM GLB_PROVEEDOR A
            WHERE NOT EXISTS (SELECT * FROM GLB_PROV_PROVEEDOR B 
            WHERE A.COD_PROV = B.PROV_COD)
        """)
        print("Se insertó correctamente los proveedores nuevos")

    except Exception as e:
        print(f"Error en ejecutar_actualizaciones: {str(e)}")
        raise