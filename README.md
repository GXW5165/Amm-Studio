# AMM Studio

AMM Studio 是一套独立的恒定乘积 AMM 仿真实验台。Vue 负责实验设计与结果展示，Flask 调用 Python 仿真引擎，PostgreSQL 保存账户、方案版本和运行快照。

| 位置 | 职责 |
| --- | --- |
| `frontend/` | Vue 工作台及构建配置 |
| `src/api.py`、`src/store.py` | HTTP 入口、身份与事务管理、数据库表和连接池 |
| `src/application/` | 场景配置与校验、初始 LP 分配、CSV 行情转换、实验执行与结果快照（experiment.py）、Excel 导出（excel.py） |
| `src/domain/`、`src/amm/`、`src/simulator/`、`src/analytics/` | 领域对象、定价与流动性、事件执行、指标汇总 |
| `configs/`、`data/` | 六个可运行的场景模板、行情样例及本地输出 |
| `tests/`、`tools/` | 自动化测试、浏览器验收与数据库初始化工具 |

打开 http://127.0.0.1:8765 使用实验台。关闭后，在开发目录双击「运行实验台.cmd」重新启动。服务使用当前 Windows 账号在本地保存的 DPAPI 凭据访问 PostgreSQL。

## 完成一次对照实验

1. 注册网站账号。数据库角色 `amm_app` 供后端连接使用。
2. 在「设计」选择多交易者市场，检查储备、手续费、参与者余额和事件序列。
3. 保存方案版本。在「方案库」打开编辑副本，可保留原版并保存后续版本。
4. 在「批量参数实验」选储备倍数，输入 1, 2 后运行。系统保存两次运行，展示首尾结果对照。任一组失败会回滚整批记录。
5. 在「结果分析」查看价格、收益和事件，可下载 CSV、Excel 或将页面打印为 PDF。复用参数会把保存的输入快照带回设计页。
6. 在「事件」导入历史价格 CSV 可生成回测交易。格式为 timestamp,price_y_per_x，按相邻价格变化生成兑换事件，最多 500 条价格。示例在 data/ 下。

## 本机开发

环境为 Python 3.12、Node 24、Vue 3、Flask、PostgreSQL 18。业务数据存放在数据库 amm_lab，默认地址 127.0.0.1:5432。users 和 sessions 管理身份，plans 保存不可变版本及来源，runs 保存输入与结果快照。首次访问业务 API 时使用 SQLAlchemy 创建缺少的表。

