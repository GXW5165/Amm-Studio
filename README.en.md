# AMM Studio

[简体中文](README.md) · **English**

AMM Studio grew out of [AMM Exchange Simulator](https://github.com/GXW5165/Amm-Exchange-Simulator.git), an offline simulator for two-asset constant-product pools. Studio brings the model to the browser so you can save experiments, compare the same swap at different pool depths, and track returns for traders and liquidity providers (LPs).

**🌐 Demo** · Web access, experiment execution, and result persistence have been tested. [amm.xwguan.dev](https://amm.xwguan.dev)

## 1. Project, features, and architecture

### 🧪 What you can do in Studio

| Workspace | What you can do |
| --- | --- |
| 🧩 Design | Start with one of six templates. Edit reserves, fees, balances, and events, or turn a price-history CSV into swap orders. |
| 📚 Plans | Save an input version, edit a copy, or rerun a specific version. Each account has its own plans and runs. |
| 🎛️ Parameter sweeps | Vary pool depth, fee rate, or order size across 2–8 values. The batch commits atomically; compare the first and last runs side by side. |
| 📈 Results | Inspect price curves, trade records, fees, and participant P&L. Export CSV or Excel, print to PDF, or reuse the inputs from a saved run. |

The six templates cover a multi-trader market, external arbitrage, a standard three-trader experiment, deep-pool liquidity rotation, low-liquidity stress, and a volatile multi-trader market. [Scenario templates](configs/) · [Sample prices](data/)

### 🧭 How a run moves through the system

```mermaid
flowchart TD
    UI["Browser · Vue workbench"] -->|Submit run| API["HTTP entry · Flask / Waitress"]
    API --> APP["Application · validate and orchestrate"]
    APP --> SIM["Simulator and AMM · execute events"]
    SIM --> MET["Analytics · compute metrics"]
    MET -->|Return results| API
    API -->|Save snapshot| STORE["Storage · SQLAlchemy"]
    STORE --> DB[("PostgreSQL")]
```

| Directory or entry point | Responsibility |
| --- | --- |
| [frontend/src/](frontend/src/) | Vue workbench, design and analysis views, charts, and sign-in. Flask serves the Vite build and API from the same origin. |
| [src/api.py](src/api.py) · [src/store.py](src/store.py) | HTTP requests, sessions, ownership checks, transactions, and PostgreSQL connections through SQLAlchemy. |
| [src/application/](src/application/) | Load and validate inputs, allocate initial LP shares, convert price history, run experiments, and produce snapshots and workbooks. |
| [src/domain/](src/domain/) · [src/amm/](src/amm/) | Pools, users, pricing, bidirectional swaps, liquidity operations, and arbitrage execution. |
| [src/simulator/](src/simulator/) · [src/analytics/](src/analytics/) | Advance pool state event by event and derive slippage, depth, LP returns, and impermanent loss. |
| [tests/](tests/) · [tools/](tools/) | Model and API regression tests, PostgreSQL setup and connection checks, and Chrome end-to-end verification. |

### 🗂️ How plans and runs relate

```mermaid
flowchart TD
    EDIT["Edit inputs"] -->|Save version| PLAN["Saved plan version"]
    EDIT --> RUN["Execute experiment"]
    PLAN -->|Run version| RUN
    RUN --> VIEW["Inspect run snapshot"]
    VIEW -->|Reuse inputs| EDIT
```

In PostgreSQL, `plans` stores inputs and parent-version links. Each entry in `runs` captures the inputs, model version, and outputs at execution time. Open a historical run to inspect its original result, or rerun its inputs to compare model versions.

### 📊 Reading the results

- **Swaps and fees.** For reserves X and Y, an input of q units of X yields `Y × γq / (X + γq)` units of Y, where γ = 1 − fee rate. Fees remain in the pool. For a fixed order, a deeper pool generally brings execution closer to the pre-trade spot price.
- **Liquidity and P&L.** Initial LP supply is `√(X × Y)`; later deposits and withdrawals follow reserve proportions. Slippage includes fees. Final participant P&L uses the closing pool price, and the impermanent-loss benchmark uses the opening and closing pool prices.
- **Arbitrage and time.** Arbitrage model v2 optimizes gross profit against a fixed external quote, then applies the trade cap. Event order is the default time scale. Annualized metrics require an explicit time unit, measurable duration, and an eligible position. The model omits an external order book, blockchain fees, and network latency.

## 2. Usage, deployment, and maintenance

### Your first experiment

1. Open the demo or your own deployment, register a web account, and select the multi-trader market in the design view. Keep the default sequence of trades.
2. Save a plan version. Open the parameter sweep, choose the depth multiplier, enter `1, 2`, and run. Pool depth is the only input that changes.
3. In the results view, compare the output and slippage of the same trade, then download Excel or CSV. Saved plans and runs remain available after a refresh.
4. For a price-driven experiment, import a CSV with `timestamp,price_y_per_x` and 2–500 observations in the events panel. Qualifying price changes generate swap orders and replace the current event sequence. [Example CSV](data/volatile_market.csv)

### Prepare the source, database, and frontend

```sh
git clone https://github.com/GXW5165/Amm-Studio.git
cd Amm-Studio
```

Use Python 3.12 (the Ubuntu 22.04 deployment also ran on Python 3.10), PostgreSQL, and Node.js 24.x starting at 24.12. Node.js is needed for development and builds. With prebuilt assets, the runtime host only needs Python and the database.

**Database.** From the project root, run the command below as a database administrator. On Ubuntu with peer authentication, use `sudo -u postgres psql -d postgres < tools/setup_postgres.sql`. The script prompts for a password when creating the application role and creates `amm_lab` owned by `amm_app`. Existing roles and databases are reused; ensure the role can create tables and read and write data. Web users register separately in the application.

```sh
psql -U postgres -d postgres -f tools/setup_postgres.sql
```

**Frontend.** The repository excludes `frontend/dist/`. Run `npm --prefix frontend run build` before deployment. Build from the project root. In Windows PowerShell, use `npm.cmd` if needed. The build produces `frontend/dist/index.html`.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
```

**Participant PnL.** `total_pnl_in_y` compares combined wallet and LP values at the final price. The residual `position_pnl_in_y` includes deposits and withdrawals after accounting for fees and signed impermanent loss. In v3, `il_loss_in_y` is a negative contribution measured against holding the initial LP tokens’ underlying assets at the final price. It does not track individual deposits and withdrawals. Stored v2 snapshots used both sign conventions. Rerun their original plans to compare this field across versions.

### Windows development

On first use, create the Python environment in PowerShell and store the database credential for the current Windows user.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$dir = Join-Path $env:LOCALAPPDATA 'AmmLab'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Get-Credential -UserName amm_app -Message 'PostgreSQL password' |
    Export-Clixml -LiteralPath (Join-Path $dir 'amm_app.xml')
.\运行实验台.cmd
```

Open <http://127.0.0.1:8765/>. Press Ctrl+C in the terminal to stop, or double-click the launcher to start it again. For Vue development, run `npm.cmd --prefix frontend run dev` in a second terminal. Vite serves port 5173 and proxies the API to port 8765.

On Linux/macOS, set `PGPASSWORD` or `AMM_DATABASE_URL` and run `sh start-lab.sh`.

### Linux server and HTTPS

This example uses a single Ubuntu host. Place `start-lab.sh`, `src/`, `configs/`, `requirements.txt`, and the built `frontend/dist/` under `/opt/amm-studio/`, preserving their layout. Initialize PostgreSQL as above, then create a virtual environment on the server and install the runtime dependencies.

```sh
cd /opt/amm-studio
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

**① Background service.** Create a non-login system user named `amm-studio` with read and execute access to the release and interpreter. Set `PGPASSWORD` to the application role password and `AMM_HTTPS=1` in a root-owned, mode-600 `/etc/amm-studio.env`. With local Caddy, add `AMM_TRUST_PROXY=1` on its own line in this file. Leave it disabled for direct connections. Save this unit as `/etc/systemd/system/amm-studio.service`.

```ini
[Unit]
Description=AMM Studio
After=network.target postgresql.service
Wants=postgresql.service

[Service]
User=amm-studio
WorkingDirectory=/opt/amm-studio
EnvironmentFile=/etc/amm-studio.env
ExecStart=/bin/sh /opt/amm-studio/start-lab.sh
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now amm-studio
curl -fsS http://127.0.0.1:8765/api/health
```

**② DNS and public entry point.** Create a DNS A record pointing your subdomain to the server’s public IPv4 address. Allow inbound TCP 80 and 443; keep Waitress and the local database internal. Install and start Caddy, then add this block to `/etc/caddy/Caddyfile`, replacing the example hostname with your own. Caddy handles certificates and HTTPS for both the UI and API.

```caddyfile
amm.example.com {
    reverse_proxy 127.0.0.1:8765
}
```

```sh
sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl reload caddy
curl -fsS https://amm.example.com/api/health
```

### Configuration, verification, and maintenance

The application reads its process environment. Use your service manager to supply these values. [Example configuration](.env.example)

| Variable | Purpose |
| --- | --- |
| `AMM_DATABASE_URL` | Custom SQLAlchemy URL using `postgresql+psycopg`. Defaults to the local `amm_lab` database. |
| `PGPASSWORD`, `PGPORT` | Password and port for the default connection as `amm_app` (port 5432). The Windows launcher can also read the DPAPI credential above. |
| `AMM_HOST`, `AMM_PORT`, `AMM_THREADS` | The Windows and Linux/macOS launchers default to `127.0.0.1`, `8765`, and `4`. Pass these as CLI options when invoking Waitress directly. |
| `AMM_TRUST_PROXY` | Off by default. Set to `1` for the launcher to accept the client IP from one proxy at 127.0.0.1. |
| `AMM_HTTPS` | Set to `1` on an HTTPS deployment to mark the session cookie Secure. |

| Check | Expected result |
| --- | --- |
| Service and database | `GET /api/health` returns HTTP 200 with `status` and `database` both `ok`. On 503, check the database service, credentials, and port. |
| Assets and persistence | The homepage loads and `GET /api/scenes` returns six templates. Save, run, and export an experiment, then sign in again to verify persistence. |
| Automated tests | In the project virtual environment, run `python -m pytest -q`. API tests use temporary SQLite databases by default. Set `AMM_TEST_DATABASE_URL` to include PostgreSQL. The test role needs permission to create a temporary schema in the test database. Run frontend tests with `npm --prefix frontend test`. With dev dependencies and Chrome installed, point `AMM_QA_URL` at a separate test deployment and run `python tools/check_studio_ui.py` for account, versioning, export, and mobile-width checks. This writes test data. |

- **Operations** · Inspect the service with `sudo systemctl status amm-studio` and its logs with `sudo journalctl -u amm-studio -n 100`. After replacing the release, restart the service and verify the public homepage and health endpoint.
- **Backups and upgrades** · Back up PostgreSQL with `pg_dump -Fc` and rehearse `pg_restore` into a separate empty database. Verify historical runs after recovery. The app creates missing tables on the first business API request; changes to existing schemas require a migration. Keep matching frontend and backend releases together.
- **Capacity and rate limits** · Each process allows 30 authentication attempts per IP per minute and 8 for the same account from that IP. The Caddy configuration above uses the client IP. Clients sharing a NAT address still share its quota. Before increasing traffic, test worker concurrency, database connection capacity, and disk growth from historical snapshots.
