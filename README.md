# 27Nuts 管理后台

Next.js 管理后台、原生微信 TypeScript 小程序、FastAPI API 和 MySQL，前后端独立部署。

## 启动

1. 复制 `.env.example` 为 `.env`，设置数据库密码、管理员密码（1至256位）和 JWT 密钥（至少32位）。数据库密码建议采用字母和数字，特殊字符需对 DATABASE_URL 做 URL 编码。
2. 执行 `docker compose up --build -d`。
3. 打开 http://localhost:3000，使用环境变量配置的管理员登录。API 文档：http://localhost:8000/docs。

MySQL 使用持久化卷。不要执行 `docker compose down -v`，它会删除数据库。
生产环境应设置实际 API 域名及 CORS_ORIGINS，以 HTTPS 反向代理暴露前后端；修改 NEXT_PUBLIC_API_URL 后重建前端。

## 已实现

- 管理员登录、8小时令牌、受保护的管理 API。
- 运营统计、玩家创建与搜索、玩家详情及积分流水。
- 常规赛和 GTO 赛事记分，事务发放积分和奖励，提交幂等。
- 手动调分（原因必填）、月榜与总榜、按月份保存积分。
- 奖励列表、补发、撤销、按码查询、原子核销，多份门票独立核销。
- 小程序月榜与个人月积分按北京时间自动切月；后台可切换查询月份，历史积分不删除。
- 响应式中文界面、Docker Compose 部署。

## 业务约定

后台“奖品设置”管理奖品目录、启用状态、各名次发放奖品与份数（0–20）、可发放库存。新部署沿用原奖品规则，默认不限库存；实际库存由门店录入。GTO冠军使用门票奖励方案，记分页面显示实际奖品与份数。手动补发可选择1–20份，每份独立生成核销码。

有限库存于发放时预占，核销不再次扣减；未使用奖励撤销时退回预占库存。库存不足时比赛结果、积分、奖励和场次状态一起回滚。旧奖励没有预占库存标记，撤销不会凭空增加库存。设置保存携带库存版本，发放或其他管理员修改后旧页面不能覆盖新库存，需刷新再调整。库存模式变化、补货调整、奖品发放及撤销退回记录在库存流水中。奖品行支持删除并填写原因：仍在比赛发奖规则中使用的奖品，须先替换或将发放数量设为0并保存；删除后从发放与兑换列表移除，历史奖励和库存流水保留，已发奖励仍可核销或撤销退库，旧页面不能恢复已删除奖品。新增未保存奖品可以直接在草稿中移除。升级需执行迁移 e85cb03f721a。修改名称和发放规则不改变已发奖励的记录。

月积分归属比赛日期；手动调整时指定月份。前三名不能重复，27收池可与前三名重合。V1奖励永久有效，管理员可撤销未核销奖励。核销码为10位随机十六进制字符串，保持全库唯一。榜单包括零分与负分玩家。月榜同分按最后正向获分时间升序，时间相同时按积分流水顺序；总榜同分按玩家编号。扣分不更新最后获分时间。

后台可以先创建线下玩家；小程序通过微信登录创建独立档案，不按昵称或公开会员号自动合并线下档案。线下旧档案绑定尚未实现。赛事暂不直接编辑，修正积分用反向流水、修正未使用奖励用撤销及补发，并填写原因。已核销记录不能删除。

## 微信小程序

### 小程序店员扫码核销

用户在“奖励 → 门票详情”出示二维码。店员从“我的 → 门店管理”进入，使用已有管理后台账号登录，点击“扫码门票”，核对玩家昵称、会员 ID、门票名称和状态后点击“确认核销此门票”。扫码仅查询，不自动核销；已核销或撤销的门票不能再次使用。每次只核销扫码对应的一张门票，操作管理员和时间沿用后台记录。

后台“玩家管理 → 玩家详情 → 微信管理员权限”可将已微信登录的会员设为管理员，也可取消权限。请按会员 ID 核对身份。授权需二次确认，拥有完整后台管理权限；并非仅能核销的角色。授权后，会员用原微信身份进入“门店管理”即自动通过权限校验，无需输入后台密码。撤销后，每次请求都会重新核验绑定关系，原微信凭证不能继续执行管理操作，普通会员登录仍保留。权限变更保存最近操作人及时间，历史核销操作对应的管理员记录继续保留。线下玩家未绑定微信时不能授权。

仍支持使用后台账号密码登录扫码，凭证独立保存，不覆盖微信会员登录；失效时会尝试当前微信身份。管理员内部权限相同，普通微信会员不能查询他人的门票或提交核销。

