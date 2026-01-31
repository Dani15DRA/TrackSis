
#config
import os

class Config:
    # Azure AD Configuration
    CLIENT_ID = os.environ.get('AZURE_CLIENT_ID', '2ad2d203-e67f-4f77-9609-54863e2fb53e')
    CLIENT_SECRET = os.environ.get('AZURE_CLIENT_SECRET', 'a329116f-bf0a-4f39-b6ae-094a0f118407')
    TENANT_ID = os.environ.get('AZURE_TENANT_ID', 'b4a40545-7779-4b38-aff7-1f1738f80840')
    AUTHORITY = f"https://login.microsoftonline.com/{TENANT_ID}"
    SCOPE = ["User.Read"]
    EMAIL_TEST = os.getenv('EMAIL_TEST', 'daniela.angulo@sider.com.pe')

    # Database Configuration
    DATABASE_CONFIG = {
        'driver': 'ODBC Driver 17 for SQL Server',  
        'server': 'tcp:sqlpeawsprd01.c2hw36vbju9d.us-east-1.rds.amazonaws.com,1433',
        'database': 'DB_REPO_SUMINISTROS',
        'username': 'jmancos',
        'password': '$Lula618741',
        'encrypt': 'yes',
        'trust_cert': 'yes',          
        'timeout': 15,
    }