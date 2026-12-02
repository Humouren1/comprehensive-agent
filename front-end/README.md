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
| `/system/users` | `user-management` | 用户管理（空内容页，需要登录） |
| `/system/roles` | `role-management` | 角色管理（空内容页，需要登录） |
| `/system` | — | 重定向到用户管理 |
| 其他路径 | — | 重定向到后台首页，未登录则返回登录 |

页面间通过 `RouterLink` 切换，无需整页刷新；登录成功使用 `router.replace()`。页面标题随路由更新，支持前进、后退、滚动位置恢复和表单内锚点定位。

## 后台布局

使用 Ant Design Vue 的 Layout、Menu、Breadcrumb、Card、Avatar、Dropdown 和 Drawer 组件，并通过 ConfigProvider 的深色主题对齐现有配色。侧栏仅有“首页”和“系统管理”，系统管理下有“用户管理”“角色管理”；桌面支持收起侧栏，窄屏使用抽屉导航。子页面刷新后，菜单自动选中并展开所属分组。

首页包含欢迎区域和两个管理页的快捷入口，不展示虚构业务统计。用户管理和角色管理目前仅保留页面标题和空内容区域，尚未实现列表、编辑或权限配置。右上角账户菜单使用真实登录用户信息，并支持退出登录。

会话查询与退出接口默认 `/api/auth/me`、`/api/auth/logout`，需要时可分别配置 `VITE_AUTH_ME_URL`、`VITE_AUTH_LOGOUT_URL`。退出成功才清除前端用户信息并返回登录；退出失败会显示提示供重试。

生产环境需为前端路径配置 `index.html` 回退（例如 Nginx 的 `try_files $uri $uri/ /index.html;`），且 `/api` 继续交给后端处理，才能直接访问或刷新 `/register`、`/login`。参见 [Vue Router history 模式说明](https://router.vuejs.org/guide/essentials/history-mode.html)。

## 主要文件

- `src/utils/request.ts`：共享 Axios 实例、响应解包和统一传输错误。
- `tests/requests.test.mjs`：请求与账户服务回归测试。
- `src/router/index.ts`：路由表、标题更新与滚动行为。
- `src/layouts/WorkspaceLayout.vue`：Ant Design Vue 后台布局、面包屑、账户菜单与移动端抽屉。
- `src/components/WorkspaceNavigation.vue`：首页、系统管理与子菜单。
- `src/views/HomeView.vue`：后台首页。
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
