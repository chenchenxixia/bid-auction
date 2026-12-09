# 销售竞拍报价系统（Bid Auction）

一个轻量级、可私有化部署的**销售报价 / 竞拍系统**，面向企业内部物资、副产品、废旧物资等销售场景。管理员发布报价单，受邀客户使用临时账号在限定时间内报价；竞拍模式下可实时加价，系统按结束时最高价自动中标。

后端 Flask + SQLite，前端原生 HTML/CSS/JavaScript，无前端构建步骤；实时更新使用 WebSocket，加价即推送，零轮询。单容器即可运行，适合内网或小规模生产环境。

![管理员报价单列表](docs/screenshots/admin-orders.png)

## 功能特性

- **两种报价模式**
  - 一口价：客户在截止前提交/修改报价，管理员手动标记中标。
  - 竞拍：设置起拍价，客户按 **+1 / +3 / +5 / +10** 元加价；结束时按最高价自动中标。
- **实时竞拍**
  - WebSocket 广播最高价与完整报价表，客户和管理员页面实时刷新。
  - 毫秒级倒计时；持有标记（已持有 / 未持有）实时切换。
  - 并发加价使用 SQLite 写锁串行化，避免同一价格并列。
- **客户与临时账号**
  - 客户主数据管理（编号 / 名称 / 备注 / 启停 / 删除），编号 `KH + 8 位流水`，删除后不复用。
  - 新建报价单时按客户主数据批量生成临时账号 `KF + 6 位数字`。
  - 临时账号可单独停用/启用；支持一键复制“客商名称 + 账号 + 密码”，方便线下分发。
- **权限与审计**
  - 总管理员 / 子管理员 / 客户三角色。
  - 报价单归属创建者；创建者可授权其他子管理员只读查看；总管理员可修改归属。
  - 全部登录、报价、管理操作写入操作日志；子管理员仅能查看自己的日志。
  - 账号停用或删除后，已登录会话立即失效。
- **报表与导出**
  - 按编号、日期、物料、客户组合查询。
  - 历史报价与中标结果查询。
  - CSV 导出（前端生成）。
- **响应式界面**
  - 桌面端表格视图，移动端自动切换卡片视图；适配手机浏览器。

更多截图：

| 管理员 · 竞拍详情 | 客户 · 手机端竞拍 |
|---|---|
| ![管理员详情](docs/screenshots/admin-detail.png) | ![客户竞拍](docs/screenshots/customer-auction.png) |

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.10+、Flask 3、flask-sock |
| 数据库 | SQLite（WAL 模式） |
| 实时通信 | WebSocket（进程内连接表广播） |
| 前端 | 原生 HTML / CSS / JavaScript，无构建依赖 |
| 部署 | Docker / Docker Compose，或直接 `python app.py` |

## 快速开始

### 方式一：Docker Compose（推荐）

