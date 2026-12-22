# PROPOSAL: 合并 Archery v12.12 功能到 v1.12 基线

- **版本**：v1.0
- **状态**：accepted
- **关联 ISSUE**：adam-qin/Archery#1
- **提出日期**：2026-12-22
- **决策人**：秦秀科（用户）
- **决策记录**：
  - 2026-12-22 用户回复 `A`，确认采用**方案 A（按功能分批合并）**。
  - 2026-12-22 用户明确回复 `accepted`，接受 proposal v1.0，允许进入 PR 阶段。
  - 采用范围：按方案 A 分批推进；SSO 保持默认关闭；资源权限申请不重复合并；保留基线较新的 `sql/notify.py`。

---

## 1. 背景与问题证据

需求：以 `E:\Workbuddy\archery`（基线，v1.12.0 / commit `3378043`）为主线，合并 `E:\Workbuddy\Archery.v12.12\Archery`（来源，HEAD `25ba6f9d`）中基线缺失的功能，并完成测试。

两工作树均不干净，禁止直接覆盖或粗粒度 merge。已完成只读差异盘点，事实如下：

| 事实 | 证据 |
|---|---|
| 资源权限申请核心功能两边**完全一致** | `sql/resource_permission.py`、`resourcepermission.html`、`resourcepermissiondetail.html`、`resource_permission_apply.sql` 的 git hash 两边相同 |
| 258 个业务文件完全相同 | 逐文件二进制对比，排除 static/download/logs/.git |
| 仅 18 个业务文件存在差异 | 见第 4 节合并清单 |
| 基线 `notify.py` 比来源**更新更全** | 基线 618 行 vs 来源 583 行；基线含 `workflow_content` 详细构造，来源版本已删除 |
| 来源新增七牛 SSO，默认关闭 | `ENABLE_QINIU_SSO=(bool, False)`，含 7 个配置项 |
| 来源新增 MongoDB URI 连接串支持 | `mongo.py` 新增 `_is_uri_host` / `_build_mongo_target` / `_build_mongo_client_uri` / `_build_auth_options` + 配套测试 |

## 2. 目标 / 非目标 / 成功指标

**目标**
- 按功能分批把来源中基线**真正缺失**的能力合并到基线，保留基线已有修复。
- 认证、权限、部署变更用开关或隔离手段，默认不改变现有行为。
- 形成可审查、可回滚、可独立验收的增量。

**非目标**
- 不合并两边已一致的资源权限申请功能（避免重复劳动与覆盖风险）。
- 不用来源较旧的 `notify.py` 覆盖基线较新的版本。
- 不把 `static/`、`downloads/`、`logs/`、`*.origin`、`*.bak`、`.env`、二进制插件纳入合并。
- 不改生产数据库、不直接发布。

**成功指标**
- 基线功能零回归；新增能力有测试覆盖；`manage.py check` 通过；差异文件清单与方案一致。

## 3. 候选方案 A/B/C

| 方案 | 做法 | 优点 | 缺点 | 适用 |
|---|---|---|---|---|
| **A（推荐）** | 按功能分批合并：① MongoDB URI ② 七牛 SSO（默认关闭）③ 通知人工确认保留基线 ④ 部署配置仅取骨架 | 每批可独立验收/回滚；保护基线较新代码；风险可控 | 批次多，周期略长 | 当前场景，两树都脏 |
| B | 用来源工作树整体覆盖基线 | 快 | 会丢失基线较新的 `notify.py`（35 行）、覆盖本地未提交修改、混入产物和 `.env` 密钥 | 不采用 |
| C | 只合并七牛 SSO，其他全部放弃 | 范围最小 | 遗漏 MongoDB URI 增强与部署骨架；未完成需求全量评估 | 仅当只需 SSO 时 |

**推荐 A**，理由：差异面已收敛到 18 个文件，且存在“基线更新”与“来源更新”并存的情况，必须按文件判断方向而非整体覆盖。

## 4. 功能合并清单（方案 A）