后端新增 `qrcode==8.2` 依赖，更新时安装 `backend/requirements-all.txt` 并重启 API，重新上传小程序；首次升级微信管理员授权功能必须先在 backend 目录运行 `python -m alembic upgrade head`，最新迁移为 `f96dc14a832b`，然后重启 API、重建 Web 管理后台并重新上传小程序。二维码在服务器生成矩阵，由小程序本地绘制，不向第三方发送核销码。扫码使用微信原生 `wx.scanCode`，必须在真机验证摄像头授权、实际二维码识别和核销结果。自动检查：`npm run typecheck:mini`、`node --test scripts/test-staff.cjs`、后端 `pytest`。

### 名次奖励与到店核销

门票与比赛名次绑定，管理员录入冠军、亚军、季军和选填的27收池后，积分与对应奖励在同一事务内直接发放到玩家账号，玩家在“奖励”中查看并出示二维码核销。积分用于月赛榜和总榜排名。小程序“我的 → 门店管理 → 赛事记分”使用管理后台账号登录，支持搜索昵称或会员 ID、已有进行中场次和独立赛事录入；重复提交不重复发奖。

默认规则：常规赛冠亚季军分别加5/3/1分，冠军和亚军各发常规赛门票1张，季军发常规赛五折票1张；27收池不加分，发常规赛五折票1张。GTO冠亚季军分别加10/6/2分，冠军发GTO门票1张，亚军发GTO门票1张、季军发GTO五折票1张；27收池不加分，发GTO五折票1张。后台“奖品设置”维护各名次的奖品、数量和库存。

积分兑换页面、入口及后台兑换价格设置已移除，旧版小程序调用 GET/POST `/mini/exchange` 返回410停用提示，不能扣分或发票。历史兑换流水和已发门票保留，未使用的历史门票仍可核销或由管理员撤销，撤销时沿用原退款及退库存逻辑。

后台“到店核销”支持搜索昵称或会员 ID，选择玩家、勾选待使用奖励、在页面弹窗内确认。每次最多100份，全部核验归属和状态后一起提交；其中任意一份无效则整批不核销。操作人和核销时间仍完整保存，核销不会再次扣库存或积分。

此次移除无需新数据库迁移；保留既有历史表和迁移。更新后端、重建管理后台并重新上传发布小程序后生效。后端测试覆盖停用兑换接口、各名次自动发奖、重试幂等、历史票退款及批量核销。

### 比赛场次与参赛名单

管理后台“比赛场次”创建场次（名称、常规赛/GTO、北京时间、人数上限3–500人），支持按日期查看。可提前创建未来场次，小程序只展示北京时间当天的场次，用户登录后加入或退出。重复加入不占额外名额，退出释放名额，满员时禁止新报名。

店员根据用户出示的会员 ID 在名单中确认到场，点击“开始比赛”关闭报名和退出；已报名玩家仍可由管理员确认到场。结果只能从本场已到场名单选择，至少三位不同玩家获得前三名；27收池可与前三名重合。比赛类型和积分日期由场次确定。成功提交后，记分、奖励和场次结束在同一事务保存；重复提交不重复发放。场次可在报名中或进行中取消，取消后不能恢复，历史报名记录保留。已结束场次不能取消或重新记分。

原“赛事记分”保留为独立手动记分入口，供历史或未创建场次的比赛使用。已创建场次的比赛应从“比赛场次”提交结果，避免另外录入一笔独立赛事。

微信开发者工具导入项目根目录，使用 project.config.json 中的 AppID。页面包括首页、当日比赛、月榜/总榜、奖励中心、我的、登录和奖励详情；后台积分与奖励直接同步，只有管理员可以核销奖励。

服务端 .env 配置 WECHAT_APP_ID 和 WECHAT_APP_SECRET，再重启 API（Docker 方式重建 API 容器）；AppSecret 只放服务端。未配置时登录返回明确提示，不使用模拟微信身份。miniprogram/services/api.ts 根据微信环境选择接口：开发版使用 http://127.0.0.1:8000，供电脑微信开发者工具测试；体验版和正式版使用 https://nuts.sidecraftlab.com/api。电脑本地测试需在开发者工具中勾选不校验合法域名及 HTTPS 证书。手机真机连接本地服务时需改为电脑局域网 IP 并开放相应端口，手机上的 localhost 无法访问电脑。发布环境须在微信平台配置 request、uploadFile、downloadFile 合法域名及隐私声明。

