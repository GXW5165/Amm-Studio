# AMM Studio

**简体中文** · [English](README.en.md)

AMM Studio 源自 [AMM Exchange Simulator](https://github.com/GXW5165/Amm-Exchange-Simulator.git)。原项目用离线模拟器研究双资产恒定乘积池；Studio 把同一套模型带到浏览器，让你保存方案、比较不同池深下同一笔兑换的成交价与滑点，并追踪交易者和流动性提供者（LP）的收益。

**🌐 演示地址** · 网页访问、实验运行与结果保存均已验证。[amm.xwguan.dev](https://amm.xwguan.dev)

## 一、项目、功能与结构

### 🧪 在实验台里可以做什么

| 工作区 | 可以做什么 |
| --- | --- |
| 🧩 实验设计 | 从六个模板起步，编辑储备、手续费、参与者余额和事件序列；也可导入历史价格 CSV 生成兑换订单。 |
| 📚 方案库 | 保存当前输入为一个版本，从已有版本创建编辑副本，按指定版本重跑。每个账号只访问自己的方案和运行。 |
| 🎛️ 批量参数实验 | 选择储备倍数、手续费率或订单倍数，给出 2–8 个值。整批成功才写入数据库，结果页可对照首尾两组。 |
| 📈 结果分析 | 查看价格曲线、逐笔事件、手续费和参与者盈亏；导出 CSV、Excel，或用浏览器打印为 PDF。可从历史快照复用输入。 |

六个内置场景覆盖多交易者市场、外部市场套利、三交易者标准实验、深池流动性轮换、低流动性压力测试和多交易者波动市场。模板和示例行情随仓库提供。[场景模板](configs/) · [行情 CSV](data/)

### 🧭 一次实验经过哪些模块

```mermaid
flowchart TD
    UI["浏览器 · Vue 工作台"] -->|提交实验| API["HTTP 入口 · Flask / Waitress"]
    API --> APP["应用层 · 校验与编排"]
    APP --> SIM["仿真与 AMM · 执行事件"]
    SIM --> MET["分析层 · 汇总指标"]
    MET -->|返回逐笔结果| API
    API -->|保存运行快照| STORE["数据层 · SQLAlchemy"]
    STORE --> DB[("PostgreSQL")]
```

| 目录或入口 | 职责 |
| --- | --- |
| [frontend/src/](frontend/src/) | Vue 工作台、设计与分析组件、图表和登录交互。Vite 构建的页面由 Flask 与 API 同源提供。 |
| [src/api.py](src/api.py) · [src/store.py](src/store.py) | 请求、会话、所有权检查和事务；通过 SQLAlchemy 连接 PostgreSQL。 |
| [src/application/](src/application/) | 读取场景、校验输入、分配初始 LP、转换行情、执行实验、生成快照及 Excel。 |
| [src/domain/](src/domain/) · [src/amm/](src/amm/) | 池、用户、定价、双向兑换、增减流动性与套利执行。 |
| [src/simulator/](src/simulator/) · [src/analytics/](src/analytics/) | 按事件顺序推进池状态，从逐笔记录计算滑点、池深、LP 收益和无常损失等指标。 |
| [tests/](tests/) · [tools/](tools/) | 模型和 API 回归测试、数据库初始化与连通检查、Chrome 端到端验收。 |

### 🗂️ 方案与运行如何关联

```mermaid
flowchart TD
    EDIT["编辑实验输入"] -->|保存版本| PLAN["保存方案版本"]
    EDIT --> RUN["执行实验"]
    PLAN -->|按版本运行| RUN
    RUN --> VIEW["查看运行快照"]
    VIEW -->|复用输入| EDIT
```

数据库中，`plans` 保存输入及父版本，`runs` 保存执行时的输入、模型版本和结果快照。重新打开历史运行可以查看当时的结果；要比较不同模型版本，可复用同一输入重新运行。

### 📊 如何读懂结果

- **兑换与手续费。** 对储备为 X、Y 的池，输入 q 个 X，设 γ = 1 − 手续费率，则输出 Y 的数量为 `Y × γq / (X + γq)`。手续费留在池内。固定订单下增加池深，通常会让成交均价更接近交易前的池价。
- **流动性与盈亏。** 初始 LP 份额为 `√(X × Y)`，后续按储备比例增减流动性。滑点包含手续费，参与者总盈亏按期末池价折算，无常损失采用初末池价的理论基准。
- **套利与时间。** 套利模型 v2 使用固定外部报价求毛利最优交易量，再应用单笔上限。事件默认按序号计时；年化指标需要明确的时间单位、有效时长和符合条件的持仓。外部订单簿、链上费用及网络延迟均在此模型之外。

## 二、使用、部署与维护

### 在网页上完成第一次实验

1. 打开演示地址或自行部署的站点，注册网站账号。在「实验设计」选择「多交易者市场」，保留默认交易序列。
2. 保存方案版本，打开「批量参数实验」，选择储备倍数，输入 `1, 2` 并运行。除了池深，两组实验的输入条件相同。
3. 在「结果分析」对比同一笔交易的输出量和滑点，再下载 Excel 或 CSV。刷新页面后，可从方案库和运行历史找回记录。
4. 要试行情回测，可在「事件」导入含 `timestamp,price_y_per_x` 两列的 CSV（2–500 条价格记录）。相邻报价变动达到设定阈值时生成兑换订单，替换当前事件序列。[可直接导入的示例](data/volatile_market.csv)

### 准备源码、数据库和前端

```sh
git clone https://github.com/GXW5165/Amm-Studio.git
cd Amm-Studio
```

使用已验证的 Python 3.12（Ubuntu 22.04 部署也用过 Python 3.10）、PostgreSQL 和 Node.js 24.12+ 的 24.x 版本。Node.js 用于开发与构建；发布包带有构建产物时，运行服务器只需 Python 和数据库。

**数据库。** 在项目根目录执行下列命令，用管理员身份连接数据库；Ubuntu 使用系统账号认证时可运行 `sudo -u postgres psql -d postgres < tools/setup_postgres.sql`。脚本在首次创建应用角色时提示设置密码，并创建由 `amm_app` 拥有的 `amm_lab`。已有角色和库会复用，应确保应用角色有建表和读写权限。网站用户通过网页自行注册。

```sh
psql -U postgres -d postgres -f tools/setup_postgres.sql
```

**前端。** 仓库不包含 `frontend/dist/`，部署前必须执行 `npm --prefix frontend run build`。在项目根目录构建，Windows PowerShell 可将 `npm` 写为 `npm.cmd`。构建完成后应有 `frontend/dist/index.html`。

```sh
npm --prefix frontend ci
npm --prefix frontend run build
```

**参与者盈亏口径。** `total_pnl_in_y` 用期末价格比较钱包与 LP 仓位的合计价值。`position_pnl_in_y` 是 LP 仓位变动扣除手续费和带符号无常损失后的余额，含增减仓本金。模型 v3 的 `il_loss_in_y` 用负数表示损失，以初始 LP 对应两种代币在期末的持币价值为基准；中途增减仓未逐笔计算无常损失。历史 v2 快照曾采用过两种符号口径，跨版本对比该字段时请复用原方案重跑。

### Windows 开发与启动

首次使用时在 PowerShell 建立 Python 环境，并把数据库密码保存到当前 Windows 用户的凭据文件。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$dir = Join-Path $env:LOCALAPPDATA 'AmmLab'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Get-Credential -UserName amm_app -Message 'PostgreSQL password' |
    Export-Clixml -LiteralPath (Join-Path $dir 'amm_app.xml')
.\运行实验台.cmd
```

在浏览器打开 <http://127.0.0.1:8765/>，按 Ctrl+C 停止服务。此后可双击启动器。修改 Vue 时另开终端运行 `npm.cmd --prefix frontend run dev`；开发站点默认使用 5173 端口，API 代理至 8765。

Linux/macOS 本地启动时，设置 `PGPASSWORD` 或 `AMM_DATABASE_URL` 并运行 `sh start-lab.sh`。

### Linux 云服务器与 HTTPS

以下为单台 Ubuntu 主机的部署示例。将 `start-lab.sh`、`src/`、`configs/`、`requirements.txt` 和构建后的 `frontend/dist/` 放在 `/opt/amm-studio/` 下，保持目录结构。先完成数据库初始化，在服务器上创建虚拟环境并安装运行依赖。

```sh
cd /opt/amm-studio
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

**① 后台服务。** 创建无登录权限的系统用户 `amm-studio`，赋予其读取发布目录和执行解释器的权限。在仅 root 可读的 `/etc/amm-studio.env`（权限 600）中设置 `PGPASSWORD` 为应用角色密码，并设置 `AMM_HTTPS=1`。使用同机 Caddy 时，在此文件中另起一行写入 `AMM_TRUST_PROXY=1`。直连部署保持默认关闭。将下列内容保存为 `/etc/systemd/system/amm-studio.service`。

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

**② 域名与入口。** 为自己的子域名创建指向服务器公网 IPv4 的 DNS A 记录，放行公网 TCP 80/443。Waitress 与同机 PostgreSQL 保持内部访问。安装并启动 Caddy 后，把下面的站点块加入 `/etc/caddy/Caddyfile`，将示例域名换成自己的域名。Caddy 负责证书与 HTTPS，页面和 API 共用入口。

```caddyfile
amm.example.com {
    reverse_proxy 127.0.0.1:8765
}
```

```sh
sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl reload caddy
curl -fsS https://amm.example.com/api/health
```

### 配置、验收与维护

[配置示例](.env.example)列出常用变量。应用读取进程环境，部署时通过服务管理器注入。

| 变量 | 作用 |
| --- | --- |
| `AMM_DATABASE_URL` | 自定义 SQLAlchemy 连接地址，驱动为 `postgresql+psycopg`。默认连接本机 `amm_lab`。 |
| `PGPASSWORD`、`PGPORT` | 默认连接使用 `amm_app`、端口 5432。Windows 启动器也可读取上述 DPAPI 凭据。 |
| `AMM_HOST`、`AMM_PORT`、`AMM_THREADS` | Windows 和 Linux/macOS 启动脚本均默认取 `127.0.0.1`、`8765`、`4`。直接运行 Waitress 时用命令行指定。 |
| `AMM_TRUST_PROXY` | 默认关闭。设为 `1` 后，启动脚本接受来自 127.0.0.1 的一层代理传递的客户端 IP。 |
| `AMM_HTTPS` | HTTPS 部署设为 `1`，使会话 Cookie 带 Secure 属性。 |

| 验收项 | 成功的表现 |
| --- | --- |
| 服务与数据库 | `GET /api/health` 返回 HTTP 200，`status`、`database` 均为 `ok`。503 时核对数据库服务、凭据和端口。 |
| 静态页面与业务数据 | 首页加载，`GET /api/scenes` 返回六个模板。用测试账号保存方案、运行并导出，重新登录后可查到记录。 |
| 自动化测试 | 在项目虚拟环境执行 `python -m pytest -q`；API 测试默认使用临时 SQLite。设置 `AMM_TEST_DATABASE_URL` 后还会测试 PostgreSQL，测试账号需能在测试库中创建临时 schema。前端单测运行 `npm --prefix frontend test`。安装开发依赖和 Chrome 后，可设置 `AMM_QA_URL` 指向独立测试服务，执行 `python tools/check_studio_ui.py`，覆盖注册、版本、导出和手机宽度布局。该脚本会写入测试数据。 |

- **服务管理** · 用 `sudo systemctl status amm-studio` 查看状态，`sudo journalctl -u amm-studio -n 100` 查看日志。更新发布包后重启服务，再验证 HTTPS 首页及健康接口。
- **备份与升级** · 用 `pg_dump -Fc` 备份 PostgreSQL，使用 `pg_restore` 在独立空库中演练恢复，再核对历史运行。应用首次处理业务请求时创建缺少的表；已有表的结构变更需另行迁移。升级时保留配套的前后端版本。
- **容量与限流** · 单进程内每分钟允许每个 IP 尝试认证 30 次，同一 IP 对同一账号最多 8 次。经上述 Caddy 配置访问时按客户端 IP 计数，共用 NAT 出口的用户仍共享该 IP 的配额。扩大开放范围前，应按实际并发验证线程数、数据库连接预算和历史快照的磁盘增长。