### 4.1 合并方向判定表

| # | 文件 | 方向 | 处理 | 风险 |
|---|---|---|---|---|
| 1 | `sql/engines/mongo.py` | 来源→基线 | 合并 `mongodb://` / `mongodb+srv://` URI 支持 | 中 |
| 2 | `sql/engines/tests.py` | 来源→基线 | 合并配套 URI 单测 | 低 |
| 3 | `common/authenticate/qiniu_sso.py` | 来源→基线 | 新增文件；默认关闭 | 高（认证） |
| 4 | `archery/settings.py` | 来源→基线 | 合并 7 个 SSO 配置项，默认 `False` | 中 |
| 5 | `archery/urls.py` | 来源→基线 | 合并 SSO 登录/回调路由 | 中 |
| 6 | `common/auth.py` | 来源→基线 | 合并 SSO 登出跳转 | 低 |
| 7 | `common/middleware/check_login_middleware.py` | 来源→基线 | 合并 SSO 免登/会话逻辑 | 高 |
| 8 | `common/templates/login.html` | 来源→基线 | 合并 SSO 登录按钮（受开关控制） | 低 |
| 9 | `common/templates/base.html` | 来源→基线 | 合并顶栏 SSO 入口（受开关控制） | 低 |
| 10 | `common/templates/config.html` | 来源→基线 | 合并 SSO 配置项展示 | 低 |
| 11 | `common/utils/const.py` | 来源→基线 | 合并 `QINIU_SSO` 认证方式枚举 | 低 |
| 12 | `sql/views.py` | 来源→基线 | 仅合并 `qiniu_sso_enabled` context 一行 | 低 |
| 13 | `sql/notify.py` | **基线→来源（不合并）** | 基线较新，保留基线；来源删除的 `workflow_content` 不引入 | 高（防回退） |
| 14 | `sql/test_notify.py` | **保留基线** | 与 #13 配套，不合并 | 中 |
| 15 | `sql/resource_permission.py` + 3 文件 | 无差异 | 不操作 | — |
| 16 | `docker-compose/docker-compose.yml` | 来源→基线 | 仅取干净编排骨架，去掉 `.env` 明文与产物 | 中（部署） |
| 17 | `docker-compose/archery/settings.py`、`soar.yaml`、inception `config.toml` | 来源→基线 | 取配置模板，密钥改为环境变量占位 | 中 |
| 18 | `docker-compose/archery/sql/migrations/*` | 来源→基线 | 评估是否与基线 migrations 冲突，必要时跳过 | 中 |

### 4.2 排除清单（不纳入合并）

```text
common/static/**                     静态资源噪声（换行/模式差异）
downloads/**  logs/**               运行产物
supervisord.pid  **/__pycache__/    临时文件
docker-compose/.env                  可能含明文密钥
*.origin  *.bak                      备份/草稿
src/plugins/{sqladvisor,soar,my2sql} 二进制插件（基线已存在）
resource_permission_apply.sql 等 4 文件  两边一致，无需操作
```

## 5. 架构 / 流程影响

```text
[登录链路] 用户请求 → check_login_middleware
  ├─ ENABLE_QINIU_SSO=False（默认）→ 完全走原有 LDAP/DingTalk/OIDC/CAS/账密，零影响
  └─ ENABLE_QINIU_SSO=True → 跳转 SSO → 回调校验 → 域名白名单 → 建/绑用户 → 原会话机制
     认证优先级：LDAP > DingTalk > OIDC > QINIU_SSO > CAS（只生效一个）

[查询链路] MongoDB 实例 host 形如 mongodb:// 或 mongodb+srv://
  └─ 新增 URI 解析分支；普通 host:port 行为不变

[审批通知] 保留基线 notify.py，不引入来源较旧版本
```

## 6. API / 数据 / 权限 / 兼容性影响

