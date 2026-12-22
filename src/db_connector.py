###############################################################################
# Script Name: db_connector.py
# Objective: Reads project configuration, connects to the Commercial Pharma
#            MySQL database, and configures timestamped run logging.
# Created by: Ashish Kumar Jha
# Created date: 2026-12-19
# Modified date: 2026-12-21
# Modified by: Ashish Kumar Jha
# Comments: Connection values and log naming are read from config.ini.
###############################################################################
# Pseudocode:
# 1. Locate and read config.ini from the project directory.
# 2. Validate the configured MySQL database name.
# 3. Connect to MySQL and create the configured database when permitted and absent.
# 4. Reconnect to the project database and return the connection.
# 5. Configure console and timestamped file logging from the paths section.
###############################################################################
###############################################################################
# Step 1: Import configuration, logging, validation, timestamp, path, and MySQL connector libraries.
###############################################################################
import configparser
import logging
import os
import re
from datetime import datetime
from pathlib import Path
import mysql.connector

###############################################################################
# Step 2: Resolve the project root and the project configuration file location.
###############################################################################
ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.ini"

###############################################################################
# Step 3: Read config.ini and fail clearly when the project settings are unavailable.
###############################################################################
def load_config():
    config = configparser.ConfigParser(interpolation=None)
    if not config.read(CONFIG_PATH, encoding="utf-8"):
        raise FileNotFoundError(f"Missing configuration: {CONFIG_PATH}")

    if "mysql" not in config:
        raise ValueError(f"Missing [mysql] section in {CONFIG_PATH}")

    for key in ("host", "port", "user", "password", "database"):
        environment_key = f"PHARMA_MYSQL_{key.upper()}"
        value = os.environ.get(environment_key)
        if value is not None:
            config["mysql"][key] = value

    return config

###############################################################################
# Step 4: Validate settings and connect with only the permissions the ETL needs.
###############################################################################
def connect(create_database=False):
    c = load_config()["mysql"]
    database = c["database"]
    if not re.fullmatch(r"[A-Za-z0-9_]+", database):
        raise ValueError("Database name in config.ini must contain only letters, digits, and underscores")

    try:
        port = c.getint("port")
    except ValueError as exc:
        raise ValueError("MySQL port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise ValueError("MySQL port must be between 1 and 65535")
    if not c.get("host", "").strip() or not c.get("user", "").strip():
        raise ValueError("MySQL host and user must not be empty")

    connection_timeout = c.getint("connection_timeout", fallback=10)
    if not 1 <= connection_timeout <= 300:
        raise ValueError("MySQL connection_timeout must be between 1 and 300 seconds")

    credentials = dict(
        host=c["host"].strip(),
        port=port,
        user=c["user"].strip(),
        password=c["password"],
        connection_timeout=connection_timeout,
    )
    if create_database:
        admin = mysql.connector.connect(**credentials)
        try:
            cur = admin.cursor()
            try:
                cur.execute(f"CREATE DATABASE IF NOT EXISTS `{database}`")
            finally:
                cur.close()
        finally:
            admin.close()
    return mysql.connector.connect(**credentials, database=database)

###############################################################################
# Step 5: Create the configured log folder and attach timestamped file and console handlers.
###############################################################################
def setup_logging(script_name):
    cfg = load_config()
    log_dir = ROOT / cfg["paths"].get("log_dir", "logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = log_dir / f"{cfg['paths'].get('log_prefix','commercial_pharma')}_{Path(script_name).stem}_{stamp}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.FileHandler(path, encoding="utf-8"),
            logging.StreamHandler(),
        ],
        force=True,
    )
    return path