首次打开小程序进入会员注册页。用户阅读并同意说明后，通过微信 `chooseAvatar` 主动选择头像，通过 `input type="nickname"` 选择微信昵称或填写自定义昵称，再提交注册。不是静默读取微信资料。服务端校验微信身份后一并保存昵称、头像和同意时间，同一 OpenID 不会重复建档；已有会员可直接微信登录，历史会员缺少资料时补全。昵称和头像可在“我的”页修改，后台玩家列表和详情展示头像。

头像使用 `wx.uploadFile` 上传，限制5MB，支持 JPG/PNG/WebP，服务端重新编码为256像素 JPEG。上线时除 request、downloadFile 外还要配置 uploadFile 合法域名，并在微信后台填写实际用户隐私保护指引。页面中的说明不替代平台隐私配置。头像保存在 backend/uploads/avatars；Docker 使用 avatar-data 持久化卷，备份时同时保存数据库与头像卷。新增资料字段通过 Alembic 迁移保留原有会员、积分和奖励。

两张黑金原图由 API 的 /assets/mini/brand.png 和 /assets/mini/rewards.png 提供，避免放入小程序包。图1的固定卡片和图6的固定20行榜单作为设计参考，实际卡片与榜单由代码动态渲染。

执行 npm run typecheck:mini 验证 TypeScript（需要先安装 frontend 依赖）。服务端测试覆盖微信身份重复登录、管理员/玩家权限隔离、奖励归属和核销后隐藏核销码；测试替换微信换码服务，不能替代真实微信登录验收。发布前还须在微信开发者工具与真机验证页面、安全区、素材加载及真实登录。

## 本地开发与验证

本地环境使用 Node.js 22 和 Python 3.10+；Docker 已固定使用 Node.js 22、Python 3.12、MySQL 8.4。

后端：创建虚拟环境，`pip install -r backend/requirements-all.txt`；设置 DATABASE_URL、JWT_SECRET、ADMIN_PASSWORD 后，从 backend 先运行 `alembic upgrade head`，再运行 `uvicorn app.main:app --reload`。
前端：`cd frontend && npm ci && npm run dev`，NEXT_PUBLIC_API_URL 默认 http://localhost:8000。
测试：从 backend 执行 `.venv/bin/python -m pytest -q`。设置 TEST_DATABASE_URL 可在**专用测试 MySQL 数据库**执行同套测试（测试会删建表，禁止指向业务数据库）。
构建：`cd frontend && npm run typecheck && npm run build`。

Docker API 启动先执行 Alembic 数据库迁移，再初始化管理员；后续启动不覆盖密码。新增数据库结构须创建并审查迁移文件，禁止对存量数据盲目重建。上线前备份数据库，并确认所在环境的域名、HTTPS 与账号配置。

## 管理员维护

部署后新增管理员：`docker compose exec api python -m app.manage create-admin staff`。
重置密码：`docker compose exec api python -m app.manage reset-password admin`。
命令交互输入密码，不回显；重置后原有令牌失效。连续5次错误密码将锁定该账号15分钟。
所有赛事、积分流水与核销时间统一按 Asia/Shanghai 存储和展示。奖励撤销保留原始发放原因，另存撤销原因及操作人。

前端操作测试：`cd frontend && npm test`，覆盖登录失败、GTO赛事发放与单张奖励核销。组件测试使用模拟 API；后端业务测试独立连接 MySQL。

## 部署验证与备份

服务启动后，在仓库根目录执行 `backend/.venv/bin/python scripts/smoke.py`，验证通过 Next.js 代理的健康检查、权限及各管理接口（从本地 `.env` 读取账号，不输出密码或令牌）。
备份数据库：`docker compose exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysqldump -uroot --single-transaction nuts' > nuts-backup.sql`。备份文件应放在安全位置，升级前先完成备份。

小程序店员账号登录会在本机保存登录凭证，保持30天并记住账号，不保存密码；“切换店员账号”清除登录凭证。后台网页登录默认仍为8小时，管理员凭证版本失效后需重新登录。

小程序“门店管理 → 独立奖励 · 27收池 / 鱿鱼”独立录入玩家、日期和1–20次/个。27收池按常规赛或GTO的后台奖品规则发票，不加分；鱿鱼每个加1分，按所选日期计入月榜和总榜，不发票。请求幂等，网络失败后可确认原提交，不重复发放。首次部署须执行 `python -m alembic upgrade head`，新增独立奖励记录表（版本 `2c3d4e5f6071`）。

### 支付 Demo（本机模拟）