在开发目录首次配置时创建 Python 3.12 虚拟环境（已有 .venv 可跳过第一行），再安装开发依赖、构建并测试。部署运行依赖单独列在 requirements.txt。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m pytest -q
```

当前回归套件包含 83 项测试，覆盖六个场景模板、仿真内核、指标计算与 Web API。

双击启动脚本后，Flask 和 Waitress 在 8765 同时提供 Vue 构建产物和 JSON API。修改 Vue 时另开终端执行 `npm.cmd --prefix frontend run dev`，开发地址为 http://127.0.0.1:5173 ，/api 代理到 8765。

重建数据库环境时，使用 PostgreSQL 的 SQL Shell 以管理员账号执行 tools/setup_postgres.sql，然后通过项目解释器运行 tools/check_postgres.py 检查账号和数据库。启动服务支持通过 AMM_DATABASE_URL 指定 SQLAlchemy 的 postgresql+psycopg 连接地址，或用 PGPASSWORD 配合默认本地连接。当前 Windows 配置使用 %LOCALAPPDATA%\AmmLab\amm_app.xml。请使用 PostgreSQL 自带的 pg_dump/pg_restore 备份、恢复业务数据。

## 模型与指标口径

- 兑换按恒定乘积计算。对输入量 q，先求有效输入 γq，其中 γ 为 1 减手续费率。输出量为对侧储备乘以 γq / (输入侧储备 + γq)。手续费进入池内，含手续费的兑换后储备乘积通常增加。
- 初始 LP 份额按 sqrt(X × Y) 铸造。已有池子按储备比例接收实际用量，退出按持有份额比例赎回。流动性变化会改变储备乘积，因此跨全部事件观察乘积时要结合事件类型。
- 设池内现货价 p、外部价 m。费后无套利区间为 γp ≤ m ≤ p/γ。模型版本 2 按固定外部价格求毛利最大化的输入，再应用单笔上限。逐笔套利毛利以 Y 计，外部市场按给定报价折算。模型假设外部价格固定，省略外部成交成本、网络费用和延迟。
- 网页事件时间默认按事件序号处理。输入实际时间时需明确选择小时、天或秒。年化仅在可识别时长、仓位没有注资或撤资且数值可表示时计算。
- 行情 CSV 根据相邻价格的变动方向和幅度生成兑换订单。阈值和单笔限额可调。这个流程用于观察市场冲击假设下的池价和滑点，未模拟外部订单簿、真实成交或策略资金约束之外的市场摩擦。
- 滑点为成交均价相对成交前现货价的偏离，含手续费。手续费统一按事件时的池价折算为 Y，参与者总盈亏按期末池价计。无常损失为池初末价的理论基准，参与者手续费估计已体现在池内资产价值中。期末 2% 滑点容量按 X、Y 两个方向分别报告。
- 历史运行按当时版本保留。跨版本比较前可以复用旧输入并在当前版本重新运行。

## 服务部署与运行检查

先安装依赖并构建前端，再运行 `start-lab.ps1`。脚本从当前进程环境读取配置；`.env.example` 是配置示例，脚本不会自动加载它。可在部署服务的环境中设置，或在启动前使用 PowerShell 的 `$env:AMM_PORT = '8766'` 形式设置。

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| AMM_DATABASE_URL | 空 | SQLAlchemy 连接地址，PostgreSQL 使用 postgresql+psycopg 驱动。留空时使用本机 amm_lab；脚本优先使用现有 PGPASSWORD，其次读取当前 Windows 用户的 DPAPI 凭据。 |
| AMM_HOST | 127.0.0.1 | Waitress 监听地址。反向代理与应用在同机时可保留默认值。 |
| AMM_PORT | 8765 | Waitress 监听端口。 |
| AMM_THREADS | 4 | Waitress 工作线程数。每个进程使用独立数据库连接池，调整并发时须计入 PostgreSQL 连接预算。 |
| AMM_HTTPS | 0 | 反向代理提供 HTTPS 时设为 1，使会话 Cookie 带 Secure 属性；浏览器应通过 HTTPS 访问代理。 |

反向代理将页面、静态资源及 API 转发至 Waitress。应用只使用可信的连接对端地址进行 IP 限流；普通代理配置下，多名用户可能共享代理 IP 的配额。认证窗口为 60 秒，每个账户最多 8 次、每个对端 IP 最多 30 次有效格式的登录或注册尝试，超限响应带 Retry-After。限流状态由单个进程的线程共享，重启会清空。多实例部署需要在可信入口配置共享限流。

服务可以在数据库暂时离线时启动。首次访问业务 API 时检查表结构；建表失败后，下次业务请求会重试。启动后可请求 `GET /api/health`：执行 SELECT 1 成功返回 200 和 `{"status":"ok","database":"ok"}`，连接或查询失败返回 503 和 `{"status":"degraded","database":"error"}`。此检查仅表示服务和数据库连通。PostgreSQL 每进程常驻池上限 5，额外连接上限 5，获取连接最多等待 10 秒，连接使用 1800 秒后在下次取用时回收。运行日志包含请求方法、路由模板、状态、耗时及服务端异常的堆栈位置。

上线前请在目标环境验证 HTTPS 会话、本机凭据的服务账户权限、数据库备份恢复与实际并发量。依赖或模型升级前保留历史输入和结果快照。跨目录运行 UI 检查可调用 `tools/check_studio_ui.py`，其 Playwright 环境需可启动 Chrome；用 AMM_QA_URL 指向测试服务，脚本会创建账号和实验数据。AMM_QA_OUTPUT 可覆盖截图目录。
