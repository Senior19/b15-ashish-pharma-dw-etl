# Commercial Pharma HCP Territory Realignment ETL

A Python ETL pipeline that loads HCP and product source data into MySQL, tracks
HCP territory changes with Slowly Changing Dimension Type 2 (SCD2), creates
prescription sales facts, and exports validation evidence.

## Project layout

| Path | Purpose |
|---|---|
| `src/etl_dim_hcp.py` | Initializes the warehouse and runs the ETL phases. |
| `src/etl_fact_sales.py` | Loads products and sales facts; validates data and exports evidence. |
| `src/cleansing.py` | Shared HCP/product cleaning and input validation. |
| `src/db_connector.py` | Loads configuration, connects to MySQL, and configures logging. |
| `data/` | HCP, product, and prescription source CSV files. |
| `ddl/` | Warehouse schema and seed SQL. |
| `tests/` | Unit and SQL validation checks. |
| `evidence/` | Generated CSV snapshots and expected results. |
| `logs/` | Timestamped ETL run logs. |

## Requirements

- Python 3
- MySQL Server
- A MySQL account with access to the project database and permission to create
  and modify tables in it

Install the Python dependency from the project directory:

```powershell
python -m pip install -r requirements.txt
```

## Configure MySQL

1. Start MySQL.
2. Copy the example configuration:

   ```powershell
   Copy-Item .\config.ini.example .\config.ini
   ```

3. Edit `[mysql]` in `config.ini` with your host, port, username, password, and
   database name.
4. Create that database if it does not already exist. For the example database:

   ```sql
   CREATE DATABASE IF NOT EXISTS commercial_pharma_scd2;
   ```

`config.ini` is excluded by `.gitignore`. Alternatively, override its MySQL
settings with these environment variables:

| Variable | Setting |
|---|---|
| `PHARMA_MYSQL_HOST` | MySQL host |
| `PHARMA_MYSQL_PORT` | MySQL port |
| `PHARMA_MYSQL_USER` | MySQL username |
| `PHARMA_MYSQL_PASSWORD` | MySQL password |
| `PHARMA_MYSQL_DATABASE` | Database name |

Keep credentials out of source control, screenshots, and logs. The ETL connects
to the configured database without trying to create it; this avoids requiring
database-creation privileges from the ETL account.

## Run the pipeline

Run these commands from the project directory (the directory containing
`src/`, `data/`, and `ddl/`), in order:

```powershell
python .\src\etl_dim_hcp.py --phase init --reset
python .\src\etl_dim_hcp.py --phase day1
python .\src\etl_dim_hcp.py --phase day2
python .\src\etl_dim_hcp.py --phase product
python .\src\etl_dim_hcp.py --phase facts
python .\src\etl_dim_hcp.py --phase validate
python .\src\etl_dim_hcp.py --phase evidence
```

> **Warning:** `--reset` drops the project's `Fact_Rx_Sales`, `Dim_Product`,
> `control_table`, and `Dim_HCP` tables before recreating them. Use it only when
> you intend to discard and rebuild the project data.

## ETL workflow

```mermaid
---
config:
  theme: forest
---
flowchart TD
    Config["MySQL config<br/>config.ini or environment variables"] --> Runner["Python ETL runner"]
    Runner --> Init["Initialize schema"]
    Init --> Day1["Load Day 1 HCPs"]
    Day1 --> Day2["Load Day 2 HCP changes<br/>Apply SCD2"]
    Day2 --> Product["Load products"]
    Product --> Facts["Load sales facts"]
    Facts --> Validate["Validate data"]
    Validate --> Warehouse[("MySQL warehouse")]
    Warehouse --> Evidence["Export evidence CSVs"]
    Runner --> Logs["Timestamped logs"]
    HcpDay1["Day 1 HCP CSV"] --> Day1
    HcpDay2["Day 2 HCP CSV"] --> Day2
    ProductCsv["Product CSV"] --> Product
    RxCsv["Prescription CSV"] --> Facts
```

### ETL phases

| Phase | Action |
|---|---|
| `init` | Creates or updates warehouse tables and seeds the unknown HCP and watermark. |
| `day1` | Loads and deduplicates baseline HCP records; records the initial watermarks. |
| `day2` | Loads new/changed HCP records and creates SCD2 versions for tracked changes. |
| `product` | Cleans and upserts the product catalog. |
| `facts` | Loads prescription facts, resolves point-in-time HCP keys, and calculates sales. |
| `validate` | Runs dimension, fact, cleansing, and referential-integrity checks. |
| `evidence` | Exports full and selected database snapshots as CSV files. |

`--reset` is valid only with `--phase init` or `--phase all`. Running `day1`
requires an empty HCP dimension; rerun `init --reset` before repeating the
pipeline from scratch.

## Outputs and verification

- Timestamped run logs are written to the configured `log_dir` (default:
  `logs/`).
- Control watermark snapshots are written as
  `evidence/control_before_day2.csv` and `evidence/control_after_day2.csv`.
- HCP history and fact snapshots are written to `evidence/`, including
  `hcp_scd2_actual.csv` and `fact_mapping_actual.csv`.
- Warehouse rows include a `load_db` timestamp populated by MySQL.

Run the focused Python tests from the project directory:

```powershell
python -m unittest discover -s tests -v
```

The additional `tests/validation.sql` file contains SQL checks for inspecting
the loaded dimension and fact data.

## Database notes

The schema uses MySQL `AUTO_INCREMENT`, `DATETIME`, `DECIMAL`, InnoDB
transactions, and `%s` parameterized queries. The initializer adds the
`load_db` column to existing project tables when it is missing.

---

Made by **Ashish Jha** — AI/ML Engineer