微信开发者工具导入项目根目录后，从“我的 → 支付 Demo · 免费体验”进入，也可添加编译模式直达 `pages/payment-demo/payment-demo`。无需登录或启动后端。沿用小程序黑金风格，支持赛事选择、自动选券、模拟微信支付、余额支付、充值赠送、门票二维码、账户流水及店员核销演示。

- 充值 500 元到账 600 元；充值 1,000 元到账 1,300 元。
- 常规赛原价 36.80 元，五折券指定实付 25.00 元，六折券指定实付 30.00 元；GTO 原价 78.00 元，五折券实付 39.00 元。使用指定实付价，不按券名重新计算折扣。
- 初始赠送以上三张体验券；同赛事自动使用最优惠的一张，成功购票后消耗，取消或余额不足不消耗。每次购买一张，不叠加券。
- 从“门票”出示二维码；可点击“模拟店员扫码”在同机预览再确认核销，也可扫描本机生成的二维码。已核销门票不能重复使用。
- 本机存储键为 `nuts_payment_demo_v1`，与会员、奖励和店员登录独立；不调用支付或业务 API，不产生真实扣款，不同步其他手机。核销页仅为演示，不代表真实店员授权。
- 二维码载荷为 `NUTS:DEMO:1` 至 `NUTS:DEMO:64`，使用 qrcode 8.2 预生成、M 级纠错和四模块静区，不被正式核销入口接受。每轮最多 64 张，点击“重置演示数据”后可重新体验，旧演示码不再具备独立身份。

验证：`npm run typecheck:mini` 和 `node --test scripts/test-payment-demo.cjs scripts/test-staff.cjs`。本 Demo 未接入真实微信支付；上线交易仍需服务端订单、微信支付商户配置、签名、支付回调验签、幂等入账与服务端核销。页面和相机识别须在微信开发者工具及真机验收。

## V2 Phase 1：数据库与核心模型（2026-11-25）

本阶段完成持久化模型、增量迁移和初始商品／充值配置，不启用真实交易。V1 会员、积分、排行榜、赛事、奖品及奖励核销继续使用原有表和接口。现有支付 Demo 仍为本机模拟，不能作为正式交易入口。

### 文件与新增表

- `backend/app/db.py`：增加八个 ORM 模型及随机编号生成函数；原有 V1 模型未修改。
- `backend/migrations/versions/3d4e5f607182_v2_commerce_core.py`：接在 `2c3d4e5f6071` 后，只新建 V2 表及初始目录数据。
- `backend/tests/test_commerce_migration.py`：升级、重复升级、回退、旧数据保留、模型一致性、MySQL SQL 编译和约束测试。
- `backend/tests/test_exchange_migration.py`：旧结构快照排除后续新增表；修正旧迁移链已会增加的奖品版本号断言。

| 表 | 核心数据与约束 |
| --- | --- |
| wallets | 用户唯一钱包；cash_balance、bonus_balance 分开保存，非负；version 预留并发控制 |
| wallet_transactions | 本金／赠送变动、变动后余额、来源、订单、操作人及原因；用户＋幂等键唯一；总额等于两部分之和 |
| ticket_products | 商品编码唯一、赛事类型、整数分价格、启用状态 |
| recharge_plans | 唯一档位编码、实付与赠送金额、排序及启用状态 |
| user_coupons | 指定成交价、适用赛事、unused/locked/used/expired/cancelled、来源、可选 V1 奖励关联及撤销审计 |
| orders | 唯一随机订单号、用户＋请求幂等键、商品／充值档位关联、价格快照、优惠券、现金／赠送支付拆分、微信交易号及状态时间 |
| tickets | 一单一票唯一约束、随机票号、256 位随机核销 token、归属及核销／撤销记录 |
| refunds | 预留退款编号、订单、金额拆分、状态、微信退款号、原因及操作人；尚无退款执行逻辑 |

所有 V2 金额字段为 BIGINT，单位分，不用浮点数。订单状态包含 pending、paid、cancelled、expired、refunding、refunded；数据库约束限制合法状态值，实际状态转换、行锁与事务由后续 OrderService／WalletService 实现。数据库外键不代替用户归属、价格计算、核销权限等服务层校验。

`user_coupons` 通过唯一的 `legacy_reward_id` 关联赛事折扣奖励。会员查看优惠券或购票报价时，会为待核销的常规赛五折、六折及 GTO 五折奖励自动补齐优惠券（包含历史奖励）；已使用和已撤销奖励不导入。购票锁券期间禁止核销或撤销原奖励，取消订单后恢复可用；支付成功或线下核销会同步消耗两端权益。奖励详情提供“使用优惠去购票”入口。仍沿用指定实付价，不根据奖励名称计算价格。

