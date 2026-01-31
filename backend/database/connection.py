# database/connection.py
import pyodbc
from config import Config

def get_db_connection():
    cfg = Config.DATABASE_CONFIG
    conn_str = (
        f"DRIVER={{{cfg['driver']}}};"
        f"SERVER={cfg['server']};"
        f"DATABASE={cfg['database']};"
        f"UID={cfg['username']};"
        f"PWD={cfg['password']};"
        f"Encrypt={cfg.get('encrypt','yes')};"
        f"TrustServerCertificate={cfg.get('trust_cert','no')};"
        f"LoginTimeout={cfg.get('timeout',15)};"
    )
    return pyodbc.connect(conn_str)