- **API**：新增 SSO 回调路由；现有 URL 不变。
- **数据**：SSO 用户复用现有 `auth_user` 与绑定表；无新增业务表。
- **权限**：SSO 不自动授予任何 `sql.*` 权限，用户权限仍由 Django 权限组控制；资源权限申请流程不变。
- **兼容性**：所有新能力默认关闭或仅在特定 host 格式触发，对现有用户透明。
- **迁移**：来源 `docker-compose/archery/sql/migrations/0001_initial.py` 与基线 migrations 可能冲突，需评估后再决定是否纳入。

## 7. 性能 / 可靠性 / 安全 / 可观测性

- **性能**：SSO 请求超时默认 5s（`QINIU_SSO_REQUEST_TIMEOUT`），不影响非 SSO 登录。
- **可靠性**：SSO 依赖外部 IdP，需配置降级（关闭开关即回退）。
- **安全**：`QINIU_SSO_SECRET` 必须走环境变量，禁止明文；域名白名单 `QINIU_SSO_ALLOWED_EMAIL_DOMAINS` 限制可登录邮箱；密钥不落盘、不进 diff。
- **可观测性**：SSO 登录成功/失败、MongoDB URI 解析失败需有日志；复用现有日志通道。

## 8. 发布分阶段计划 / 灰度 / 监控 / 回滚

| 阶段 | 内容 | 灰度 | 监控 | 回滚 |
|---|---|---|---|---|
| P1 | MongoDB URI 支持 | 内部实例验证 | 查询错误率、连接异常日志 |  revert 该批 commit |
| P2 | 七牛 SSO（默认关闭） | 先关闭上线，再小范围开启 | SSO 登录成功率、失败日志 | 开关置 False 即回退 |
| P3 | 通知确认保留基线 | 无行为变更 | 审批通知送达率 | 无需回滚 |
| P4 | 部署配置骨架 | 测试环境验证 | 容器健康检查 | revert 配置 |

**告警阈值**：SSO 登录失败率 > 5% 或 MongoDB 连接异常激增 → 暂停放量并回滚对应批次。

## 9. 失败场景 / 回滚 / 数据修复 / 应急

- SSO 回调失败 / IdP 不可达 → 开关关闭即回退账密登录。
- MongoDB URI 解析异常 → revert P1，恢复 host:port 配置。
- migrations 冲突 → 跳过该 migration，不执行。
- 数据修复：本方案无破坏性数据变更；如需回滚仅 revert 代码，无需改库。
- 应急联系人：待用户指定。

## 10. 测试计划

- `python manage.py check`
- `pytest sql/engines/tests.py`（MongoDB URI 单测）
- `pytest sql/test_notify.py`（通知回归，确认基线行为）
- SSO 场景：开关关闭时原有登录回归；开启时成功/失败/域名白名单/用户绑定（该批需补测试）
- 权限回归：菜单、申请、审核、资源组访问无越权
- 静态差异复核：合并后 18 个差异文件逐项核对方向

## 11. 验收标准

- [ ] 合并文件清单与第 4 节一致，排除清单无任何文件被误合入
- [ ] 资源权限申请功能未被改动（两边一致）
- [ ] 基线 `notify.py` 保持较新版本，未被来源覆盖
- [ ] SSO 默认关闭，原有登录零回归
- [ ] MongoDB URI 支持通过单测，普通 host 行为不变
- [ ] `manage.py check` 与相关 pytest 通过
- [ ] 提供增量部署、数据库迁移评估与回滚步骤

## 12. 开放问题 / 决策请求

1. **MongoDB URI 支持**是否为本需求要合并的功能？（来源侧是未提交改动，需确认是否属于期望范围）
2. **七牛 SSO**是否需要合并？若合并，是否接受“默认关闭 + 后续单独开启”的灰度策略？
3. **docker-compose 部署配置**是否纳入？建议只取干净骨架、排除 `.env` 与产物。
4. 是否同意采用方案 A 并按 P1→P4 分批执行？（已确认：方案 A）

**方案 A 已选定，但提案仍需明确 `accepted` / `approved` 原文才能生效。请回复 `accepted`，我才会创建 PR 并开始改代码。**
