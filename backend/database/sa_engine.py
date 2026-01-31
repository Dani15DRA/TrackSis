# database/sa_engine.py
import urllib.parse
from sqlalchemy import create_engine
from config import Config

def get_sqlalchemy_engine():
    cfg = Config.DATABASE_CONFIG
    odbc_str = (
        f"DRIVER={{{cfg['driver']}}};"
        f"SERVER={cfg['server']};"              
        f"DATABASE={cfg['database']};"
        f"UID={cfg['username']};"
        f"PWD={cfg['password']};"
        f"Encrypt={cfg.get('encrypt','yes')};"
        f"TrustServerCertificate={cfg.get('trust_cert','yes')};"
        f"LoginTimeout={cfg.get('timeout',15)};"
        "MARS_Connection=Yes;"
    )
    # ⬇️ Faltaba esto:
    odbc_encoded = urllib.parse.quote_plus(odbc_str)
    sa_url = f"mssql+pyodbc:///?odbc_connect={odbc_encoded}"

    engine = create_engine(
        sa_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        fast_executemany=True,
    )
    return engine