初始化两种商品（3680／7800 分）、两档充值（50000＋10000／100000＋30000 分）。不自动给已有用户发券、加余额或创建钱包。模型的 Python 默认值不能替代数据库迁移中的目录初始化；部署仍必须执行 Alembic。

### 执行与验证

在使用既有部署流程完成数据库备份后，从项目根目录执行：

```sh
cd backend
.venv/bin/python -m pip install -r requirements-all.txt
.venv/bin/python -m alembic current
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m alembic current
```

使用现有 `.env` / `DATABASE_URL` 等配置；最新版本应为 `3d4e5f607182`。Docker 部署沿用 API 启动迁移流程。此次未对业务数据库执行迁移。

测试必须使用临时数据库；不要把 TEST_DATABASE_URL 指向业务库，既有回归测试会删建表：

```sh
cd backend
.venv/bin/python -m pytest -q
```

迁移测试会独立创建临时 SQLite 文件，先构造含会员、积分、奖励与库存的 V1 数据，再运行 Alembic；逐表确认旧记录不变，并检查种子价格、重复 upgrade、回退及再次升级。MySQL 测试目前为离线 SQL 生成验证，仍需在专用 MySQL 8.4 测试库做实际升级及约束验收。开发机 Docker daemon 未运行，未声称通过 MySQL 实例验证。

回退到 `2c3d4e5f6071` 会删除八张 V2 表，保留 V1 表；有 V2 交易数据后不可直接用 downgrade 回退，应先备份并制定数据保留方案。

### API、页面、支付配置与后续工作

本阶段新增 API：无。小程序页面：无。管理后台页面：无。新增依赖：无。新增支付环境变量：无，当前尚不能通过配置启用真实支付。

Phase 6 将实现 WECHAT_PAY_ENABLED、WECHAT_MCH_ID、WECHAT_MCH_SERIAL_NO、WECHAT_PRIVATE_KEY_PATH、WECHAT_API_V3_KEY、WECHAT_PAY_NOTIFY_URL 等配置（复用现有 WECHAT_APP_ID／WECHAT_APP_SECRET）。商户号申请、AppID 绑定、JSAPI 支付权限、证书／密钥部署及支付通知 HTTPS 域名配置届时仍需人工完成，本阶段未接入商户平台。

下一阶段为 WalletService、赠送余额优先扣款、流水与管理员调整；后续继续实现券匹配／锁定、订单状态机、超时释放、余额购票事务、微信回调幂等、正式门票核销和后台查询。退款／赠送回收、券与门票有效期、退款返券、历史奖励转换规则均待确认，本阶段仅保留可空时间与退款结构，不预设复杂业务政策。

Phase 1 本机验证结果：V2 新增 5 项测试及旧兑换迁移测试共 6 项通过；全量后端测试 47 项通过、5 项 MySQL 专用并发测试跳过、2 项既有测试失败。失败为 `test_transaction_idempotency_month_and_rewards`（期望两份奖励，实际一份）和 `test_insufficient_stock_rolls_back_everything_and_stale_settings`（期望补发成功，实际库存冲突）。在临时副本换回本阶段之前的 `db.py` 后，两项仍同样失败，未在 Phase 1 改动相关 V1 业务。为运行既有测试，缺失的 Pillow、qrcode、python-multipart 安装在 `/tmp/nuts-v2-test-deps`；本机实际命令为 `PYTHONPATH=/tmp/nuts-v2-test-deps .venv/bin/python -m pytest -q`。正常环境安装 requirements-all.txt 后不需要此临时路径。

## V2 当前实现：Phase 2–10

以下说明为 Phase 1 之后的当前实现，最新数据库版本为 **`4e5f60718293`**。交易功能使用正式数据库和服务端 API；原支付 Demo 独立保留且入口仅在开发版显示，不参与真实交易。尚未部署到业务环境，也未发起真实扣款。

### 每阶段改动与验证范围

