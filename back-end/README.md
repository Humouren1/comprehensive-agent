# Agent Workspace 账户后端

Python + FastAPI + PyMySQL，连接 Navicat 管理的 MySQL 数据库 `comprehensive_agent`。
Navicat 用于查看和管理数据，Python 服务直接连接 MySQL。

## 启动

在 `back-end` 目录执行（建议 Python 3.11+）：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

本机 `.env` 已配置数据库连接并被 Git 忽略。其他机器请复制 `.env.example` 为 `.env` 后填写连接信息。
使用的是截图中选中的 `comprehensive_agent`，而非连接示例里的 `humouren`。

```bash
python manage.py init-db
python manage.py create-user --email admin@example.com --name 管理员
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

将 `admin@example.com` 换成你的登录邮箱。创建账户时交互输入两次密码（至少 12 个字符，输入不回显）。
也可以省略 `create-user` 命令，启动前后端后直接通过 `/register` 页面注册。
MySQL 的 `root` 凭据只用于数据库连接，不能直接用于网页登录；不会创建默认账户。

另一个终端在 `front-end` 目录运行 `npm run dev`，访问终端给出的地址。
前端默认请求 `/api/auth/login`，Vite 将 `/api` 转发至 `http://127.0.0.1:8000`。
修改 Vite 配置后需要重启前端服务。前端尚未实现登录后的工作台，成功后会在原页面显示成功提示。

接口文档：<http://127.0.0.1:8000/docs>。健康检查：<http://127.0.0.1:8000/api/health>（仅检测服务存活）。
Swagger 的 POST 调试若发送 Origin，需要将其完整来源如 `http://127.0.0.1:8000` 加入 `.env` 的 `ALLOWED_ORIGINS` 后重启服务。

## 接口约定

| 接口 | 请求 | 成功结果 |
| --- | --- | --- |
| `POST /api/auth/register` | JSON `{ "name": "昵称", "email": "user@example.com", "password": "你的密码" }` | HTTP 201，返回成功标志和用户信息；随后使用登录接口登录 |
| `POST /api/auth/login` | JSON `{ "email": "admin@example.com", "password": "你的密码" }` | 设置 HttpOnly Cookie 并返回用户信息 |
| `GET /api/auth/me` | 自动携带 Cookie | 返回当前登录用户；过期或未登录返回 401 |
| `POST /api/auth/logout` | 自动携带 Cookie | 撤销服务端会话、清除 Cookie，返回 `{ "success": true }` |

登录成功示例：

```json
{
  "success": true,
  "user": { "id": 1, "email": "admin@example.com", "display_name": "管理员" }
}
```

错误统一为 `{ "success": false, "message": "提示文字" }`：401 凭据无效或未登录；403 来源不允许；409 邮箱已注册；422 参数错误；429 请求过于频繁；503 数据库不可用。

### 注册规则

- 昵称去除首尾空白后为 1–255 个字符；邮箱去除首尾空白并转小写，验证格式，最多 254 个字符。
- 密码为 12–1024 个字符，保留首尾空白，使用 Argon2 哈希入库；响应和校验错误不包含密码或密码哈希。
- `confirmPassword` 只由前端检查，不属于接口字段；服务端拒绝额外字段，包括客户端提交的用户 ID、密码哈希或启用状态。
- 复用 `use_data` 表和邮箱唯一索引，重复或并发注册相同邮箱返回 409，不覆盖已有账户。
- 注册成功返回 `{ "success": true, "user": { "id": 1, "email": "user@example.com", "display_name": "昵称" } }`，不设置登录 Cookie、不创建会话，符合前端的“前往登录”流程。
- 注册对访客开放，目前不包含邮箱验证码、邀请制或审核流程。
- 注册限流独立于登录限流：默认每个 IP 在 5 分钟内最多 5 次通过参数校验的注册请求（含重复邮箱），可通过 `REGISTER_MAX_ATTEMPTS` 和 `REGISTER_WINDOW_SECONDS` 调整。现有 `.env` 无需修改，缺省值自动生效。

## 数据和会话

- `use_data` 保存 `id`、`name`、`email`、`password_hash`、`is_active`、`created_at`。
- 初始化命令可以为现有空的 `id/name` 表添加字段；若已有数据或结构不同，会停止自动迁移。重复执行不会重建表或清空数据。MySQL DDL 会自动提交，不能通过事务回滚结构变更。
- `auth_sessions` 保存随机会话令牌的 SHA-256 摘要及过期时间，不保存明文令牌。
- Argon2 哈希通过注册接口或账户创建命令生成；不要在 Navicat 的 `password_hash` 字段填写明文密码。
- 邮箱统一去除首尾空白并转为小写，数据库加唯一索引；SQL 查询使用参数绑定。
- 默认会话有效期 8 小时。每次登录重新生成令牌并撤销当前浏览器旧令牌，退出立即撤销令牌。禁用用户（`is_active=0`）后其现有会话也不能访问受保护接口。
- Cookie 使用 `HttpOnly`、`SameSite=Lax`、`Path=/api`。浏览器不保存密码或可由 JavaScript 读取的令牌。
- 限流默认每个来源 IP 在 5 分钟内最多 10 次登录请求，返回 `Retry-After`。当前是单进程内存限流，重启会重置；多实例部署应改为 Redis 或网关限流。
- 新增受保护的 API 时，使用 `Depends(current_user)`（见 `app/main.py`）。仅前端显示“登录成功”不能替代接口鉴权。

## 部署配置

本地 HTTP 开发使用 `COOKIE_SECURE=false`。部署 HTTPS 时设为 `true`，并将 `ALLOWED_ORIGINS` 改为真实前端来源。
生产环境需要将同源 `/api` 反向代理到后端；Vite 的开发代理不包含在构建产物中。
默认连接使用用户提供的 MySQL 账户，生产环境可在 `.env` 切换为只具有所需数据库权限的专用账户。

## 验证

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
RUN_MYSQL_TESTS=1 python -m pytest tests/test_mysql.py -q
```

默认测试覆盖注册、重复邮箱、输入校验、登录、无效凭据、会话过期与撤销、独立限流、Cookie 属性、来源校验以及数据库异常。
MySQL 集成测试需要先初始化表；测试账户与会话在事务结束时回滚，不留下可登录的测试账户。

参考：[FastAPI 密码哈希](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)、[PyMySQL 参数化查询](https://pymysql.readthedocs.io/en/latest/user/examples.html)。
