from .connection import get_db_connection

def create_tables():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Tabla GLB_PROV_PROVEEDOR
    cursor.execute('''
        IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='GLB_PROV_PROVEEDOR' AND xtype='U')
        CREATE TABLE GLB_PROV_PROVEEDOR (
            PROV_COD VARCHAR(20) PRIMARY KEY NOT NULL,
            PROV_RUC VARCHAR(20) NOT NULL,
            PROV_NOMBRE VARCHAR(100) NOT NULL,
            PROV_DES VARCHAR(1000) NULL,
            PROV_WEB VARCHAR(200) NULL,
            PROV_CELULAR VARCHAR(30) NULL,
            PROV_CORREO VARCHAR(200) NULL,
            PROV_DIRECCION VARCHAR(200) NULL,
            PROV_ESTADO INT NOT NULL DEFAULT 1,
            FECHA_CREACION DATETIME DEFAULT GETDATE(),
            FECHA_ACTUALIZACION DATETIME DEFAULT GETDATE(),
        )
    ''')
    
    # Tabla PROV_CONTACTO
    cursor.execute('''
        IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='PROV_CONTACTO' AND xtype='U')
        CREATE TABLE PROV_CONTACTO (
            CONT_ID INT IDENTITY(1, 1) PRIMARY KEY NOT NULL,
            CONT_NUM_DOC VARCHAR(30) NULL,
            CONT_NOMBRE VARCHAR(200) NULL,
            CONT_CORREO VARCHAR(200) NULL,
            CONT_CELULAR VARCHAR(30) NULL,
            CONT_CARGO VARCHAR(20) NULL,
            CONT_ESTADO INT NOT NULL DEFAULT 1,
            PROV_COD VARCHAR(20) NOT NULL,
            FECHA_CREACION DATETIME DEFAULT GETDATE(),
            FECHA_ACTUALIZACION DATETIME DEFAULT GETDATE(),
            FOREIGN KEY (PROV_COD) REFERENCES GLB_PROV_PROVEEDOR(PROV_COD)
        )
    ''')
    
    conn.commit()
    cursor.close()
    conn.close()