| 阶段 | 实现与主要文件 | 表／迁移 | 验证 |
| --- | --- | --- | --- |
| Phase 2 钱包 | `backend/app/wallets.py`；后台 `MemberWallet.tsx`；小程序“我的”展示双余额 | 使用 wallets / wallet_transactions；无额外迁移 | `test_wallets.py`：整数金额校验、优先赠送、余额不足、原子回滚、重复请求、权限和分页；`member-wallet.test.tsx`：二次确认、精确分转换、丢响应重试和明确拒绝后的修改 |
| Phase 3 商品与券 | `backend/app/commerce.py`：数据库商品报价、指定成交价、同赛事最优单券、下单锁券；后台人工发放与撤销 | 新迁移 `4e5f60718293` 给 user_coupons 增加 remark 发放原因，其余 V1 表不变 | `test_commerce_orders.py`：匹配、固定实付、锁券、释放和撤销；MySQL 并发验证同一券不会被两单占用 |
| Phase 4 订单 | OrderService 负责创建、查询、取消及状态转换；`commerce_jobs.py` 负责超时关闭 | 使用 orders；请求标识按用户唯一、保留价格快照 | 订单归属、请求幂等、拒绝前端金额、超时与取消测试 |
| Phase 5 余额购票 | 同一数据库事务内完成扣余额、写流水、订单 paid、券 used、生成票；禁止混合支付 | 使用钱包／订单／优惠券／门票关联 | 出票故障整笔回滚；重复支付和并发余额不足测试 |
| Phase 6 微信支付 | `wechat_pay.py` / `payments.py`：API v3 JSAPI、商户 RSA 签名、微信支付公钥验签、AES-GCM 通知解密、通知金额与身份校验、幂等到账 | 使用 orders；不需要新增表；微信交易号唯一 | 自生成测试密钥验证真实 RSA/AES-GCM 协议、错误签名／金额／商户／AppID／付款人拦截、重复回调、充值回滚、关闭新支付后仍接受合法存量通知 |
| Phase 7 电子门票 | `tickets.py`；小程序 `commerce` 与 `ticket-detail` 页；待使用／已使用与二维码 | 使用 tickets；每单一票、随机 token 唯一 | 门票归属、随机 token、核销后不返回二维码；小程序模板和类型检查 |
| Phase 8 店员核销 | 小程序 `staff-tickets` 页，从门店管理进入；扫码预览会员头像、昵称、会员 ID 与票信息，确认后服务端核销 | 使用 tickets 的 redeemed_at / redeemed_by | 无权限拒绝、重复核销拒绝、重新扫码可查看时间和操作员；MySQL 并发核销只成功一次 |
| Phase 9 管理后台 | `CommerceDesk.tsx` 与 `commerce_admin.py`：充值订单、购票订单、门票、优惠券查询；玩家详情显示交易、钱包与流水 | 无额外迁移；退款数据与接口预留 | `test_commerce_admin.py`、`commerce-desk.test.tsx`；后台类型检查与构建 |
| Phase 10 验证 | `test_commerce_concurrency.py`、`test_wechat_pay.py`、`scripts/test-commerce-mini.cjs`、`scripts/validate-v2-mysql.py` 等 | 专用临时 SQLite / 可自动销毁的 MySQL 8.4 容器 | 迁移链、旧数据保留、重复下单／支付／通知／核销、锁券与并发扣款、网络失败恢复；正式商户与真机验收步骤见下 |

两个旧奖励回归测试已修正测试前提：多票核销测试明确设置自定义两票规则，库存测试先补足两份库存再验证成功补发和旧版本拒绝。没有通过修改 V1 发奖或库存业务来迁就测试。

### 新 API

小程序 API 均在服务端 `/mini` 下，继续使用现有会员身份：

- `GET /mini/wallet`、`GET /mini/wallet/transactions?before=&limit=`：双余额及流水。
- `GET /mini/recharge-plans`、`GET /mini/products`、`GET /mini/products/{id}/quote`：数据库配置与服务端报价。
- `GET /mini/coupons`：该用户的券。
- `POST /mini/orders`：仅传 request_id、payment_method 与 product_id / recharge_plan_id 之一，禁止传金额。
- `GET /mini/orders`、`GET /mini/orders/{order_no}`：本人订单查询；列表支持 before 游标。
- `POST /mini/orders/{order_no}/balance-pay`：余额支付；重复同订单不重复扣款。
- `POST /mini/orders/{order_no}/wechat-prepay`：正式预支付与小程序支付参数。
- `POST /mini/orders/{order_no}/cancel`：关闭订单并释放券；微信侧不确定时保留 pending 和锁券。
- `GET /mini/payment-options`：仅返回支付方式是否可用，不暴露商户密钥。
- `GET /mini/tickets?status=&before=`、`GET /mini/tickets/{id}`：本人门票；有效门票详情返回本地绘制二维码矩阵。

管理员 API 使用现有后台账号／微信管理员权限：

