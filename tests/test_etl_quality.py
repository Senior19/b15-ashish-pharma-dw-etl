import csv
import os
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import db_connector
from cleansing import product
from etl_fact_sales import load_facts


class FakeCursor:
    def __init__(self):
        self.row = None
        self.insert_params = None
        self.closed = False

    def execute(self, query, params=None):
        if query.startswith("SELECT hcp_sk"):
            self.row = {"hcp_sk": 4}
        elif query.startswith("SELECT product_sk"):
            self.row = {
                "product_sk": 8,
                "unit_price": Decimal("1.01"),
                "rebate_pct": Decimal("10.00"),
            }
        elif query.startswith("INSERT INTO Fact_Rx_Sales"):
            self.insert_params = params

    def fetchone(self):
        return self.row

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self):
        self.fake_cursor = FakeCursor()
        self.committed = False
        self.rolled_back = False

    def cursor(self, dictionary=False):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class EtlQualityTests(unittest.TestCase):
    def test_mysql_environment_overrides_config_and_supports_percent_password(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.ini"
            config_path.write_text(
                "[mysql]\nhost = config-host\nport = 3306\nuser = demo\n"
                "password = old%value\ndatabase = demo_db\n",
                encoding="utf-8",
            )
            with patch.object(db_connector, "CONFIG_PATH", config_path), patch.dict(
                os.environ,
                {
                    "PHARMA_MYSQL_HOST": "127.0.0.1",
                    "PHARMA_MYSQL_PASSWORD": "new%value",
                },
            ):
                config = db_connector.load_config()

        self.assertEqual(config["mysql"]["host"], "127.0.0.1")
        self.assertEqual(config["mysql"]["password"], "new%value")

    def test_connect_does_not_create_database_by_default(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.ini"
            config_path.write_text(
                "[mysql]\nhost = 127.0.0.1\nport = 3306\nuser = demo\n"
                "password = secret\ndatabase = demo_db\n",
                encoding="utf-8",
            )
            with patch.object(db_connector, "CONFIG_PATH", config_path), patch.object(
                db_connector.mysql.connector, "connect", return_value=object()
            ) as mysql_connect:
                db_connector.connect()

        mysql_connect.assert_called_once()
        self.assertEqual(mysql_connect.call_args.kwargs["database"], "demo_db")

    def test_product_rejects_rebate_outside_database_range(self):
        row = {
            "product_id": "P-1",
            "launch_date": "2026-01-01",
            "unit_price": "10.00",
            "rebate_pct": "100.01",
        }

        with self.assertRaisesRegex(ValueError, "rebate_pct"):
            product(row)

    def test_facts_use_decimal_money_rounding_and_close_cursor(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "facts.csv"
            with source.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "rx_id", "rx_date", "hcp_id", "product_id",
                        "trx_qty", "nrx_qty",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "rx_id": "RX-1",
                        "rx_date": "2026-01-01",
                        "hcp_id": "HCP-1",
                        "product_id": "P-1",
                        "trx_qty": "5",
                        "nrx_qty": "1",
                    }
                )

            connection = FakeConnection()
            load_facts(connection, source)

        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        self.assertTrue(connection.fake_cursor.closed)
        params = connection.fake_cursor.insert_params
        self.assertEqual(params[6], Decimal("5.05"))
        self.assertEqual(params[7], Decimal("0.51"))
        self.assertEqual(params[8], Decimal("4.54"))
        self.assertEqual(params[9], Decimal("20.00"))

    def test_invalid_fact_quantity_rolls_back_and_closes_cursor(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "facts.csv"
            with source.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "rx_id", "rx_date", "hcp_id", "product_id",
                        "trx_qty", "nrx_qty",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "rx_id": "RX-1",
                        "rx_date": "2026-01-01",
                        "hcp_id": "HCP-1",
                        "product_id": "P-1",
                        "trx_qty": "2",
                        "nrx_qty": "3",
                    }
                )

            connection = FakeConnection()
            with self.assertRaisesRegex(ValueError, "Bad quantities"):
                load_facts(connection, source)

        self.assertTrue(connection.rolled_back)
        self.assertFalse(connection.committed)
        self.assertTrue(connection.fake_cursor.closed)


if __name__ == "__main__":
    unittest.main()
