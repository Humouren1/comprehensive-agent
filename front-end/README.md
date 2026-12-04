# Agent Workspace

Vue 3 + TypeScript + Vite + Ant Design Vue 的智能工作空间。登录页 `/login`、新增账户页 `/register` 与后台共用深色背景、蓝橙渐变设计。登录成功默认进入 `/dashboard` 首页。

```sh
npm install
npm run dev
npm run build
```

## Axios 请求封装

所有 API 请求统一通过 `src/utils/request.ts` 发出。共享 Axios 实例 `http` 配置了 15 秒超时、`withCredentials: true` 和 `Accept: application/json` 请求头；`request<T>()` 返回响应正文，支持 Axios 的 `params`、`data`、`headers`、`signal` 等配置。具体字段与 `success` 仍由业务服务校验。

默认使用同源接口和现有 Vite `/api` 代理。需要独立 API 域名时，在 `.env.local` 中设置 `VITE_API_BASE_URL=https://api.example.com`；现有接口路径已经包含 `/api`，基础地址不要再次添加 `/api`。原有 `VITE_AUTH_*_URL` 配置继续有效，完整 URL 会覆盖基础地址。

```ts
import { request } from './utils/request'

const result = await request<{ success: boolean }>({
  url: '/api/example',
  method: 'GET',
  params: { page: 1 },
})
```

响应拦截器将 HTTP、超时、网络和取消请求统一为 `RequestError`，通过 `kind`、`status`、`code` 区分。拦截器不自动跳转或弹出消息；服务保留各自的业务错误提示，路由守卫负责会话失效后的跳转。POST 请求不自动重试。