- `GET /users/{id}/wallet`、`GET /users/{id}/wallet/transactions`、`POST /users/{id}/wallet/adjust`。
- `GET /commerce/orders?order_type=&user_id=&status=&before=`：充值与门票订单。
- `GET /commerce/tickets?user_id=&status=&before=`、`GET /commerce/coupons?user_id=&status=&before=`。
- `POST /commerce/coupons`：人工发券（会员、类型、原因、唯一请求标识）；`POST /commerce/coupons/{id}/cancel`：撤销未锁定未使用券，原因必填。
- `POST /commerce/tickets/lookup`、`POST /commerce/tickets/redeem`：JSON 中传 token，避免将核销 token 放入查询 URL；查询不自动核销。
- `GET /commerce/refunds`：退款结构与当前关闭状态；`POST /commerce/orders/{order_no}/refund` 为预留接口，当前返回 501，不执行未经确认规则的退款。

支付回调 `POST /payment/wechat/notify` 不使用会员令牌，必须通过微信验签、解密与订单校验；处理成功返回 204。现有 Next `/api` 反向代理会转发到后端，因此对外回调地址可为 **`https://nuts.sidecraftlab.com/api/payment/wechat/notify`**。直连后端网关时按实际前缀配置，避免重复 `/api`。

### 资金、订单与兼容约定

- 钱包变动只走 WalletService，消费优先赠送；管理员调整必须有原因、操作者与请求幂等键。原用户积分钱包仍是独立 V1 能力。
- 成员行锁串行化同一会员的首次建钱包、下单与扣款；订单、券和门票还有数据库约束及锁保护。余额支付不依赖按钮 disabled。
- 报价和订单价格全部取自服务端。若确认下单时优惠或价格变化，小程序保留新订单，让用户重新核对后才支付。
- 订单默认 15 分钟超时；Compose 新增 `commerce-worker`，每 60 秒扫描关闭超时订单。微信订单先验签查单并关单，确认渠道关闭后才释放券。微信已支付但通知未到时继续保留订单并等待通知，不信任客户端 success。
- 可手动运行 `cd backend && .venv/bin/python -m app.commerce_jobs expire-orders --limit 100`。`run` 子命令为常驻任务。网络异常不会导致解锁券或假确认订单。
- 小程序丢失下单响应时按会员保存原请求键；后台调整余额和发券也保留待确认请求，避免网络重试生成第二笔操作。
- 折扣奖励与优惠券共享一份权益，关联过程按会员加锁且幂等；撤销关联优惠券走原奖励撤销流程，保留退库与积分兑换退回规则。普通免费门票奖励仍走原核销流程。
- 正式票二维码为 `NUTS:PAID:<256位随机token>`，与 V1 奖励码、Demo 码分开；正式核销不接受 Demo 码。
- 退款、充值赠送回收、返券、券和门票有效期、门票撤销政策仍待业务确认。本期按文档允许范围提供退款结构和预留接口，不实现用户自助退款、不设默认有效期、不擅自指定退款返券政策。

### 部署、环境变量与商户人工配置

先备份数据库及头像；安装既有依赖并执行 `alembic upgrade head`，最新为 `5f60718293a4`。重建管理后台、API、commerce-worker 并重新编译小程序。旧 Phase 1 的版本号属于当时记录，以本节为准。

```sh
cd backend
.venv/bin/python -m pip install -r requirements-all.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m alembic current
```

本次没有新增第三方运行依赖；使用既有 httpx、cryptography、qrcode。环境变量模板已更新，Compose 已传递支付配置：

```env
WECHAT_PAY_ENABLED=false
WECHAT_APP_ID=小程序AppID
WECHAT_APP_SECRET=既有登录配置
WECHAT_MCH_ID=商户号
WECHAT_MCH_SERIAL_NO=商户API证书序列号
WECHAT_PRIVATE_KEY_PATH=/run/wechat-pay/merchant.pem
WECHAT_API_V3_KEY=32字节APIv3密钥
WECHAT_PAY_NOTIFY_URL=https://nuts.sidecraftlab.com/api/payment/wechat/notify
WECHAT_PAY_PUBLIC_KEY_ID=商户平台下载公钥对应的PUB_KEY_ID
WECHAT_PAY_PUBLIC_KEY_PATH=/run/wechat-pay/wechat-public.pem
```

采用官方“微信支付公钥”模式，公钥 ID 必须和验签公钥对应。商户私钥用于签名，微信支付公钥用于验签，二者不可混用。所有成功响应及回调均严格验签，包括验签测试请求；不为 SIGNTEST 特征开后门。平台证书自动下载模式不在本实现范围。