已发布镜像：`chenchenxixi/bid-auction:latest`（[Docker Hub](https://hub.docker.com/r/chenchenxixi/bid-auction)）。不想本地构建可以直接拉取：

```bash
docker pull chenchenxixi/bid-auction:latest

docker run -d --name bid-auction --restart unless-stopped \
  -p 5091:5091 \
  -e SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')" \
  -e ADMIN_PASSWORD="your-strong-password" \
  -v "$PWD/data:/app/data" \
  chenchenxixi/bid-auction:latest
```

或者用 Compose 本地构建：

```bash
git clone https://github.com/chenchenxixia/bid-auction.git
cd bid-auction

cp .env.example .env
# 编辑 .env：至少修改 SECRET_KEY；ADMIN_PASSWORD 可留空自动生成

docker compose up -d --build
docker compose logs -f bid-auction
```

- 首次启动若未设置 `ADMIN_PASSWORD`，日志中会打印随机生成的管理员密码。
- 默认访问地址：<http://localhost:5091>
- 数据保存在宿主机 `./data/bid_auction.db`。
- 容器以非 root 用户 `appuser`（uid `10001`）运行；入口脚本会自动修正 `data/` 的属主。若使用外部目录挂载，请确保该目录可被 uid `10001` 写入。

### 方式二：本地运行

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export ADMIN_PASSWORD="your-strong-password"

python app.py
```

访问 <http://127.0.0.1:5091>。

### 生成演示数据

启动后执行：

```bash
BASE_URL=http://127.0.0.1:5091 ADMIN_PASSWORD=your-strong-password \
    python scripts/seed_demo.py
```

脚本会创建 3 家演示客户、竞拍单、一口价单和若干报价，并在终端打印客户临时账号。

## 配置项

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `SECRET_KEY` | 随机生成 | Flask 会话签名密钥。生产环境必须固定设置，否则重启后登录失效。 |
| `ADMIN_PASSWORD` | 随机生成 | 仅首次初始化数据库时创建 `admin` 账号使用；之后修改请走页面“修改密码”。 |
| `PORT` | `5091` | 监听端口。 |
| `BID_AUCTION_DATA_DIR` | `./data` | 数据目录。 |
| `BID_AUCTION_DB_PATH` | `<DATA_DIR>/bid_auction.db` | SQLite 文件路径，优先级高于数据目录。 |
| `SESSION_COOKIE_SECURE` | `0` | HTTPS 部署时设为 `1`。 |
| `TRUST_PROXY` | `0` | 部署在可信反向代理后设为 `1`，才会信任 `X-Forwarded-For`（用于日志与登录限流）。 |
| `ALLOWED_WS_ORIGINS` | 空 | WebSocket 允许的来源，多个用逗号分隔；留空时校验同源 `Host`。 |

## 使用流程

1. 管理员登录，进入 **客户管理**，维护客户主数据。
2. 进入 **竞拍报价管理** → **新建报价单**：
   - 填写物料、规格、数量、备注；
   - 选择一口价或竞拍模式（竞拍需填起拍价）；
   - 设置报价开始/截止时间；
   - 选择参与客户，系统自动生成临时账号。
3. 在报价单详情页复制临时账号，线下分发给客户。
4. 客户登录后：
   - 一口价：输入价格提交，截止前可修改；
   - 竞拍：点击 `+1 / +3 / +5 / +10` 加价，页面实时显示最高价与倒计时。
5. 截止后：
   - 竞拍单自动按最高价中标；
   - 一口价单由管理员在详情页手动标记中标。
6. 在 **报表查询** 中按条件查询历史报价，或导出 CSV。

## 竞拍规则

- 起拍价必须大于 0。
- 每次加价幅度只允许 `1`、`3`、`5`、`10` 元；其他值由服务端拒绝。
- 加价基准是当前最高价；客户可无限次加价。
- 截止时间由服务端判断，前端时间不可信。
- 到达截止时间后，状态自动变为“已结束”，最高价报价自动成为中标报价。
- 竞拍单不支持手动设置中标；一口价单仍保留手动中标。
- 客户只能看到最高价和自己的出价，不会看到其他客户名称或报价。

## 权限模型

| 操作 | 总管理员 | 子管理员 | 客户 |
|---|---|---|---|
| 新建报价单 | ✅ | ✅ | ❌ |
| 查看报价单 | 全部 | 自己创建 + 被授权 | 仅本单 |
| 修改/删除/停用/中标/授权 | 全部 | 仅自己创建 | ❌ |
| 修改归属者 | ✅ | ❌ | ❌ |
| 客户主数据 | ✅ | ✅ | ❌ |
| 子管理员管理 | ✅ | ❌ | ❌ |
| 操作日志 | 全部 | 仅本人 | ❌ |
| 提交/修改报价、竞拍加价 | ❌ | ❌ | ✅ |

## 目录结构

```
.
├── app.py                 # Flask 入口
├── auth.py                # 登录、会话、权限装饰器、操作日志
├── api_admin.py           # 报价单 / 客户主数据接口
├── api_admin2.py          # 报表 / 日志 / 子管理员接口
├── api_customer.py        # 客户报价 / 竞拍加价接口
├── logic.py               # 状态刷新、编号生成、临时账号
├── db.py                  # SQLite 建表、迁移、初始化
├── ws.py                  # WebSocket 连接管理与广播
├── static/                # 原生前端
├── tests/                 # pytest 测试
├── scripts/seed_demo.py   # 演示数据
├── Dockerfile
└── docker-compose.yml
```

## API 与 WebSocket

所有接口均为 JSON，使用 Cookie Session 认证。主要端点：

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/login` | 登录（管理员或客户） |
| `GET` | `/api/me` | 当前登录人 |
| `POST` | `/api/change-password` | 管理员修改密码 |
| `GET/POST` | `/api/admin/orders` | 报价单列表 / 新建 |
| `GET/PUT/DELETE` | `/api/admin/orders/<id>` | 详情 / 修改 / 删除 |
| `POST` | `/api/admin/orders/<id>/status` | 停用 / 启用 |
| `POST` | `/api/admin/orders/<id>/winner` | 标记中标（一口价） |
| `POST` | `/api/admin/orders/<id>/authorize` | 授权子管理员查看 |
| `GET/POST` | `/api/admin/clients` | 客户主数据 |
| `GET` | `/api/admin/report` | 报表查询 |
| `GET` | `/api/admin/logs` | 操作日志 |
| `GET` | `/api/order` | 客户查看本单 |
| `POST` | `/api/order/bid` | 一口价报价 |
| `POST` | `/api/order/auction-bid` | 竞拍加价（`{"delta": 5}`） |

WebSocket：

- 客户：`/ws/order`，收到 `{"top": 114, "my_price": 111}` 及后续 `{"top": ...}`。
- 管理员：`/ws/admin/order/<order_id>`，收到 `{"top", "bids", "min_bid_id", "max_bid_id", "winner_bid_id"}` 完整快照，用于实时重绘报价表。

## 部署建议

### 反向代理

建议放在 Nginx / Caddy / 宝塔等反向代理后，并启用 HTTPS。Nginx 需要为 WebSocket 增加 Upgrade 头：

```nginx
location / {
    proxy_pass http://127.0.0.1:5091;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
}
```

HTTPS 部署时设置 `SESSION_COOKIE_SECURE=1`。

### 单进程约束

WebSocket 广播使用**进程内连接表**，因此必须单进程运行：

- 不要使用 `gunicorn -w 4` 或多副本容器；
- Docker 镜像使用 `gunicorn -k gevent -w 1`，单进程即可支撑 WebSocket 广播；
- 直接执行 `python app.py` 时用的是 Flask 内置服务器，仅建议本地开发/内网小规模使用；
- 如果未来需要多 worker / 多实例，请把 `ws.py` 的广播改为 Redis pub/sub。

### 数据备份

数据只有一个 SQLite 文件：

```bash
sqlite3 data/bid_auction.db ".backup 'backup-$(date +%F).db'"
```

WAL 模式下请使用 `.backup` 或先停容器再复制，避免只拷贝主文件导致数据不完整。

## 安全说明

- **务必修改初始管理员密码**，并为生产环境设置固定 `SECRET_KEY`。
- 临时账号密码以明文保存在 `customers.password_plain`，这是为了支持管理员“信息复制”并线下分发；请限制数据库文件访问权限，并定期清理历史数据。
- 内置基础登录限流：同一 IP + 账号 10 分钟内失败 5 次，锁定 5 分钟；仍建议配合网关/WAF 做更细的访问控制。
- 未内置双因素认证与密码复杂度策略；建议部署在内网或 VPN 后，或在前置网关注入访问控制。
- 所有修改类请求依赖 Cookie Session + `SameSite=Lax` 防护 CSRF；如需跨域部署，请自行增加 CSRF Token 与严格的 CORS 白名单。
- WebSocket 默认校验 `Origin` 与 `Host` 同源；特殊反代场景可用 `ALLOWED_WS_ORIGINS` 显式放行。
- 生产环境请勿使用 Flask 开发服务器直接暴露公网；Docker 镜像已改用 gunicorn + gevent，仍建议放在反向代理之后并限制访问来源。

安全问题请参见 [SECURITY.md](SECURITY.md)。

## 测试

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

测试使用独立的临时数据库，不会影响 `data/` 下的业务数据。

## 路线图

- [ ] 首次登录强制修改密码
- [ ] 操作日志导出
- [ ] WebSocket 跨进程广播（Redis pub/sub）
- [ ] 报价单模板与复制
- [ ] 更细粒度的角色权限
- [ ] ARM64 镜像

## License

[MIT](LICENSE)