运行 `npm run test:requests` 可使用临时本地 HTTP 服务验证请求序列化、错误提示、超时、会话恢复和退出行为，不连接实际后端或数据库。实现依据 [Axios 请求配置](https://axios.rest/pages/advanced/request-config) 和 [响应拦截器](https://axios.rest/pages/advanced/interceptors)。

## 登录服务接入

后端位于相邻的 `back-end` 目录，使用 Python + FastAPI + MySQL。先按照后端 README 初始化数据库，并在 8000 端口启动服务。账户可以通过 `/register` 页面注册，也可以通过后端管理命令创建。

默认接口为 `/api/auth/login`，Vite 开发服务固定使用 5173 端口，将 `/api` 代理到 `http://127.0.0.1:8000`，无需另填环境变量。更新配置后请重启开发服务。如果需要自定义接口，将 `.env.example` 复制为 `.env.local` 并填写 `VITE_AUTH_LOGIN_URL`。生产部署需配置同源 `/api` 反向代理，或在构建时提供自定义接口环境变量。

- 请求：`POST` JSON `{ "email": "user@example.com", "password": "…" }`，使用 Axios 的 `withCredentials: true`。
- 成功：服务端设置安全的 HttpOnly 会话 Cookie，并返回 JSON `{ "success": true }`。前端仅在收到这个明确结果时显示成功。
- 失败：`401` / `403` 显示凭据错误，`422` 显示参数格式错误，`429` 提示稍后重试，其他错误显示服务异常。请求在 15 秒后超时。
- 推荐同源 `/api/auth/login`，由服务端或反向代理提供；使用跨域接口时，后端需要正确配置凭据 CORS 与 Cookie。
- 可选 `VITE_AUTH_SUCCESS_PATH`：登录成功后的后台路径，默认 `/dashboard`。只接受已标记 `requiresAuth` 的路由，其余配置回退到首页。
- 后台导航和刷新会调用 `GET /api/auth/me` 验证 HttpOnly Cookie；未登录或会话失效时返回登录页。网络或服务异常会显示重试提示。前端路由守卫不能替代服务端 API 权限校验。
- 后端还提供 `GET /api/auth/me` 查询当前账户和 `POST /api/auth/logout` 退出登录；数据库连接账户与网页登录账户是不同用途的账户。

“记住邮箱”仅在登录成功后保存邮箱，不保存密码或令牌。取消勾选会立即清除已保存邮箱。登录页的“新增账户”链接进入 `/register`；忘记密码仍提供管理员联系指引，目前不包含自助密码重置接口。

## 新增账户页面

填写昵称、邮箱、密码和确认密码后提交。昵称最多 255 个字符、邮箱最多 254 个字符，密码为 12–1024 个字符，与现有后端命令行创建账户的长度要求保持一致。密码支持显隐与密码管理器，不限制粘贴；确认密码只在前端校验，不提交或保存。

后端已提供注册接口，启动后可直接通过页面创建账户，复用 `use_data` 用户表：

- 默认 `POST /api/auth/register`，可通过 `VITE_AUTH_REGISTER_URL` 自定义。
- 请求 JSON：`{ "name": "昵称", "email": "user@example.com", "password": "…" }`。昵称去除首尾空白，邮箱去除首尾空白并转为小写，密码保持原样。
- 创建成功返回 HTTP 201 和 JSON `{ "success": true, "user": { "id": 1, "email": "user@example.com", "display_name": "昵称" } }`。前端清空密码，展示成功状态及“前往登录”入口，不自动建立登录状态。
- `409` 表示邮箱已注册，`422` 表示参数不符合要求，`429` 表示请求过于频繁。`404` / `405` / `501` 显示服务未开放，其他错误和 15 秒超时均提供可重试反馈。
- 服务端独立校验字段，通过唯一索引处理重复邮箱，使用 Argon2 哈希保存密码，并校验请求来源。注册默认对访客开放，每个 IP 在 5 分钟内最多 5 次通过参数校验的注册请求，计数与登录分开；重启后端会清空内存限流计数。

## 页面路由

使用 Vue Router 4 和 HTML5 history 模式，配置集中在 `src/router/index.ts`：

| 路径 | 路由名称 | 页面 |
| --- | --- | --- |
| `/login` | `login` | 登录 |
| `/register` | `register` | 新增账户 |
| `/` | — | 重定向到后台首页 |
| `/dashboard` | `home` | 后台首页（需要登录） |
| `/assistant` | `ai-assistant` | AI 助手对话（需要登录） |
| `/system/users` | `user-management` | 用户管理（空内容页，需要登录） |
| `/system/roles` | `role-management` | 角色管理（空内容页，需要登录） |
| `/system` | — | 重定向到用户管理 |
| 其他路径 | — | 重定向到后台首页，未登录则返回登录 |

页面间通过 `RouterLink` 切换，无需整页刷新；登录成功使用 `router.replace()`。页面标题随路由更新，支持前进、后退、滚动位置恢复和表单内锚点定位。

## 后台布局

使用 Ant Design Vue 的 Layout、Menu、Breadcrumb、Card、Avatar、Dropdown 和 Drawer 组件，并通过 ConfigProvider 的深色主题对齐现有配色。侧栏按顺序显示“首页”“AI 助手”和“系统管理”，系统管理下有“用户管理”“角色管理”；桌面支持收起侧栏，窄屏使用抽屉导航。子页面刷新后，菜单自动选中并展开所属分组。

首页包含欢迎区域和两个管理页的快捷入口，不展示虚构业务统计。用户管理和角色管理目前仅保留页面标题和空内容区域，尚未实现列表、编辑或权限配置。右上角账户菜单使用真实登录用户信息，并支持退出登录。

会话查询与退出接口默认 `/api/auth/me`、`/api/auth/logout`，需要时可分别配置 `VITE_AUTH_ME_URL`、`VITE_AUTH_LOGOUT_URL`。退出成功才清除前端用户信息并返回登录；退出失败会显示提示供重试。

生产环境需为前端路径配置 `index.html` 回退（例如 Nginx 的 `try_files $uri $uri/ /index.html;`），且 `/api` 继续交给后端处理，才能直接访问或刷新 `/register`、`/login`。参见 [Vue Router history 模式说明](https://router.vuejs.org/guide/essentials/history-mode.html)。

## AI 助手与历史对话

`/assistant` 左侧提供历史对话列表和“开启新对话”，窄屏通过“查看历史对话”打开抽屉。历史按最近更新时间排序，显示标题、最近用户消息摘要和时间；支持加载更多对话、查看更早消息、切换后继续发送。新对话仅在第一条消息保存成功时创建，点击按钮不会创建空记录，也不会删除旧记录。

保留 Enter 发送、Shift + Enter 换行、中文输入法保护和 4000 字符上限。切换对话时保留各对话草稿；草稿只保存在内存中。保存失败保留输入并提供“重试发送”，只有存储成功后才显示正式消息和更新历史。刷新页面会重新读取历史并打开最近一段对话，退出登录只清理页面内存，不删除已保存历史。

### 当前实现与后端接入

前端页面、数据适配层和后端四个聊天接口已接通。后端使用 `ai_conversations`、`ai_messages` 两张 MySQL 表保存账号历史，沿用现有登录会话。新环境先在后端执行 `python manage.py init-db` 创建缺失的表，再启动服务。通过 `VITE_CHAT_STORAGE_MODE` 选择聊天数据源：

| 配置 | 行为 |
| --- | --- |
| 留空 | `npm run dev` 使用 `local`；生产构建使用 `api` |
| `local` | 按账号保存在当前浏览器，固定回复“模型暂未接入”，不发送聊天内容到网络 |
| `api` | 使用统一 Axios 封装调用下文接口，由后端保存并返回消息 |

本地开发数据位于 `localStorage` 的 `agent-workspace:chat:v1:{userId}`，格式版本为 1。刷新、关闭浏览器及同账号重新登录后可读取；清除站点数据会删除它。按账号分键仅用于开发预览，不是安全隔离，不提供跨设备或多标签并发一致性保证。读写失败会显示错误，损坏的已有数据不会被自动覆盖。

API 模式不会在失败时自动切换到本地。`.env.example` 已推荐 `VITE_CHAT_STORAGE_MODE=api`；在本机 `.env.local` 中设置该值后重启开发服务或重新构建即可使用数据库历史。本地预览记录不会自动迁移到数据库。页面会明确标识“本地预览”或“账号历史”。当前后端按约定固定回复“模型暂未接入”，不调用第三方模型。

运行 `npm run test:assistant` 验证本地持久化、账号隔离、分页、幂等重试、存储失败和 Axios 接口契约；测试使用隔离内存存储，不读取实际浏览器记录或连接数据库。

### 后端通用约定

- 前缀 `/api/ai/conversations`，沿用现有 HttpOnly 登录 Cookie，所有接口需要登录。
- 用户身份只能从后端会话获取；前端不提交 `user_id`。每次查询、翻页、追加消息都检查对话归属，访问其他用户的对话统一返回 404。
- 成功响应为 `{ "success": true, "data": ... }`，失败使用非 2xx 状态及 `{ "detail": "错误说明" }`。列表及消息响应设置 `Cache-Control: no-store`。
- 所有 ID 以字符串返回，即使 MySQL 使用 BIGINT；时间使用带时区的 ISO 8601 UTC 字符串，例如 `2026-12-03T06:00:00.000Z`。
- 消息 `content` 必须是非空字符串，去除首尾空白后保存，保留内部换行；前后端统一最多 4000 个 UTF-16 code units（Python 可用 `len(content.encode('utf-16-le')) // 2` 检查）。
- `request_id` 是前端为一次发送生成的 UUID。重试原内容复用原 ID，用户修改内容后使用新 ID。当前前端不会自动重试 POST。
- 本阶段后端固定生成 `role=assistant`、`content=模型暂未接入` 的回复，不调用第三方模型；前端不上传助手回复、角色或历史消息来冒充服务端结果。

### 已实现的四个接口

| 方法与路径 | 功能 | 成功状态 |
| --- | --- | --- |
| `GET /api/ai/conversations?limit=20&cursor=...` | 查询当前账号的历史对话 | 200 |
| `POST /api/ai/conversations` | 创建对话并保存第一轮用户消息、助手回复 | 201；幂等重放为 200 |
| `GET /api/ai/conversations/{id}/messages?limit=50&before=...` | 读取指定对话及其消息 | 200 |
| `POST /api/ai/conversations/{id}/messages` | 向已有对话追加一轮消息 | 201；幂等重放为 200 |

**创建和追加消息的请求体相同：**

```json
{
  "request_id": "06cc48b6-3dc1-4a20-b44a-76e4740f51f0",
  "content": "帮我介绍一下这个工作空间"
}
```

**创建和追加消息的响应体相同：**

```json
{
  "success": true,
  "data": {
    "conversation": {
      "id": "1001",
      "title": "帮我介绍一下这个工作空间",
      "preview": "帮我介绍一下这个工作空间",
      "message_count": 2,
      "created_at": "2026-12-03T06:00:00.000Z",
      "updated_at": "2026-12-03T06:00:00.000Z"
    },
    "messages": [
      { "id": "2001", "role": "user", "content": "帮我介绍一下这个工作空间", "created_at": "2026-12-03T06:00:00.000Z" },
      { "id": "2002", "role": "assistant", "content": "模型暂未接入", "created_at": "2026-12-03T06:00:00.001Z" }
    ]
  }
}
```

`messages` 在发送响应中只包含本次请求的两条消息，按用户、助手顺序返回。`conversation` 返回保存后的最新摘要。标题取首条用户消息的前 24 个 Unicode 字符，此后不自动改标题；`preview` 取最新用户消息的前 80 个 Unicode 字符；`message_count` 包含用户和助手消息。

**历史列表响应：**

```json
{
  "success": true,
  "data": {
    "items": [
      { "id": "1001", "title": "工作空间介绍", "preview": "介绍一下主要功能", "message_count": 4, "created_at": "2026-12-03T06:00:00.000Z", "updated_at": "2026-12-03T06:01:00.000Z" }
    ],
    "next_cursor": null
  }
}
```

按 `updated_at DESC, id DESC` 排序。`limit` 默认 20、最大 100；`cursor` 可省略，是后端生成的不透明字符串，前端原样回传。游标包含当前账号、最后一项的更新时间和 ID，使用键集分页；消息游标同时绑定账号和对话。没有更多结果时返回 `null`，无历史时返回空数组。前端合并分页结果时按 ID 去重，点击刷新重新读取第一页。

**消息列表响应：**

```json
{
  "success": true,
  "data": {
    "conversation": { "id": "1001", "title": "工作空间介绍", "preview": "介绍一下主要功能", "message_count": 4, "created_at": "2026-12-03T06:00:00.000Z", "updated_at": "2026-12-03T06:01:00.000Z" },
    "messages": [
      { "id": "2003", "role": "user", "content": "介绍一下主要功能", "created_at": "2026-12-03T06:01:00.000Z" },
      { "id": "2004", "role": "assistant", "content": "模型暂未接入", "created_at": "2026-12-03T06:01:00.001Z" }
    ],
    "previous_cursor": "opaque-message-cursor"
  }
}
```

`limit` 默认 50、最大 100。不传 `before` 时取最近一批消息，每一批内部按消息顺序升序返回。传 `before=previous_cursor` 读取更早的一批；没有更早消息时返回 `null`。消息顺序使用数据库递增 ID 或独立序号，不只依赖可能相同的时间戳。前端追加更早消息时保留滚动位置。

### MySQL 数据与事务要求

| 表 | 建议字段 |
| --- | --- |
| `ai_conversations` | `id`、`user_id`、`creation_request_id`、`title`、`preview`、`message_count`、`created_at`、`updated_at` |
| `ai_messages` | `id`、`conversation_id`、`request_id`、`role`（user/assistant）、`content`（TEXT）、`created_at` |

- 使用 InnoDB、utf8mb4 和 UTC 时间；`user_id` 类型与现有 `use_data.id` 保持一致，建立用户与对话、对话与消息的外键关系。
- 对话表增加 `(user_id, updated_at, id)` 索引，以及 `(user_id, creation_request_id)` 唯一约束。
- 消息表增加 `(conversation_id, id)` 索引，以及 `(conversation_id, request_id, role)` 唯一约束。
- 创建对话、插入本轮两条消息、更新摘要和数量在同一事务内完成；追加时锁定所属对话行，避免并发消息交错或计数丢失。当前占位回复无需外部网络调用。
- 同一作用域内重复 `request_id` 且内容相同，返回原来那一轮的消息 ID 和内容，不能再次插入或重复增加数量。相同 ID 对应不同内容返回 409。并发重复请求必须由唯一约束与事务保证，不能只靠先查询后插入。
- 创建接口以 `(user_id, creation_request_id)` 判断重放；追加接口以 `(conversation_id, request_id)` 判断重放。创建请求遇到超时后，前端仍向创建接口携带原 ID 重试。
- 后续接入真实 AI 时，需要再设计生成中、失败、重试和流式输出状态，不应跨整个模型网络请求持有数据库事务。

### 错误与后端验收

| 状态码 | 场景 |
| --- | --- |
| 401 | 未登录或会话过期 |
| 404 | 对话不存在、不属于当前账号，或接口尚未实现 |
| 409 | 同一个请求 ID 被用于不同内容 |
| 422 | 空内容、超过长度、无效 UUID、游标或分页参数 |
| 429 | 请求过于频繁 |
| 500 / 503 | 保存失败或数据库服务不可用，事务应回滚 |

后端测试已覆盖：跨账号访问被拒绝；新对话一轮只写入两条消息；重复及并发重试不重复保存；事务失败不留下半条对话；分页无重复边界；同账号重新登录后可读取历史。聊天发送默认每个账号每 60 秒最多 60 次请求，独立于注册、登录限流，可通过后端 `CHAT_MAX_ATTEMPTS`、`CHAT_WINDOW_SECONDS` 调整。当前页面不提供删除历史或重命名操作，开启新对话保留已保存记录。

## 主要文件

- `src/utils/request.ts`：共享 Axios 实例、响应解包和统一传输错误。
- `tests/requests.test.mjs`：请求与账户服务回归测试。
- `src/router/index.ts`：路由表、标题更新与滚动行为。
- `src/layouts/WorkspaceLayout.vue`：Ant Design Vue 后台布局、面包屑、账户菜单与移动端抽屉。
- `src/components/WorkspaceNavigation.vue`：首页、系统管理与子菜单。
- `src/views/HomeView.vue`：后台首页。
- `src/views/AiAssistantView.vue`：AI 助手对话界面与局部样式。
- `src/components/ConversationHistory.vue`：历史对话列表、新对话入口及保存位置说明。
- `src/composables/useAssistantChat.ts`：历史分页、对话切换、草稿、保存重试与账号切换隔离。
- `src/services/assistant.ts`：聊天 API 适配、响应校验和错误提示。
- `src/services/assistantLocal.ts`：按账号隔离的浏览器暂存开发适配器。
- `src/types/assistant.ts`：对话、消息及接口契约类型。
- `src/views/system/`：用户管理、角色管理空内容页面。
- `src/services/session.ts`：会话恢复、用户信息与退出登录。
- `src/workspace.css`：后台深色主题和响应式样式。
- `src/views/LoginView.vue`：登录表单、登录请求与新增账户入口。
- `src/views/RegisterView.vue`：新增账户表单、字段校验反馈及成功状态。
- `src/components/AuthLayout.vue`：两页共用的背景、介绍区域、页头页脚和帮助对话框。
- `src/services/registration.ts`：注册校验规则、接口请求及错误处理。
- `src/services/auth.ts`：登录请求、错误处理与成功跳转配置。
- `src/styles.css`：主题变量、界面样式、响应式布局和减少动效支持。
- `src/components/AppIcon.vue`：轻量 SVG 图标组件，无额外图标依赖。