Compose 将 `backend/secrets` 只读挂载为 `/run/wechat-pay`，该目录只跟踪 `.gitignore`，不要提交真实密钥。将商户私钥和微信公钥安全部署到目录内；非 Docker 运行时路径改为服务器本地文件。私钥、APIv3 Key 与 AppSecret 均不返回前端、不写入 Git。

商户平台仍需人工完成：商户号申请和主体审核、AppID 与商户号绑定、JSAPI / 小程序支付产品权限、商户 API 证书与私钥、APIv3 密钥、微信支付公钥及其 ID 的获取，配置与验证公网 HTTPS 回调和微信小程序合法域名。保持服务器时钟准确；更换公钥时同步 ID 与 PEM 并重启服务。配置就绪、验收通过后再设置 `WECHAT_PAY_ENABLED=true`。未就绪时前端提示“微信支付暂未开放”，余额支付仍可使用；关闭新支付开关不会丢弃合法存量支付通知。

官方参考：[JSAPI/小程序下单](https://pay.wechatpay.cn/doc/v3/merchant/4012791897)、[微信支付公钥验签](https://pay.wechatpay.cn/doc/v3/merchant/4013053249)、[支付成功通知](https://pay.wechatpay.cn/doc/v3/merchant/4012791861)。

### 完整测试步骤

1. **自动化后端**：在 backend 运行 `.venv/bin/python -m pytest -q`。不设置 TEST_DATABASE_URL 时使用临时 SQLite，MySQL 并发项跳过。禁止把 TEST_DATABASE_URL 指向业务库。
2. **MySQL 与迁移**：根目录运行 `backend/.venv/bin/python scripts/validate-v2-mysql.py`。脚本创建随机名称、随机口令的独立 MySQL 8.4 容器，在 tmpfs 保存数据库；先迁到 V1、插入旧记录，再迁到最新、核对数据不变并执行 `alembic check`，之后运行完整测试并自动删除测试容器。不会使用项目数据库和持久卷。需要 Docker 正在运行。
3. **管理后台**：`npm run typecheck:admin`、`npm --prefix frontend test`、`npm run build:admin`。
4. **小程序逻辑**：`npm run typecheck:mini`、`node --test scripts/test-commerce-mini.cjs scripts/test-staff.cjs scripts/test-payment-demo.cjs`。
5. **本地余额闭环**：开发环境执行迁移后启动 API 和后台，用微信开发者工具导入项目根目录。微信登录一个测试会员，在后台玩家详情选择余额类型、输入非零金额及原因，预览后确认；检查流水和小程序双余额。发一张测试券，选择对应赛事，核对指定实付价，用余额购买，检查赠送余额优先扣除、订单 paid、券 used 和唯一门票。取消未支付订单应释放锁券。
6. **核销**：用户打开“我的 → 我的门票”，店员进入“门店管理 → 购票门票扫码核销”。扫码应只显示用户资料和门票，确认后才使用；再次扫描显示核销时间和操作员，不能再核销；普通会员不能访问核销 API。
7. **微信正式联调**：在独立验收环境准备自己的商户配置和可控测试账号，开启支付后分别测试充值和微信直接购票。核对真实微信交易号、支付通知、现金／赠送到账及出票，不依据小程序 success 判断成功；取消、断网和重启后通过原订单查询确认结果。真实支付验收由商户人员按批准金额执行，本次开发未代为扣款。
8. **发布前真机**：验证相机权限、二维码识别、头像、长订单号、页面滚动、安全区、支付收银台、订单刷新和网络失败提示。此次工具的服务端口关闭，且界面自动化服务未启动，未宣称完成模拟器截图或真机验收；已使用已安装微信工具的官方 wcc / wcsc 编译所有页面模板和样式。

### 本次最终自动化结果（2026-11-25）

- 独立 MySQL 8.4：完整 V1→V2 迁移、旧数据保留、`alembic check` 通过；全量后端 **72 项通过，0 跳过**，含真实数据库行锁并发检查。测试容器已自动删除。
- 管理后台：**37 项测试通过**，TypeScript 检查与 Next 生产构建通过。
- 小程序：**22 项逻辑测试通过**，TypeScript 检查通过；微信官方 wcc 编译 16 个 WXML、wcsc 编译 17 个样式文件均通过。
- Compose 配置校验、密钥目录 Git 忽略检查与 `git diff --check` 通过。
- 真实商户扣款、微信开发者工具模拟器视觉检查和真机摄像头／支付验收未执行，不能将以上自动化结果等同于商户上线验收。
