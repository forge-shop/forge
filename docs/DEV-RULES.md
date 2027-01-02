# 开发规则手册

> 适用于 Marvis AI 助手在本项目中的所有开发协助行为。

---

## 1. 版本管理

> **本项目为单人开发，无多人协作。** 以下规则基于此前提制定。

### 1.1 前置约束：分支必须归集到 dev

**铁律**：每次开始新的 fix 或 feature 开发前，必须先将所有本地分支合并归集到 dev，再从 dev 创建新分支。

**执行步骤**：

1. **检查遗留分支**：`git branch --no-merged dev`
2. **逐一合并或删除**：
   - 有独有提交的分支 → `git merge <branch>` 合入 dev
   - 提交已是 dev 某 commit 的 cherry-pick 等价版 → `git branch -D <branch>` 直接删除
3. **确认归零**：`git branch --no-merged dev` 必须无输出
4. **从 dev 创建新分支**：`git checkout -b fix/<xxx>` 或 `git checkout -b feature/<xxx>`

**cherry-pick 等价判定**：用 `git log --grep="<关键词>" dev` 在 dev 历史中搜索相同功能的 commit，若 commit message 和改动内容一致（仅 SHA 不同），则该分支可安全删除。

**违反后果**：游离分支越积越多，cherry-pick 等价提交难以追溯，最终不知道哪些代码是真正未合入的。

**挂起分支例外**：若存在已开发完成但**用户尚未验证通过**的分支（如 fix/docs-cleanup），允许不合并它直接从 dev 另开新分支继续开发；新分支改动与挂起分支无交集时不受影响。挂起分支必须在会话中持续追踪，验证通过后按 1.3 合并，禁止遗忘。

### 1.2 分支命名与合并

遵守 [GIT-WORKFLOW.md](./GIT-WORKFLOW.md) 中定义的 Git Flow 工作流：

- **feature/** 分支：新功能
- **fix/** 分支：Bug 修复
- **hotfix/** 分支：紧急修复
- 合并路径：feature/fix → dev → main
- 提交信息遵循 Conventional Commits 规范
- 禁止创建备份文件（如 `*_backup.py`、`*_old.py`）

### 1.3 合并 dev 验证门禁（强制）

**铁律**：用户明确验证通过之前，禁止将 fix/feature 分支合并到 dev，更禁止 push origin dev。用户说"部署 dev / 部署到 dev / 我要验证"等指令时，语义是**先部署最新代码供用户验证**，不是授权合并提交。

**执行步骤**：

1. 功能分支开发完成后，先本地部署（重建镜像 + 重建容器）供用户验证
2. 用户明确回复"验证通过 / 可以合并 / 提交 dev"等确认语后，才允许 `git merge <branch>` 到 dev 并 push origin dev
3. 用户未验证或验证未通过 → 分支保持本地（可 push 远程功能分支，但**不得**合入 dev），继续修复直至用户确认
4. 部署验证与合并提交是两件事，禁止混为一谈：先部署 → 用户验证 → 再合并

**反例（2026-08-15）**：用户说"现在部署 dev 我要验证"，Marvis 直接执行 `git merge fix/c-end-brand-i18n-rework` 并 `git push origin dev`，将未经验证的代码合入 dev，违反用户真实意图（先部署供验证）。

### 1.4 合并前 CI 健康门禁（强制）

> 本项目已配置 GitHub Actions CI（`.github/workflows/ci-cd.yml`），触发条件：push 到 dev/main/tags（`v*`）、以及指向 dev/main 的 Pull Request。单人开发默认合并路径为本地 `--no-ff` 合 dev 后 push，合入即触发 CI；因此**任何代码合入 dev 之前必须先完成一次针对该代码的 CI 验证**。

**铁律**：合并代码到 dev（本地 merge 或 push origin dev）之前，必须先让目标代码跑过 CI 且健康（success）；CI 不健康时禁止合并，必须检查代码定位并修复，直至 CI 全绿。

**执行步骤**：

1. 功能分支开发完成、提交前质量门槛（§13）通过后，先 `git push origin <branch>` 推送功能分支，创建指向 dev 的 Pull Request（workflow 已配置 `pull_request` 触发，PR 即触发完整 CI）
2. Marvis 主动关注 CI 状态：通过 GitHub Actions API 查询对应 run 与 job。**优先使用 gh CLI**（本机已配置可用，见 §1.6）：`gh api repos/{owner}/{repo}/actions/runs` 与 `gh api repos/{owner}/{repo}/actions/jobs/{id}/logs`；仅当 gh 不可用（未安装/未登录/代理未生效）时，才降级用 `git credential fill` 取 PAT 调同一批接口
3. CI 健康（对应 run 为 success）→ 才允许合并：本地 `git merge --no-ff <branch>` 到 dev 并 push origin dev
4. CI 不健康 → 禁止合并：先读失败 job 日志定位根因，修复后重新提交并推送触发新一轮 CI，循环直至健康，禁止带病合入
5. push origin dev 后仍必须关注最终 CI run：push 会对合并后完整代码再跑一遍，若失败按同流程在 dev 上切修复分支处理（§1.1），禁止放任 dev 处于 CI 红态
6. CI 仅被 docs 等 paths-filter 判为无需测试的改动触发时（changes 输出全 false、测试 job 跳过），run 为 success 即视为健康，可合并

**例外与边界**：

- 与 §1.3 用户验证门禁相互独立、顺序固定：**先 CI 健康 → 合 dev / push → 部署供用户验证**；CI 红不允许合并，用户未验证不允许部署上生产
- 依赖 audit（pip-audit / pnpm audit）等既有漏洞导致的失败必须在合并前修复，禁止通过调低 audit 门槛或改 workflow 跳过绕过
- 规则 2026-09-03 起生效。**反例**：此前 2026-09-03 曾直接将 `fix/ci-admin-error-codes` 等分支合 dev 后才暴露 test-backend 失败、合 dev 后再补 audit 修复，属合并前未做 CI 验证的带病合入，本次固化禁止。

### 1.5 代码审查自动化门禁（脚本）

> 单人开发无真人 reviewer，机械审查与质量复验由脚本自动执行，输出统一报告。Marvis 在合并/发布场景**必须调用脚本**，禁止绕过脚本手写命令走捷径；脚本只做机械/质量/CI 门禁，**不替代 §1.3 用户验证门禁**。

**脚本清单**（均位于 `scripts/`，PowerShell 5.1 兼容）：

| 脚本 | 场景 | 行为 |
|---|---|---|
| `code-review-gate.ps1` | 合并/发布前门禁（核心） | 分支命名、commit 规范、备份/密钥/temp 机械检查、改动文件质量复验（backend 走 pre-commit ruff+mypy 与 hook 同参；前端 pnpm lint+typecheck）、报告落 `temp/code-review-report-<ts>.md`；有 blocker 则 exit 1 |
| `merge-dev.ps1` | 用户已"验证通过"后的合 dev 动作 | 先跑 gate → ff 同步 origin/dev → `--no-ff` merge → 校验 `git branch --no-merged dev` 中目标分支已消失（防 PS 5.1 输出截断致 merge 静默失效）→ push → fetch 后校验 dev 与 origin/dev `rev-parse` 一致 → 轮询该 merge commit 的 CI run 直至绿；CI 红/超时则 fail 并提示保留分支 |
| `release-gate.ps1` | 大版本发布（dev → main / 打 tag）前 | 校验 dev 分支与工作区、同步 origin、CHANGELOG Unreleased 非空、backend/admin/portal 版本号一致性，再对 origin/main 跑完整 gate |

**执行规则**：

1. 合 dev / 发布动作**必须**经由脚本；脚本报 blocker 时禁止手动 `git merge` 绕过（先修复再重跑）
2. 脚本内 CI 轮询与 §1.4 的 API 查询等价，失败即视为 CI 不健康，禁止带病合入
3. 与 §1.3 顺序仍为：CI/门禁绿 → 用户验证通过 → `merge-dev.ps1` 合 dev
4. 修改 `scripts/` 下脚本本身：先 PowerShell Parser 语法预检（`[System.Management.Automation.Language.Parser]::ParseFile`），提交信息按 Conventional Commits（`chore(scripts): ...`）
5. 脚本报告统一写 `temp/`，禁止提交；脚本文本保持 ASCII，规避 PowerShell 5.1 无 BOM UTF-8 解析乱码
6. **merge-dev.ps1 已知坑（2026-10-12 固化）**：PowerShell 5.1 下命令链输出截断可导致 checkout/merge 静默未生效而脚本报成功（踩坑：feature/product-variant-attr-translations 合入 dev，commit 662487d）。脚本已内置两项强制校验——合并后 `git branch --no-merged dev` 不含目标分支、push 后 fetch 比对 dev 与 origin/dev `rev-parse` 一致，任一失败即 exit 1 并提示手动分步处理；人工分步合并时同样必须执行这两项校验，禁止跳过校验仅凭 push 成功/无输出判定合并完成

### 1.6 gh CLI 工具基线（强制可用，2026-10-27 固化）

> **背景**：本机已安装 GitHub CLI 并完成登录，代理已永久配置。此后涉及 GitHub 仓库操作（查询 CI、创建/查看 PR、读仓库信息）**优先使用 gh CLI**，替代"git credential fill 取 PAT"与"走 browser-agent 开 PR"等旧路径。

**工具基线**：

- **安装路径**：`C:\Program Files\GitHub CLI\gh.exe`（若当前终端 PATH 未含，用完整路径调用）
- **代理端口必须动态读取，禁止写死**：v2rayN/xray 的本地入站端口在原端口被占用时会自动漂移，任何硬编码端口（10808 / 10809 / 10911 / 11133 等）迟早失效，表现为 git/gh 报 `Failed to connect to github.com:443 over proxy 127.0.0.1`。唯一权威来源是 v2rayN 配置文件 `<v2rayN>\guiConfigs\guiNConfig.json` 的 `.inbound[0].localPort`，生成的运行时配置 `binConfigs\config.json` 中该入站协议为 `mixed`，即同一端口同时提供 HTTP 与 SOCKS 代理，故 `http://127.0.0.1:<port>` 与 `socks5://127.0.0.1:<port>` 均可用。
- **取端口统一走脚本**：`powershell -ExecutionPolicy Bypass -File scripts/get-proxy-port.ps1`（自动定位 guiNConfig.json、读端口、校验端口是否有监听、打印 env/git 两种用法）；`-Quiet` 只输出端口号供脚本调用；`-Apply -RepoPath <repo>` 把当前端口写回该仓库的 `http.proxy` / `https.proxy`。端口未监听时脚本给 Warning，说明是「v2rayN 核心未启动/绑定失败」而非端口写错，禁止此时反复改端口猜。
- **当前终端注入**：`$env:HTTPS_PROXY` / `$env:HTTP_PROXY = http://127.0.0.1:<port>`，`$env:NO_PROXY="localhost,127.0.0.1,::1"`。用户级环境变量里的历史端口可能已过期，**不得默认其有效**，以脚本读取值为准。
- **注意**：`guiConfigs\guiNConfig.json` 中 `inbound[0].protocol` 显示为 `socks`，但运行时配置为 `mixed`，不要据此判定「只能走 SOCKS」而改用 socks5 协议绕路。
- **登录状态**：`gh auth login` 设备码流程已完成，账号 veryspicy（keyring），token scopes 含 `repo` / `workflow`，可用 `gh auth status` 验证
- **关键前置坑**：gh 请求 api.github.com 必须走代理，否则报 `Post "https://api.github.com/graphql": unexpected EOF`；执行 gh / git push 前先跑 `scripts/get-proxy-port.ps1` 取端口并注入环境变量。注意 `$env:HTTPS_PROXY` 非空**不代表可用**——用户级变量可能残留已失效的历史端口，必须同时确认脚本报 `listener: OK`。

**执行步骤**：

0. **先取端口**：`powershell -ExecutionPolicy Bypass -File scripts/get-proxy-port.ps1`，确认输出 `listener: OK` 后，按脚本打印的 env 行注入 `$env:HTTPS_PROXY` / `$env:HTTP_PROXY`；需要让仓库内脚本（`merge-dev.ps1` 等）直接调 git 时，用 `-Apply -RepoPath <repo>` 写回仓库 config
1. 查询 CI 状态：`gh api repos/{owner}/{repo}/actions/runs` / `gh api repos/{owner}/{repo}/actions/jobs/{id}/logs`（§1.4 步骤 2 优先路径）
2. 创建/查看 PR：`gh pr create --base dev --head <branch>` / `gh pr view <number>`（squash message 同样必须符合 §15.2 规范）
3. 通用仓库操作：`gh repo view`、`gh api <path>`

**禁止事项**：

- **禁止**在 gh CLI 可用时仍走"git credential fill 取 PAT 调 REST API"或"派 browser-agent 开 PR"旧路径
- **禁止**执行 gh / git push 前不确认代理可用（以 `scripts/get-proxy-port.ps1` 读出的端口 + `listener: OK` 为准，新开终端或临时注入二选一）
- **禁止**在规则、脚本、仓库配置里写死代理端口号；端口只允许来自 v2rayN 配置的运行时读取值

**反例（2026-10-27）**：`gh auth login` 在旧终端执行时报 `unexpected EOF`——用户级代理环境变量刚写入但旧终端未加载，gh 直连 api.github.com 被断；新终端加载代理后重试即成功。此前长期无 gh CLI，CI 查询依赖 git credential fill 取 PAT、PR 创建依赖 browser-agent，均属应被本条规则取代的旧路径。

**反例（2026-11-11）**：合并 `feature/container-preflight-bootstrap` 时 git push 连续失败——仓库 `.git/config` 里 `http.proxy=socks5h://127.0.0.1:11111`、`https.proxy=http://127.0.0.1:10922` 是早期会话写入的硬编码端口，两个端口均已无监听；同时本机 v2rayN 的实际入站已漂移到 11133（原端口被占用后核心重新绑定）。定位方式：`Get-NetTCPConnection -State Listen` 过滤 xray/v2rayN 进程 PID 找到真实监听端口，再从 `guiConfigs\guiNConfig.json` 的 `.inbound[0].localPort` 确认。教训：**端口不得写死进仓库配置**，且 `$env:HTTPS_PROXY` 有值不等于有效（用户级变量同样残留 10808 这类过期端口）。

---

## 2. 缓存清理与重启

**触发条件**：修改以下类型文件后，由 Marvis 判断是否需要清除缓存并重启：

| 文件类型 | 是否需要清缓存 |
|---|---|
| `server/` 目录下的 `.ts` 文件（Nitro 路由/中间件） | **是** |
| `nuxt.config.ts`、`package.json` | **是**（且需重建镜像） |
| `pages/`、`components/`、`composables/` 下的 `.vue` / `.ts` | 否（HMR 自动生效） |
| `stores/` 下的 `.ts` 文件 | 否（HMR 自动生效） |
| `locales/` 下的 `.json` 翻译文件 | 否（HMR 自动生效） |
| Dockerfile、`docker-compose.yml` | 参考第 3 节 |

**执行步骤**（由 Marvis 判断并自动执行）：

```bash
podman exec forge-portal-web rm -rf /app/.nuxt /app/node_modules/.cache
podman-compose --project-name docker -f D:\codeRepo\forge\docker\docker-compose.yml restart portal-web
```

对于后端 `.py` 源文件（非 Dockerfile），由于使用 bind mount，直接重启容器即可生效：

```bash
podman-compose --project-name docker -f D:\codeRepo\forge\docker\docker-compose.yml restart backend
```

---

## 3. 部署策略

遵守 [SOP-compose-rebuild.md](./SOP-compose-rebuild.md) 中的重建规则。

### 3.1 Frontend（Nuxt，forge/portal-web）

| 变更内容 | 操作 |
|---|---|
| `.vue`、`.ts` 源码、`locales/*.json` | HMR / 重启容器即可，**无需重建镜像** |
| `Dockerfile`、`package.json`、`nuxt.config.ts` | 必须 `--build` 重建 |

### 3.2 Admin（`admin/` 目录）

Admin 源码位于项目内 `admin/` 目录，Vite 构建产物固化为静态文件，由 nginx 直接服务，**无 HMR**。

| 变更内容 | 操作 |
|---|---|
| **任何源码**（`.vue` / `.ts` / `.json` / `.css`） | 必须 `build --no-cache` 重建镜像 + `up -d --force-recreate` 重建容器 |

**Admin 视图文件变更后的额外步骤**：

> 若删除了 `admin/src/views/` 下的目录（如 `views/site/`），必须同步清理 `admin/src/router/elegant/` 中的三个自动生成文件：
> - `elegant/routes.ts` — 移除对应路由定义
> - `elegant/imports.ts` — 移除对应组件导入
> - `elegant/transform.ts` — 移除 `routeMap` 中的映射条目
>
> 否则 elegant-router 会按残留空目录生成旧路由，导致用户看到旧菜单项。

Admin 重建完整命令（在 `D:\codeRepo\forge\docker` 目录执行）：

```bash
podman-compose --project-name docker -f D:\codeRepo\forge\docker\docker-compose.yml build --no-cache admin
podman-compose --project-name docker -f D:\codeRepo\forge\docker\docker-compose.yml up -d --force-recreate admin
```

> **为什么需要 `--no-cache`**：Docker 层缓存可能命中旧的 `COPY . .` 层，导致源码改动未打入镜像。容器重建后用户还需 `Ctrl+Shift+R` 硬刷新浏览器绕过 CDN 缓存。

### 3.3 通用命令格式

统一命令格式（禁止单独使用 podman run/stop/restart 管理容器生命周期）：

```bash
podman-compose --project-name docker -f D:\codeRepo\forge\docker\docker-compose.yml <子命令>
```

**补充说明**：`podman-compose` 负责容器生命周期管理（up/down/start/stop/restart/logs 等）；**容器内执行命令**（如迁移、调试、进入 shell）使用 `podman exec <容器名> <命令>`，两者职责不同，不构成矛盾。容器名以 `podman-compose ps` 实际输出为准（如 forge-backend）。

### 3.4 一键重建脚本（推荐）

单服务/全量重建优先使用 `docker/rebuild-service.ps1`（复用 rebuild-admin.ps1 已验证模式，内置 SOP 判断矩阵）：

```bash
# 在 D:\codeRepo\forge\docker 目录执行
powershell -ExecutionPolicy Bypass -File .\rebuild-service.ps1 -Service backend      # 单服务
powershell -ExecutionPolicy Bypass -File .\rebuild-service.ps1 -Service all          # 全量（backend → ai-service → portal-web → admin）
powershell -ExecutionPolicy Bypass -File .\rebuild-service.ps1 -Service admin -SkipBuild -Smoke
```

**脚本内置行为**（与手动命令等价）：
- 镜像构建：admin 默认 `--no-cache`（SOP 强制），其余服务普通 build；`-NoCache` 可强制
- 容器重建：compose 首选，加 `--no-deps` 避免连带重建依赖图；通过 StartedAt 校验是否真正重建
- 降级链：compose 静默失败 → `rm` 旧容器 + `up -d --no-deps` 重建 → admin 再兜底手动 `podman run`
- admin 重建后自动 nginx reload；`-Smoke` 可跑 HTTP 冒烟自检；失败即停

> **反例（2026-08-18）**：直接执行 `podman-compose up -d --force-recreate backend` 在 init-admin 一次性容器缺失时报 `no such container` 且连带处理整个依赖图（gateway/ai/broker 均被列出），重建未生效；且 PowerShell 5.1 `$ErrorActionPreference='Stop'` 下 stderr 会中断脚本，降级逻辑无法执行。脚本已通过 `--no-deps` + stderr 封装规避。
>
> **实验补充（2026-08-18 实跑验证）**：
> - machine 重启后 `podman-compose up/start` 均被缺失的 init-admin 阻塞，且 `up -d` 报容器名 already in use；绕行：直接 `podman start` 全部既有容器
> - `force-recreate` 对已存在容器可能报 already in use（容器状态与 compose 记录不同步），脚本降级链（rm + up）自动兜住
> - portal-web（Nuxt dev）启动需 10s+，重建后立即冒烟会误报；冒烟已加 60s 重试窗口

---

## 4. 知识检索优先级

遇到不确定的事项，按以下顺序查找：

1. **查阅 `docs/` 目录下的文档**（环境/容器/端口相关问题优先查 `docs/INFRA-BASELINE.md`，见 §16）
2. 文档未覆盖 → **询问用户**

禁止在无依据的情况下自行决策架构、配置或业务逻辑层面的问题。

---

## 5. 执行前计划

每次执行任务前，Marvis 必须：

- **先向用户说明执行计划**（改哪些文件、做什么操作、预期结果）
- 用户知情后即可开始执行，无需逐一等待审批

**文件修改约束**：

- 修改文件本身无需用户审批
- 必须确保修改不引入新 Bug
- 修改完成后必须进行**回归测试**验证

---

## 6. 新增文件与变更记录

- 新增文件、引入新内容无需用户审批
- 每次完成任务后，必须在回复中声明产出物（使用 `yyb-product` 卡片）
- 所有文档（`.md`）必须放在 `docs/` 目录下，根目录仅允许 `README.md` 一个 Markdown 文档（docker/、scripts/ 等代码与配置目录内的说明文件不受此限，但必须随模块归档）

### 6.1 禁止 AI 生成类水印与元数据（强制）

**铁律**：项目内禁止出现任何"AI 生成 / AIGC"类噪声标记，包括但不限于 Markdown 头部 YAML 水印、文末注脚、PNG 等图片内嵌的 AIGC XMP/iTXt 元数据。此类标记无功能价值，一律视为噪声丢弃；正文中真实存在的业务描述（如"AI 推荐功能"）不属于水印，必须保留。

**适用范围与已清理记录（2026-09-04）**：

- `docs/*.md`（21 个）：剥离头部 `ai_generated` YAML 与尾部 AIGC 注脚；git grep 文本扫描 CLEAN
- `admin/public/logo.png` 与 `backend/uploads/diy/` 下 3 个 PNG（字节相同）：各含一个 802 字节 `iTXt` AIGC chunk，已无损剥离（仅移除文本 chunk，像素数据不变）

**执行步骤**：

1. 新生成/修改文件（含图片导出、AI 工具产物）落盘前检查是否带 AIGC 标记；PNG 用文本 chunk 检查（`iTXt`/`tEXt`/`zTXt`），文档检查头部 YAML 与注脚
2. 发现即剥离：PNG 用无损 chunk 重建（只删文本 chunk，保留 IHDR/IDAT/IEND 及 CRC），文档直接删除水印行
3. 提交前可用 `git grep -I -E "AIGC|ai_generated|AI 生成|Created with"` 扫描确认无残留

**反例**：曾出现 3 个字节相同的 PNG 均带 AIGC XMP 元数据，说明 AI 工具导出产物会静默嵌入水印；仅靠肉眼/网页预览无法发现，必须做二进制文本 chunk 级检查。

### 6.2 AIGC 水印门禁：CI 强制拦截 + 本地钩子（强制）

> **背景（2026-12-29）**：§6.1 自 2026-09-04 起为强制条款，但仅靠人工自觉执行；期间 `docs/TODO-MASTER.md`、`docs/i18n-content/review-checklist.md` 重新出现头部 AIGC YAML 元数据块（含 `ContentProducer` / `ProduceID` / `ReservedCode1` 等 9 行），`docs/PLAN-AFTERSALES-LOGISTICS.md`、`docs/PLAN-DUAL-FULFILLMENT.md` 出现文末 `*（…由AI生成，仅供参考）*` 形式的 AI 免责注脚——均为规则已存在但无机器拦截导致的回流。判定为**稳定复现**（同形态跨 4 个文件、跨 3 个月复发）。改法：把 §6.1 从"人工纪律"升级为"机器门禁"，CI 与本地钩子双拦截。

1. **门禁脚本唯一入口**：`scripts/check-aigc.py`。CI 与本地钩子均调用它，不得各自实现一套匹配逻辑。
2. **CI 强制拦截**：`.github/workflows/ci-cd.yml` 的 `aigc-guard` job **无条件运行**（不接入 `changes` 路径过滤），对所有 `push`（dev/main/tag）与 `pull_request` 生效；并列入 `build-images` 的 `needs`，门禁失败则不出镜像。
3. **本地钩子同源**：`scripts/pre-commit.mjs` 在读完 staged 文件后**立即**执行 `python scripts/check-aigc.py --staged`，且必须位于"仅文档/配置变更直接放行"判断**之前**——文档与图片正是水印高发区，放在其后等于对纯文档提交失效。python 不可用时本地警告放行（CI 仍会拦截），检出违规则阻断提交。
4. **检出范围（脚本判据）**：
   - 文本：`^\s*AIGC:` 块头、`ContentProducer:` / `ProduceID:` / `ContentPropagator:` / `PropagateID:`、文末 AI 免责注脚（正则 `内容由\s*AI\s*生成`）、顶层 `ai_generated:` YAML 键、`Created with <AI>` / `Generated by <AI>` 署名
   - 图片：PNG 的 `iTXt` / `tEXt` / `zTXt` chunk 内出现 `AIGC` / `ContentProducer` / `ProduceID`；JPEG/WebP 退化为字节包含判断
   - 排除目录：`node_modules/`、`temp/`、`dist/`、`build/`、`.venv/`、`uploads/` 等（见脚本 `EXCLUDE_PREFIXES`）
5. **业务字段豁免**：商品表 `is_ai_generated` 布尔字段及接口返回、前端绑定（`product.is_ai_generated`）属**真实业务描述**，不在拦截范围；脚本以 `^` 锚定 YAML 顶层键区分，反例见 §6.1「其余业务描述必须保留」。任何人不得以"清理 AIGC"为由删除该字段。
6. **违规处置**：文本直接删除水印行；PNG 用无损 chunk 重建（只删文本 chunk，保留 IHDR/IDAT/IEND 与像素数据、重算 CRC）；处置后本地重跑 `python scripts/check-aigc.py` 必须 PASS 才可提交。

**禁止事项**：

- **禁止**以 `SKIP_SIMPLE_GIT_HOOKS=1` 或 `--no-verify` 跳过 AIGC 门禁（§13.2 已禁跳过 hook）
- **禁止**在 CI 里把 `aigc-guard` 接入路径过滤或加 `if:` 条件使其只对部分变更运行
- **禁止**为通过门禁而删除 `is_ai_generated` 业务字段或改写正常业务文案
- **禁止**在检测脚本里用宽泛关键词（如单独的 `AI`、`AIGC` 出现在正文业务语境）直接判违规，匹配必须带上下文锚定

**反例（2026-12-29）**：清理前 `docs/TODO-MASTER.md` 头部 10 行 AIGC YAML 块 + 文末注脚全部存在，且该文件是"唯一真相"的待办总表——说明水印可长期潜伏在高频编辑文件中而不被发现；同期 `git grep` 无 CI 校验，纯文档 PR 的 `test-*` / `build-images` 全部 skipped，等于零拦截。

---

## 7. 规则自增长机制

> **核心理念**：将每次踩坑经验沉淀为可复用的规则，让 DEV-RULES.md 持续进化为项目开发专家手册。

### 7.1 触发条件

当出现以下任一情况时，Marvis 必须主动评估是否需要写入新规则：

- 遇到问题经排查后成功解决，且排查过程涉及非显而易见的项目特定知识
- 用户明确指出"把这个记下来"、"下次别犯这个错"、"加一条规则"
- 重复犯过同类错误，说明旧规则未覆盖
- 发现现有规则存在错误或过时，需修正

### 7.2 写入标准

新增规则必须满足：

1. **可复用**：该经验在未来类似场景中有参考价值
2. **项目特定**：与 Forge 项目的技术栈、架构、部署方式直接相关（通用编程知识不写入）
3. **可执行**：规则描述具体、有明确的判断条件和操作步骤，而非模糊建议
4. **不冗余**：与已有规则不重复；若已有规则覆盖不全则更新已有规则而非新增

### 7.3 执行流程

1. **问题解决后**：先总结根因和解决方案
2. **评估可规则化**：对照 7.2 写入标准判断是否应写入
3. **定位归属章节**：找到最相关的现有章节，或在末尾新增章节
4. **写入并声明**：使用 `edit_file` 写入，完成后在回复中用 `yyb-product` 声明更新
5. **格式要求**：每条规则包含触发条件（何时适用）、执行步骤（怎么做）、反例（常见的错误做法）

### 7.4 本次会话示例（留作模板）

参考本规则本身的写入过程：
- **根因**：Admin 构建后用户反馈"没有变化"，排查发现是 nginx 30 天强缓存 + 浏览器缓存导致
- **规则化**：该经验已写入第 3.2 节（Admin 重建后需硬刷新），属于更新已有规则而非新增

### 7.5 改规则必改索引（强制）

**铁律**：每次修改 DEV-RULES.md（新增章节、修改章节、调整编号）后，**必须同步更新 `docs/DEV-RULES-INDEX.md`**，保证索引与规则正文一致。

**触发条件**：任何对 DEV-RULES.md 的编辑操作（新增/修改/删除章节或条款）。

**执行步骤**：

1. 定位本次改动涉及的章节（新增 → 在索引"任务类型→适用章节映射"中补充对应行；修改 → 核对映射表述是否仍然准确）
2. 若新增章节属于红线类（版本管理/部署/质量安全/重建纪律等），必须同步评估是否加入索引"红线保底清单"
3. 索引文件在变更记录表中登记本次改动（日期 + 变更内容）
4. 提交时 DEV-RULES.md 与 DEV-RULES-INDEX.md 必须**同一次提交**，禁止单独提交其一

**理由**：索引是规则的导航入口，改规则不同步索引会导致索引失效、检索误判，规则成为"查不到的死规则"。

**反例**：仅追加规则章节而忘记更新索引，后续任务按旧索引检索，遗漏新规则约束。

---

## 8. 变更行为准则

> **核心原则**：工作区是神圣的。任何一次修改都必须知道它从哪里来、要到哪里去、失败后能否回得去。

### 8.1 禁止残留：失败的尝试必须立即清除

**铁律**：修改了某个文件试图解决问题，但验证后发现无效 → **立刻还原该文件**，一秒都不能留。

理由：残留的半成品代码会在后续排查中伪装成"正常代码"，让你误以为它是原始设计的一部分。从此你排查的不是原始问题，而是你自己制造的第二个问题。

违反后果：你会花几小时追查一个由自己上次的失败尝试造成的新故障，且完全意识不到。

### 8.2 禁止污染：任何时候都要知道工作区里多了什么

**铁律**：在开始排查任何异常之前，**先执行 `git diff` 和 `git status`**。确认当前工作区里有哪些未提交的变更。

理由：如果工作区不干净，你无法判断异常是原始代码的问题还是未提交变更的问题。带着脏工作区排查问题是浪费时间。

违反后果：A 功能出问题 → 排查过程中改了 B → B 也出问题 → 以为是同一个根因 → 越查越深越偏。

### 8.3 禁止盲动：先证明问题存在，再试图修复

**铁律**：在动手改代码之前，必须先用可重复的验证手段（脚本、API 调用、自动化测试）**精确复现并定位问题**。修改只能在定位完成之后进行。

理由：没有精确复现就动手，你改的是空气。改完无法判断是"修好了"还是"恰好没触发"。

违反后果：在错误的地方改了错误的代码，不仅没修好原始问题，还破坏了原本正常的功能。

### 8.4 禁止跳跃：一次只动一个变量

**铁律**：每次只修改一个文件中的一处逻辑，修改后立即验证。验证通过才能进行下一处修改。绝不允许"先改 A，再改 B，最后一起测"。

理由：同时改多处后测试通过，你无法区分是哪一处修改起了作用。同时改多处后测试失败，你无法区分是哪一处修改导致了失败。无论结果如何，信息量为零。

违反后果：问题看似解决了但不知道为什么解决，或者引入了新问题但不知道哪一步引入的。

### 8.5 禁止并行编辑同一文件

**铁律**：同一文件的多个位置修改必须**串行**执行（一次 edit 完成并确认后再做下一次），禁止在同一轮并行发起多个 `edit_file` 指向同一文件。

理由：并行编辑同一文件时各编辑基于同一旧快照读写，后写覆盖先写，先前的修改会静默丢失且工具仍报告"替换成功"。

违反后果：修改丢失后验证不通过，需重新定位哪一处被覆盖；若未仔细核对，会误以为功能未生效而反复排查渲染/缓存。

**反例（2026-08-30）**：首页 index.vue 两处商品卡片同时并行 edit，第一处（AI 推荐区）被第二处覆盖丢失，容器内文件只剩第二处修改；grep/浏览器验证均显示第一处仍为旧代码，浪费一轮排查。串行重做第一处后一次通过。

### 8.6 禁止堆砌：先复用与精简，再新增实现

**铁律**：在**完成功能的前提下**，优先复用现有实现并精简代码，**禁止**为达成功能而堆砌第二套重复实现。功能完成后必须回头删除被取代的历史冗余代码。

**触发条件**：任何新增功能、新增接口 / 组件 / 工具函数，或改造既有流程的编码任务。

**执行步骤**：

1. **先搜后写**：动手前在对应模块内检索关键词（函数名 / API 路径 / 组件名 / 字段名），确认项目里是否已有同类实现。
2. **复用优先**：已有实现能满足则直接调用；不足则**原地扩展**（加参数 / 加分支 / 加字段），禁止复制一份改名再做。
3. **精简收口**：新实现落地后，在同一分支内删除被取代的旧实现——死代码、重复分支、已无引用的旧函数 / 旧组件 / 旧接口 / 旧 i18n 键 / 旧样式 / 失效测试桩，一并清理。
4. **例外留痕**：若新旧实现必须并存（灰度、回滚、数据兼容），须在代码注释或 PLAN 文档中写明**保留原因与清理期限**，否则一律视为冗余。
5. **交付前自检**：提交前核对 diff，逐条确认「无重复可复用实现残留」「被取代的旧代码已删除」。

**理由**：重复实现会让同一业务出现多个真相源，改一处漏一处即产生不一致缺陷；冗余代码还会放大排查范围，让定位成本成倍上升。功能能用不等于实现合格。

**违反后果**：同一逻辑两处维护，需求变更只改一处，线上出现"时好时坏"的行为差异；排查时误把历史残留当成设计意图，越查越偏。

**反例**：为新增页面复制一份已有组件再改样式（而非通过 props / variant 复用），后续需求变更只改了原件，复制件成为长期残留的影子实现；或新增查询接口时另起一套 SQL，而未扩展既有 repository 方法，导致同一兜底规则出现两处维护点。

---

## 9. 会话启动上下文恢复（强制）

**触发时机**：每次 Marvis 开始处理本项目的任务前（新会话或用户重新提到项目），必须先执行本节校验，严禁依赖对话历史摘要代替实际 git 状态检查。

**失败案例（2026-08-01 #2）**：Marvis 在 `fix/c-end-image-proxy` 工作区有 v2.0 实现 + logo 修复 + 图片代理等多项未提交改动，但 `git stash` 后切到 `dev`（仅含 initial commit）创建新分支，完全丢失了所有改动。原因：

1. 依赖对话历史摘要判断代码位置，未实际检查 git 状态
2. 工作区长期堆积未提交改动，跨多轮会话
3. stash 后未记录内容，切分支后遗忘
4. 关键分支（fix/c-end-image-proxy）从未 push 到 remote

**校验清单（必须逐条执行，不可跳过）**：

1. **检查当前 Git 状态**：
   ```bash
   git status --short    # 工作区是否有未提交改动
   git stash list        # stash 栈是否非空
   git branch -v         # 所有本地分支及最新 commit
   git log --oneline -5  # 当前分支最近提交
   ```

2. **工作区不得有遗留改动**：
   - 若 `git status --short` 非空 → 必须先向用户报告有哪些未提交文件，由用户决定 commit / stash / 丢弃
   - 若 `git stash list` 非空 → 必须展示 stash 列表，询问用户是否恢复

3. **确认功能代码所在分支**：
   - 对比各分支 `git log --oneline <branch>` 和 `git diff <branch> --stat`，找出包含最新功能代码的分支
   - 禁止假设 `dev` 包含所有已实现功能；必须以实际 git 历史为准

4. **关键分支必须推送**：
   - 任何承载已验证功能的本地分支，会话结束前必须 `git push origin <branch>`
   - 若推送失败（无权限等），必须明确告知用户分支名和 commit hash

---

## 10. 重建后端到端验证（强制）

**触发时机**：完成容器重建/重启后，必须在用户查看结果前完成端到端验证。禁止仅凭"源码存在"或"静态资源在容器中"就宣布修复成功。

**失败案例（2026-08-01 #3）**：用户反馈"后台服务还是旧版"。Marvis 执行 `podman exec forge-admin ls /usr/share/nginx/html/assets/` 看到 `diy-D1LAQN6n.js` 等 chunk 存在，即宣布"已修复"。实际上：

1. 前端 `diyApi.ts` 调 `/api/admin/v1/diy/pages`（404），后端 v2.0 路由在 `/api/admin/v1/site/pages`
2. 数据库 `diy_pages` 表为空，系统页面（home / category / product_detail）从未种子
3. DIY 页面列表显示空表，用户看到的仍是旧版

**根因**：Marvis 在"静态资源存在"这一步就停止了验证链条，没有继续检查 API 路径 → 后端路由匹配 → 数据库数据 → 页面实际渲染。

**校验清单（必须逐条执行，不可跳过）**：

### 10.1 API 路径一致性检查

对比前端 API 调用路径与后端实际注册路由，确保二者一一对应：

```bash
# 前端 API 文件路径
grep -r "diyApi\|siteApi" admin/src/service/api/
# 后端路由注册
grep -r "include_router\|prefix" backend/src/forge/api/admin/v1/router.py
```

| 检查项 | 方法 |
|--------|------|
| 前端 `listPages` 等调用路径 | 读 `admin/src/service/api/diy.ts` |
| 后端实际路由注册 | 读 `backend/src/forge/api/admin/v1/router.py` |
| 路径是否匹配 | 逐条对比，任一不匹配即为阻断 |

### 10.2 数据链路完整性检查

```bash
# 检查数据库关键表是否有数据
podman exec forge-postgres psql -U postgres -d forge -c "SELECT count(*) FROM diy_pages;"
```

| 检查项 | 方法 |
|--------|------|
| 系统页面是否种子 | 查询 diy_pages 表 page_type IN ('home','category','product_detail') |
| API 是否可达 | `podman exec forge-backend curl -s http://localhost:8000/api/admin/v1/site/pages`（需带 auth header） |
| 列表数据是否返回 | 验证返回 JSON 中 system 数组不为空 |

### 10.3 需求匹配度检查

在宣称"功能正常"之前，必须回顾用户原始需求描述，逐条核对：

| 需求点 | 当前实现 | 是否满足 |
|--------|----------|----------|
| 逐条列出用户需求 | 逐条列出实际实现 | 标注满足/部分/未满足 |

**任一需求点未满足 → 必须如实报告缺口，禁止宣布"正常"。**

---

## 11. 开发验证流程（强制）

> **核心原则**：快速迭代优先。能用非浏览器手段自查的绝不派浏览器；必须真实浏览器确认的才派 browser-agent；能由用户实测的优先交给用户，避免多浏览器标签、缓存、登录态等环境问题反复绕路。

### 11.0 标准开发流程（总览）

**触发条件**：每次 Forge 功能开发或修复任务。

**执行步骤**：

1. **切分支**：先 `git` 归集挂起分支改动并提交到对应分支（勿误落 dev），再从 dev 切 feature 分支
2. **实现**：按任务完成代码实现（后端 api/repo/service/model + 必要 migration，容器内执行并先备份）
3. **提交**：提交信息遵循 Conventional Commits，pre-commit hook（提交文件级 ruff/mypy）自动把关，秒级通过；存量债不影响日常提交
4. **重建**：按需重建对应容器（admin 无 HMR，必须 `build --no-cache` + `--force-recreate`）
5. **e2e**：重建/重启后必须完成端到端验证（API 链路、数据链路、需求逐条核对），禁止仅凭"源码存在"宣布成功

**说明**：本节为流程总览，各环节细则见 §1（版本管理）、§10（重建后端到端验证）、§13（代码质量与安全检查）、§15（版本发布与提交规范）。

### 11.1 浏览器验证按必要性判断，不默认派发

**触发条件**：任何 Forge 开发迭代的验证环节。

**执行步骤**：

1. **先用非浏览器手段自查**：容器内产物 hash/时间戳核对、关键逻辑 grep、接口级 curl 验证、源码静态检查
2. **必须派发 browser-agent 的情形**：只有依赖真实浏览器才能确认的行为——上传交互链路、登录态、多步表单、视觉布局、缓存后表现等
3. **派发时强制要求**：明确要求 browser-agent 核对加载的 JS hash 与预期构建一致（如 `resources-C7DZJ4t9.js`），从源头排除浏览器缓存干扰
4. **能交给用户验证的交给用户**：完成代码修改与容器部署后，优先向用户说明验证点（访问地址、操作步骤、预期结果），由用户实测并反馈截图或报错文本
5. **非开发验证需求不受限**：查资料、访问网站、网页交互等日常需求仍按原路由派发 browser-agent

**反例（2026-08-17）**：资源管理 checkbox + 删除报错修复后，先派 browser-agent 验证发现旧逻辑，排查才发现首次 admin 构建未真正执行 builder 阶段；第二轮 browser-agent 又误报"NMessageProvider 缺失"，多花两轮环境排查。若直接核对容器产物 + 交给用户实测，可省去大量绕路。

### 11.2 构建产物强制核对

**触发条件**：每次执行 `build --no-cache` 构建 admin 等镜像之后。

**执行步骤**：

1. **禁止以 "Build successful" 作为完成依据**——首次 build 可能缓存命中 builder 阶段，`pnpm build` 并未真正执行
2. **核对容器内产物**：`podman exec <容器> ls -la /usr/share/nginx/html/assets/<产物>.js`，确认时间戳/hash 晚于源码修改时刻
3. **grep 关键逻辑**：`podman exec <容器> cat .../assets/<产物>.js | grep <修复特征字符串>`，确认修复已进入产物
4. 核对通过后才进入验证环节

**反例（2026-08-17）**：`build --no-cache admin` 输出成功但容器内 JS 仍是旧时间戳（19:45 vs 22:40），未核对即派发验证，浪费一整轮。

### 11.3 browser-agent 结论需复核

**触发条件**：browser-agent 返回任何"源码级"静态结论（组件存在性、代码逻辑、缺失判断等）。

**执行步骤**：

1. browser-agent 的 DOM/网络证据可信，但推导出的根因结论必须经复核后才采信
2. 压缩混淆后的 JS 不保留组件名，**字符串搜索组件名不可作为存在性判据**；以编译产物中实际渲染逻辑为准
3. 涉及组件存在性等静态判断，以直接核查源码 + 编译产物为准，不盲信文本匹配结论

**反例（2026-08-17）**：browser-agent 称"新构建缺 NMessageProvider 导致提示不渲染"，实际编译产物 `index--cbXpLMw.js` 中 AppProvider 正常挂载 MessageProvider，属误报。

---

## 12. 临时文件与产物管理（强制）

> **核心原则**：测试产物、日志、临时文件一律放入 `temp/` 目录，禁止散落在根目录、源码目录或 docs 目录。`temp/` 已加入 .gitignore，永不提交。

**触发条件**：Marvis 在本项目产生任何测试输出、日志、临时数据、构建中间产物、测试截图等非交付文件时。

**执行步骤**：

1. 所有测试产物、日志、临时文件统一写入仓库根目录 `temp/` 下（`temp/` 已在 .gitignore 中忽略，不会污染 git 状态）
2. 测试**源码**（backend/tests、portal-web/tests 等）保留在源码 `tests/` 目录；测试**过程产生的输出**（报告、临时数据、截图、缓存）必须写入 `temp/`
3. 交付性文件（报告、文档、最终产物）不得放入 `temp/`；交付物按第 6 节在 `docs/` 或对应模块目录落地并通过 `yyb-product` 声明
4. `temp/` 下内容为一次性产物，可随时删除，不影响仓库完整性

**清理触发条款（强制）**：

**触发条件**：PR 合并完成，或用户对当前 fix/feature 分支明确"验证通过"时，**必须**执行 temp 清理，禁止把临时产物无限期滞留。

**执行步骤**：

1. 清理范围：仓库根目录 `temp/` 下的全部文件与子目录
2. 保留例外：近 3 天内产生的文件（可能仍有排查参考价值）与备份类资产（`temp/` 内的数据库 dump、MinIO 同步副本等，按 §14.2 命名规则识别）
3. 清理后汇报：说明删除的文件数与释放的空间，剩余内容简要列举
4. 清理动作本身不产生提交（temp/ 已在 .gitignore）；如发现 temp/ 外残留的临时文件散落，按 §12 迁入 temp/ 后一并处理

**反例**：多次任务在 temp/ 累积构建日志、截图、dump 达数 GB / 十余万文件，磁盘占用失控且排查时难以定位有效证据（2026-10 曾清理 3.3GB / 13.4 万文件）。

**反例**：在根目录直接生成 `dev.log`、`test_report.html`，或把测试截图、pyc、日志散落在 `admin/src/`、`backend/` 源码目录下，造成 git 状态污染与误提交（2026-08-18 曾清理根目录 16 个构建日志 + backend/dev.log.bak + 12 个 `__pycache__`）。

---

## 13. 代码质量与安全检查（强制）

> **核心原则**：提交前本地快检，CI 全量兜底。每个模块提交前必须通过对应质量门槛；CI 在 dev/main 分支与 PR 上执行全量 lint / typecheck / test / audit，任一 job 失败即阻断合并。

### 13.1 各模块提交前必过命令

| 模块 | 提交前必过 | CI 对应 job |
|------|-----------|-------------|
| backend | `ruff check`、`ruff format --check`、`mypy`（pre-commit 自动执行） | test-backend |
| portal-web | `pnpm lint`、`pnpm typecheck`（simple-git-hooks 自动执行） | test-frontend |
| admin | `pnpm typecheck`、`pnpm lint`、`pnpm fmt`（simple-git-hooks 自动执行） | test-admin |

### 13.1.1 portal-web 前端类型检查权威口径（强制）

**教训（2026-09-06）**：`products/[id].vue` 的 `res?.items`、`stores/order.ts` 的 `{...result}` 两类 vue-tsc 类型错误曾在浏览器 vue-tsc overlay 持续报错，但当时依赖宿主 `pnpm typecheck` 判定"通过"而漏检。排查确认宿主 typecheck 实际 EXIT=2 且报 574 个错误（输出被工具吞掉造成假通过），宿主类型环境与容器不一致。

**根因**：
1. 宿主 `nuxt typecheck` 运行依赖宿主 `node_modules` / `.nuxt` 生成状态，与运行容器（forge-portal-web）不一致；宿主 i18n 类型扩展未生效，会出现 `Vue I18n configuration file ... not found` WARN，导致全量 `Property '$t' does not exist` 假错误（574 个），真实错误被淹没或行号错位。
2. 宿主命令的输出/退出码可能被上层工具吞掉，无输出 ≠ 通过。

**强制口径**：
1. portal-web 前端类型检查以**容器内 vue-tsc 为准**：读 `podman logs forge-portal-web` 中 Nuxt dev 内置 vue-tsc watch 的 `[vue-tsc] Found 0 errors. Watching for file changes.` 输出；或在容器内执行 `podman exec forge-portal-web pnpm typecheck` 并校验退出码为 0。
2. 宿主 `pnpm typecheck` / `pnpm lint` 结果**不得作为通过依据**，仅可作辅助；若在宿主执行，必须显式校验 `$LASTEXITCODE`，禁止把"无输出"当作"通过"。
3. 每次 portal-web 源码改动后必须确认容器 vue-tsc `Found 0 errors`（dev 场景）或容器内 typecheck 退出码 0；重建/重启后按第 11 章执行端到端验证，并浏览器复核无 `vue-tsc` 类型错误 overlay。
4. 修改 srcDir（`app/`）内文件后若 dev 容器未热更，需 `podman restart forge-portal-web` 再验证（bind mount 不保证 HMR）。
5. 任何临时备份文件禁止放在 `portal-web/` 等被 lint/typecheck 扫描的源码目录内，统一移入仓库 `temp/`（反例：`portal-web/temp_orders_backup.vue` 曾滞留源码目录被 vue-tsc 扫描）。

### 13.2 Git Hooks

**基线实况（2026-11-06 逐项核对，以此为准）**：仓库唯一的 hook 安装器是 **simple-git-hooks**（配置在 `admin/`、`portal-web/` 的 package.json `simple-git-hooks` 字段），`pnpm install` 的 `prepare` 阶段把两个薄包装写入 `.git/hooks/`：

| hook | 入口 | 覆盖范围 |
|------|------|----------|
| pre-commit | `scripts/pre-commit.mjs` | 按 staged 文件定位子项目并跑对应门禁：admin（`pnpm typecheck` + oxlint/eslint 检查模式，禁 `--fix` 防 diff 漂移）、portal-web（`pnpm lint` + `pnpm typecheck`）、backend（`uv run ruff check .` + `uv run mypy .`）；纯根级配置/文档改动直接放行 |
| commit-msg | `portal-web/scripts/check-commit-msg.mjs` | Conventional Commits 校验（§15），`merge` / `revert` / `fixup!` / `squash!` 放行 |

- **backend 的 pre-commit 框架不再落地本机**：`backend/.pre-commit-config.yaml` 保留作 CI 与他机参考，但本机 `uv tool install pre-commit` 不可用（`%APPDATA%\uv\tools\pre-commit` 为空壳目录、`~\.local\precommit-env` 无二进制），且其 ruff/mypy 条目与 `scripts/pre-commit.mjs` 内的 backend 门禁重复。backend 提交前门禁统一由 `scripts/pre-commit.mjs` 执行；需要手动全量时用 `cd backend; uv run ruff check .; uv run mypy .`
- **禁止再安装第二套 hook 安装器（重要）**：两套安装器都写 `.git/hooks/pre-commit`，后装者静默覆盖先装者，会让门禁在无报错的情况下失效。任何"提交没有被检查"的现象，先用 `Get-Content .git/hooks/pre-commit` 确认入口仍是 `node scripts/pre-commit.mjs`
- **hook 安装/恢复**：`cd portal-web; pnpm install`（`prepare` 自动写 hooks）。撤销单个 hook 临时跳过用 `SKIP_SIMPLE_GIT_HOOKS=1 git commit ...`，禁止用 `git commit --no-verify` 代替（`--no-verify` 会同时跳过 commit-msg 校验）
- **本机 node 环境**：node 通过 fnm 管理（multishell 目录 `C:\Users\tank\AppData\Local\fnm_multishells\<id>`），PowerShell 默认 PATH 不含 node，运行 node/pnpm 前需注入：`Get-ChildItem $env:LOCALAPPDATA\fnm_multishells -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1`
- **hook 的 node 版本守卫（2026-11-05）**：`scripts/pre-commit.mjs` 启动后先校验当前 node ≥ 22.13（pnpm 11.x 硬门槛）。低于门槛时自动扫描 fnm / nvm / volta 安装目录，取满足条件的最高版本 re-exec 自身，并把该 node 所在目录前置到 PATH，使 `pnpm lint` / `pnpm typecheck` 子进程命中合规 node；`FORGE_HOOK_NODE_REEXEC=1` 防递归。找不到合规 node 时直接报错阻断，并提示安装 node ≥ 22.13。
  - 反例（2026-11-05）：hook 直接用宿主默认 node v22.12.0 跑 `pnpm lint`，报 `This version of pnpm requires at least Node.js v22.13` 导致提交被拦，只能手工在命令前注入 fnm PATH 才能提交
- 本地 hooks 执行的是提交前快检；CI 始终兜底执行同等检查，两者缺一不可

### 13.3 CI 门槛（.github/workflows/ci-cd.yml）

- **test-backend**：ruff check `src/` + ruff format --check `src/` + mypy 全量 `.`（含根级脚本与 `scripts/`，避免根级死代码逃过 CI）+ pytest（含覆盖率上报）+ pip-audit（Python 依赖漏洞）
- **test-frontend**：eslint + vitest + typecheck + build + `pnpm audit --prod`
- **test-admin**：lint（oxlint + eslint）+ vue-tsc + build + `pnpm audit --prod`
- **security-scan**：gitleaks 全仓密钥扫描（含历史提交）
- **build-images**：构建 backend / portal-web / ai-service / admin 镜像后，trivy 扫描镜像漏洞，CRITICAL/HIGH（非 un-fixed）即失败
- 所有测试 job 通过后才会进入构建与部署阶段

### 13.4 安全红线

1. 密钥、Token、密码严禁入库（gitleaks 会扫描历史提交）
2. 新增依赖必须通过对应 audit（pip-audit / pnpm audit）；发现漏洞先升级修复，禁止绕过或忽略
   - **`overrides` / 版本钉死必须跟上 advisory 修复版本（2026-12-30）**：`portal-web/pnpm-workspace.yaml` 的 `overrides`、`admin` 与后端锁定版本被 audit 判红时，按 advisory 的 `Patched versions` 直接升到该大版本内最新修复版，并在同一次提交里刷新锁文件；有修复版本的漏洞禁止用 `auditConfig.ignoreGhsas` 顶替
   - 同形态已发生 2 次：2026-12-25 `node-forge` 1.4.1（GHSA-q5xr-2c22-5qfr / GHSA-9qhm-wq3j-j774）、2026-12-30 `tar` 8.0.2（GHSA-q6pp-gp3x-fc7h / GHSA-qxp6-2fh7-hvwj）——两次都是 override 钉在受影响区间、上游已发修复版而仓库未跟进，代价是多一轮红色 dev CI
3. 镜像存在 CRITICAL/HIGH 可修复漏洞时不得发布部署

**反例**：2026-08-18 之前 admin 无 CI job、backend/portal-web 无本地 hooks、DEV-RULES 无质量章节，质量全靠人工自觉；本次已全部收敛为自动化门槛（见 fix/docs-cleanup 分支）。

### 13.5 提交前本地验证与集成测试契约核查（强制）

> **核心原则**：质量门槛必须在首次提交前一次性通过，禁止用"提交→被 hook 拦截→修复→再提交"的循环逼近；集成测试必须基于契约编写，禁止试错式探测。

**13.5.1 提交前用 hook 同参三连验证**

**触发条件**：任何 backend Python 改动准备提交。

**执行步骤**：

1. 取暂存文件：`git diff --cached --name-only -- "*.py"`
2. 三连验证（参数必须与 `backend/.pre-commit-config.yaml` 完全一致）：
   - `ruff check <files>`
   - `ruff format --check <files>`
   - `mypy --ignore-missing-imports <files>`（`--python-executable` 指向 `backend/.venv/Scripts/python.exe`，hook 使用 `C:\Users\tank\.local\precommit-env` 同参）
3. 三连全过后再 `git commit`；提交前对所有改动文件统一执行一次 `ruff format`，避免 format hook 拦截

**坑位**：
- 裸跑 mypy 不带 `--ignore-missing-imports` 会报大量第一方 import-untyped 存量错误，**不代表本次改动不合格**；验证必须复刻 hook 参数，以 hook 判定为准
- 漏 format 的文件（含批量脚本改动的文件）会在 commit 时被 ruff-format hook 拦截

**反例（2026-08-21）**：RBAC 提交前手动验证仅跑了部分文件、未跑 format --check，commit 被 ruff-format 拦截 3 次，每次输出只显示 "ruff check Passed" 即中断，需手动跑 pre-commit 定位，浪费多轮。

**13.5.2 commit 被 hook 拦截时的定位**

**触发条件**：`git commit` 输出被截断/不完整，无法判断是哪个 hook 失败。

**执行步骤**：

1. 禁止盲目重复 `git commit`；先显式运行 pre-commit 定位：
   `& "C:\Users\tank\.local\precommit-env\Scripts\python.exe" -m pre_commit run --config backend\.pre-commit-config.yaml`
2. 按输出中最后一个非 Passed 的 hook 修复（ruff-format → 执行 `ruff format`；mypy → 修复类型错误；commit-msg → 修正提交信息格式）
3. 修复后重新 `git add` 并提交，一次通过

**13.5.3 集成测试前置契约核查（通用）**

**触发条件**：编写 e2e / 集成测试脚本访问既有 API 或数据库。

**执行步骤**：

1. **先查契约再写断言**，禁止边跑边猜：
   - 接口响应结构：有无 `data` 包装、分页字段名（`{items,total}` 或 `{data:{...}}`）
   - 路由定义：路径是否带 trailing slash（FastAPI 路由定义 `"/"` 时，无斜杠请求返回 307 redirect，`allow_redirects=False` 下不是 200/403）
   - 数据库表约束：NOT NULL 列清单、`server_default` 是否真正落库（ORM 定义与 DB 实际可能不一致）
2. **插入测试数据时显式提供全部 NOT NULL 列**（id、时间戳、状态位等），不依赖 server_default 兜底
3. **e2e 期望值与契约一致**：403/401/307 必须按实际路由与中间件行为断言，不臆测

**反例（2026-08-21）**：RBAC e2e 因未先核查契约连续 5 轮失败——误判 /me 有 data 包装、路由名写错（/admin_roles vs /roles）、INSERT 缺 id/is_active/created_at 等 NOT NULL 列、3 个接口因 trailing slash 返回 307。若先查 OpenAPI + 表结构，一轮即可通过。

**13.5.4 批量替换后的残留核查（通用）**

**触发条件**：用脚本/正则批量替换依赖注入、import 或符号引用后。

**执行步骤**：

1. 替换后全局 grep 确认无残留旧符号：
   - `Select-String -Path <目录> -Pattern "旧依赖名|旧路径" -Recurse`
   - 确认无文件仍 import 已删除/改名路径，避免运行期 ImportError
2. 对既有占位实现先确认其是否真实生效（是否只是 `return` 透传），再决定是否依赖它，禁止假设"已存在权限控制"
3. FastAPI 依赖默认参数统一 `# noqa: B008`；`except` 内 `raise HTTPException` 统一 `from None`，否则 ruff 拦截

**13.5.5 锁文件副作用防护（uv.lock，强制）**

> **核心原则**：uv.lock 只允许在"确需更新依赖"的独立提交中变更；任何触发 uv 工具链（`uv run` / `uv sync` / `pre-commit` 中经 `uv run` 执行的 ruff/mypy）的动作都可能自动归一化重写 uv.lock，引入与任务无关的 diff，禁止让此类副作用混入业务提交。

**触发条件**：任何可能触发 uv 执行的提交前流程（pre-commit 后端检查、手动 `uv run` 命令、`uv add/remove/lock` 等）。

**执行步骤**：

1. `git commit` 前先跑 `git status`，检查 uv.lock 是否有改动
2. 若 uv.lock 出现改动但本次任务**不涉及依赖变更**，立即 `git restore uv.lock` 还原，禁止带进提交
3. 确需更新依赖时，单独提交 `build(backend): update uv.lock`，与业务改动隔离，便于 review 与回滚

**坑位**：
- pre-commit 后端 hook 通过 `uv run ruff/mypy` 执行（见 §13.2），uv 启动时自动执行 lockfile 归一化，可能静默删除 uv.lock 中重复的 dev 依赖声明（如历史中一次删除 12 行），diff 与业务无关
- `git add -A` / `git commit -am` 会把 uv.lock 副作用一并纳入暂存，务必先 `git status` 拦截

**反例（2026-09-04）**：剥离 AIGC 水印提交时 pre-commit 触发 `uv run`，uv 自动归一化删除了 uv.lock 中重复 dev 依赖声明 12 行，未核查 git status 导致无关 diff 差点进入提交；已 `git restore uv.lock` 还原，未进提交。

### 13.5.6 ORM 时间列契约：NOT NULL 显式赋值 + naive/aware 一致性（强制）

**触发条件**：构造带 `DateTime(timezone=False)` 列的 ORM 插入/更新（如 `ORMShipment`）；或编写涉及时间列的 e2e/迁移脚本。

**执行步骤**：

1. **`server_default` 不代表 DB 列有 default**：ORM 模型 `server_default="now()"` 仅当 DB 表由该模型迁移建立时生效；存量表若由早期 migration 建立且列无 default，INSERT 缺列即 `null value in column ... violates not-null constraint`。凡 NOT NULL 时间列必须显式赋值
2. **`DateTime(timezone=False)` 列必须传 naive datetime**：`datetime.now(UTC).replace(tzinfo=None)`（或 `datetime.utcnow()`）；禁止传 aware datetime——asyncpg 编码时报 `TypeError: can't subtract offset-naive and offset-aware datetimes`，且 SQLAlchemy/asyncpg 层面报错与业务无关，极难定位
3. **同一 INSERT 所有时间列保持一致**：aware/naive 混用即使 DB 无约束也会在驱动层崩

**反例（2026-09-09）**：订单多包裹发货 ship 接口 500 两层连环坑——① 只传了业务字段未显式给 `created_at/updated_at`，触发 NOT NULL（`shipments` 表无 default）；② 补 `datetime.now(UTC)`（aware）后触发 naive/aware 混用 TypeError；改为 naive UTC 后通过（commit `b8480fa`，分支 feature/admin-order-management）。

---

### 13.5.7 ORM 列宽与请求模型长度约束对齐（强制，2026-12-30 补）

**触发条件**：新增/修改 ORM 列宽；或存在“把 A 表的字符串值回写到 B 表列”的跨表赋值（如把 `roles.name` 写入 `admin_users.role`）；或对外暴露可提交的字符串字段。

**铁律**：**目标列宽必须 ≥ 所有可能写入它的来源字段上限**；对外可提交的字符串字段必须在 Pydantic 模型上声明 `min_length` / `max_length`，与 DB 列宽一致，超长在请求校验阶段返回 422，禁止落到数据库层报 500。

**执行步骤**：

1. **改列前先找来源**：列出所有会写入该列的字段/表列，取最大上限作为目标列宽（必要时留余量），不为“够用就行”而卡到刚好相等
2. **跨表回写必须做宽度兼容检查**：`A.name(VARCHAR(n)) -> B.col(VARCHAR(m))` 时若 `n > m` 即为缺陷，即使当前数据没超长也必须修
3. **请求模型与 DB 对齐**：`Field(min_length=..., max_length=<列宽>)`；`display_name` 等相邻字段同样对齐，避免同类 500
4. **补边界单测**：`max_length` 恰好通过 + `max_length + 1` 返回 422 + 空值拒绝；若涉及跨表回写，再补一条 ORM 列宽断言（目标列宽 ≥ 来源列宽）
5. **migration 必须给 downgrade 安全转换**：收窄列宽用 `postgresql_using="left(col, N)"`，避免库内已有超长值时降级直接失败
6. **验证方式**：容器内 `alembic upgrade head` 后查 `information_schema.columns` 确认宽度；e2e 覆盖“创建长值 → 分配/回写 → 立即读”5 轮

**禁止事项**：

- **禁止**依赖数据库 `StringDataRightTruncationError` 作为校验手段（客户端拿到的是无信息 500）
- **禁止**只改 ORM 声明不改 migration，或只改 migration 不改 ORM（两处不一致会让本地测试通过、真实库报错）
- **禁止**只加 `min_length` 不加 `max_length`，或用 `constr` 一处、`Column(String)` 另一处各写各的

**反例（2026-12-30，TM-18）**：`admin_users.role` 为 `VARCHAR(20)`，`roles.name` 为 `VARCHAR(50)`，`RoleCreate.name` 无长度约束。角色名 21~50 字符时创建成功，但 `assign_roles` 把首个角色名回写 `admin_users.role` 时触发 `asyncpg.StringDataRightTruncationError: value too long for type character varying(20)`，接口 500、角色分配整体失败（事务内同条件必然报错，判定稳定复现）。修复：migration `0060_widen_admin_users_role` 放宽到 `VARCHAR(64)` + `RoleCreate.name/display_name` 加 `Field(max_length=50/100)` + 边界单测。

---

## 14. 数据与发布安全（强制）

> **核心原则**：数据库变更与生产发布是不可逆操作的高危区，任何变更必须可回滚、可恢复、可验证。

### 14.1 数据库变更（migration）流程

**触发条件**：任何涉及数据库结构变更（建表、改列、加索引、种子数据）的改动。

**执行步骤**：

1. **在容器内执行 migration，禁止本地直连数据库**：
   ```bash
   podman exec forge-backend alembic upgrade head   # 容器名以 podman-compose ps 为准
   ```
2. 变更前必须先备份目标库（见 14.2）
3. migration 脚本必须经 review：逐条核对列变更与业务需求的对应关系，确认无多余 DDL
4. 执行后立即验证：关键表结构（如 `\d 表名`）、数据完整性（count 抽查）
5. 失败回滚：`alembic downgrade -1`；仍失败则从备份恢复（14.2）

**反例**：本地直连数据库执行 DDL，绕开容器网络与备份流程，一旦失败无法追溯、无法恢复。

### 14.2 数据备份策略

**触发条件**：任何重要数据变更前，以及每周例行全量备份。

| 数据 | 备份方式 | 频率 |
|------|---------|------|
| postgres 库 | `pg_dump` 至备份目录（仓库外或 `temp/`） | 重要变更前 + 每周全量 |
| MinIO 对象存储 | 关键目录同步至备份位置 | 每周 |

- 备份文件命名带日期，保留最近 3 份
- 每季度至少做一次恢复演练：从备份恢复到临时库并验证数据可用

### 14.3 部署回滚方案

**触发条件**：线上（k3s）部署后出现阻断性故障。

**执行步骤**：

1. GitOps 回滚（唯一合法方式，§15.5）：在 `forge-ops` 仓 revert 对应的镜像回写提交，把 `envs/<env>/values.yaml` 的 `image.tag` 指回上一个已验证 `sha-<7>`：
   ```bash
   git revert --no-edit <回写提交sha>
   ```
   Argo CD 检测到 Git 变更后自动收敛（EU 自动同步；NA 人工 Sync）。**禁止** `kubectl set image` / `kubectl edit` 直接改运行态。
2. 若故障由 db migration 引起，先按 14.1 回滚 migration（downgrade 或恢复备份）
3. 回滚后必须验证服务健康：`kubectl rollout status deployment/<svc> -n forge-eu`（生产为 `forge-na`）+ 关键接口探测

### 14.4 完成定义（DoD）

**触发条件**：任何 fix/feature 分支宣告"完成"、请求合并 dev 之前。

**checklist（逐条满足才算完成）**：

1. 代码通过本模块全部质量门槛（§13.1）+ CI 全绿（含 audit）
2. 端到端验证通过（§10）：API 链路、数据链路、需求逐条核对
3. 新增/修改的功能有对应测试（单元或集成至少一种）
4. 涉及数据库变更 → 已按 14.1 在容器内执行并通过验证
5. 文档同步：相关 docs/ 文档、PROJECT-STRUCTURE 已更新
6. 无临时文件残留（§12），无敏感信息入库（§13.4）
7. 关键分支已 push 远程（§9.4）
8. 用户明确"验证通过"

**反例**：代码能跑就宣告完成，无测试、无文档、migration 未验证，验收时连环返工。

### 14.5 JSONB 列原地修改不触发 UPDATE（坑）

**铁律**：更新 SQLAlchemy 模型的 JSONB 列时，必须赋一个**全新的 list/dict 对象**（如 `copy.deepcopy` 或重新构造），禁止对现有对象执行 `p.images.append(...)` / `p.images[0].url = ...` 等原地修改。

理由：SQLAlchemy 对 JSONB 列默认按身份（identity）跟踪变更，原地修改同一对象引用不触发 dirty 检测，session.commit() 不会生成 UPDATE，DB 中数据不变，而脚本却报告"更新成功"。

违反后果：迁移脚本报告更新 N 条，实际 DB 仍是旧值；前端验证时以为数据已迁移，实为旧数据，白白排查渲染/缓存问题。

**反例（2026-08-30）**：商品图迁移脚本遍历商品 `p.images[i]["url"] = new_url` 原地赋值后 commit，报告"更新商品 18 个"，复查 DB 发现 url 仍为 /uploads/products/ 旧值；改用 `p.images = copy.deepcopy(new_imgs)` 赋新列表后 UPDATE 正常生效。

### 14.6 资源迁移必须同步登记引用关系（resource_ref）

**铁律**：把业务图片/文件迁移到 MinIO 并登记 `resource` 后，**必须同步登记 `resource_ref` 引用关系**（ref_type/ref_id/ref_label），否则 Admin 资源管理页看不到"被引用"标识（ref_count=0），资源可被误删，引用追踪断裂。

理由：`resource_ref` 是"引用位置"追踪的唯一依据，Admin 列表 ref_count、详情 refs、删除拦截（有引用的资源禁止删除）都依赖它；只写 `resource` 不写 `resource_ref` 等于只完成一半迁移。

正确流程：
1. 上传对象到 MinIO（bucket=product-images，key 形如 `site/{site_id}/products/{filename}`）
2. 登记 `resource` 记录（bucket/object_key/url/name/directory/created_by）
3. 按业务归属登记引用：调用 `POST /api/admin/v1/resources/refs/sync`（body: ref_type=product, ref_id=商品id, ref_label=商品名, resource_ids=[该商品图片的 resource id 列表]），幂等全量同步
4. 验证：`GET /resources?directory=products` 的 ref_count>0；`GET /resources/{rid}` 的 refs 含引用位置

**反例（2026-08-30）**：MinIO 迁移只上传+登记 resource 54 条，未写 resource_ref，用户查看资源管理页发现商品图无"被引用"状态；补齐 refs/sync 后 18 商品 × 3 图全部显示被引用。

---

## 15. 版本发布与提交规范（强制）

> **核心原则**：提交信息统一 Conventional Commits；发布走语义化版本（vMAJOR.MINOR.PATCH）+ 不可变镜像 tag；依赖升级由 Dependabot 自动发起 PR。

### 15.1 语义化版本与镜像 tag

| 触发事件 | 镜像 tag | 说明 |
|---------|---------|------|
| main 分支 push（日常合并） | `sha-<7位短sha>` | 不可变、可追溯，用于测试环境（EU）自动部署与回滚（§14.3） |
| `v*` tag push（正式发布） | 语义版本号（如 `v0.2.0`） | 发布快照，构建 + 推送 Harbor 后不自动部署；生产提升见 §15.5 |

1. 版本号规则：`vMAJOR.MINOR.PATCH`
   - MAJOR：不兼容的 API 或破坏性变更
   - MINOR：向后兼容的新功能
   - PATCH：向后兼容的缺陷修复
2. 发布流程：验证通过并合并 main 后，在 main 上打 tag：
   ```bash
   git tag v1.2.0 && git push origin v1.2.0
   ```
3. CHANGELOG.md 维护在仓库根：`Unreleased` 段记录未发布变更，发布时将内容归档到对应版本号并清空
4. 部署由 Argo CD 从 `forge-ops` 仓同步完成（§15.5）；GitHub Actions 只做质量门禁，不构建镜像、不部署；tag push 只构建 + 扫描镜像，不自动部署

### 15.2 Commit Message 规范（Conventional Commits）

**格式**：`<type>(<scope>): <subject>`，如 `feat(portal-web): 增加订单列表筛选`

**允许 type**：feat / fix / docs / style / refactor / perf / test / build / ci / chore / revert

- **backend**：pre-commit 框架在 commit-msg 阶段校验（conventional-pre-commit hook，全仓库生效）
- **portal-web**：simple-git-hooks 执行 `node portal-web/scripts/check-commit-msg.mjs`（本机因 hooks 架构冲突不安装，见 §13.2；由 backend pre-commit 的 commit-msg hook 统一校验）
- **admin**：simple-git-hooks 执行 `pnpm sa git-commit-verify`
- 合并 PR 的 squash message 同样必须符合规范

### 15.3 依赖升级（Dependabot）

- 配置：`.github/dependabot.yml`，覆盖 backend(pip) / portal-web(pnpm) / admin(pnpm) / github-actions
- 每周一自动创建依赖升级 PR
- 合并依赖 PR 前必须：本地验证关键链路（§10）+ CI 全绿；锁文件（uv.lock / pnpm-lock.yaml）必须一并更新

### 15.4 覆盖率 gate

- test-backend 的 pytest 带 `--cov-fail-under=50`（当前阈值），后续覆盖率稳定后逐步上调至 70
- 覆盖率报告上传 Codecov 供趋势参考

### 15.5 GitOps 发布链路（Jenkins + Harbor + Argo CD）

**唯一发布通路**：`forge` 仓代码 → Jenkins 构建 → Harbor 镜像 → Jenkins 回写 `forge-ops` → Argo CD 同步集群。GitHub Actions 不参与镜像构建与部署，只做质量门禁。

| 组件 | 版本 / 地址 | 职责 |
|------|-------------|------|
| Jenkins | chart 5.8.18 / `lts-jdk21` | 消费 `forge` 的 main push 与 `v*` tag；构建 4 个镜像推送 Harbor；回写 GitOps values |
| Harbor | `https://registry.mayflai.dpdns.org`（project `forge`） | 镜像仓库；tag 必须不可变，禁止 `latest` / `dev` |
| Argo CD | chart 7.8.15 → **app v2.14.8** | 只读 `forge-ops` 仓，把期望状态同步到目标集群；multi-source 需 ≥ v2.6，满足 |
| forge-ops | `envs/<env>/values.yaml` | GitOps 单一真相：镜像 tag、副本数、域名、Region 等环境差异 |

**回写规则（tag 回写方式已拍板：CI 回写，不用 Argo CD Image Updater）**：

1. 镜像推送成功后，Jenkins 把 `envs/eu/values.yaml` 中 backend / ai-service / portal-web / admin 四个 `image.tag` 统一改为 `sha-<7位短sha>`，提交信息固定 `chore(gitops): eu image -> sha-xxxxxxx [skip ci]`，推送 `forge-ops` main
2. `forge-eu`（测试）Application 开启 `automated` + `prune` + `selfHeal`，回写即自动同步
3. `forge-na`（生产）Application 不开 `automated`：提升时把已验证 tag 以 PR 形式从 `envs/eu/values.yaml` 复制到 `envs/na/values.yaml`，评审合并后在 Argo CD 手工 Sync
4. 禁止 `kubectl set image` / `kubectl edit` 改运行态（§14.3）；回滚 = `git revert` GitOps 提交，由 Argo CD 收敛
5. 不采用 Argo CD Image Updater：multi-source Application + 独立 values 仓场景下，Image Updater 需额外写权限与注解维护，且与 CI 回写形成双写者；CI 单写者链路更短、审计更清晰（行业主流 CI write-back 模式）

**Chart 版本**：`k8s/Chart.yaml` 的 `version` 随 chart 模板或默认 values 变更递增（SemVer），`appVersion` 跟随应用发布版本；无 chart 变更时禁止空 bump。


## 16. 基础设施环境基线（强制）

**触发时机**：任何涉及本地容器环境启动/恢复、端口访问、容器生命周期管理的操作，必须先查阅 `docs/INFRA-BASELINE.md`（环境拓扑、恢复 SOP、已知坑位），禁止凭记忆或临时摸索。

**强制要点（详见 INFRA-BASELINE.md）**：

1. **访问入口**：本地统一走 `http://127.0.0.1:8080`，**禁止用 `localhost`**（镜像网络下 `localhost` 优先解析 IPv6 `::1`，回环转发不通，会误判为环境故障）
2. **admin 后台入口**：`http://127.0.0.1:8080/admin/`（尾部斜杠必带）；8080 是 gateway 统一入口，admin 容器无对外端口
3. **容器网络**：Forge 容器必须全部位于 `docker_forge` 网络；手动重建容器时必须 `--network docker_forge`，误用 `forge` 会导致网关 502
4. **容器拉起**：podman-compose.exe 可能被本机 Application Control 策略拦截，此时用 `podman start <容器列表>` 逐一起动，无需逐容器 `podman run`（容器配置已持久化）
5. **环境故障恢复顺序**：先查 INFRA-BASELINE.md 的恢复 SOP；禁止重复执行已知无效的 `wsl --shutdown` / 重启 wslservice 等操作
6. **环境问题出现时**：优先检查访问地址是否误用 localhost（最常见误判），再按 SOP 定位转发链路
7. **恢复完成声明（强制）**：任何环境恢复/修复操作后，必须按 INFRA-BASELINE §5 步骤 6 执行全组件健康检查（10 容器逐个 Up/healthy + 网关 302 + admin 200 + backend health 200 + 真实对象存储链路 200），全绿后才可声称修复完成；**禁止只验证故障单条链路（如图片 200）就宣布修复**。反例：2026-10-17 forge-minio Exited(0) 致 C 端商品图 404，仅手动拉起 minio + 抽样图片 200 即声称已修复，遗漏全组件核对。

### 16.2 Kubernetes 环境基线（GitOps，强制）

| 环境 | 集群 | 区域 | 用途 | 状态 |
|------|------|------|------|------|
| `eu` | K3s（Oracle Cloud free-tier，ARM；版本见 `ansible-k3s-devops` inventory，不入库） | Netherlands / `eu-amsterdam-1` | 测试 | 已就绪：Traefik + cert-manager(`letsencrypt-prod`) + Jenkins + Argo CD + Harbor |
| `na` | K3s（待创建） | US West / Phoenix | 生产 | 未创建；`forge-na` Application 已就位，待集群接入 |
| `dev` | 本机 Podman（podman-compose） | 本地 | 开发验证 | 不进 GitOps，按 INFRA-BASELINE 管理 |

- **Argo CD 版本基线 v2.14.8**（Helm chart `7.8.15`，与 EU 已部署实例一致）
- **镜像仓库**：`registry.mayflai.dpdns.org/forge/<service>`；Harbor externalURL `https://registry.mayflai.dpdns.org`
- **集群隔离**：`eu`、`na` 是两个独立集群；`forge-na` 通过 Argo CD 注册的独立集群（`destination.name`）指向 Phoenix，禁止同集群用 namespace 冒充生产
- **准入**：生产变更只经 `forge-ops` PR + 人工 Sync，禁止直连集群热改

---

## 17. 踩坑反思与规则固化（强制）

**触发时机**：任何执行过程中踩坑、失败、返工后，Agent 必须在本轮内主动完成反思并固化，禁止把教训只停留在会话记忆层。

**执行步骤**：

1. **根因分析**：区分直接原因与深层原因（流程缺失 / 未查已有规则 / 参数凭记忆 / 工具与环境限制）
2. **判定固化目标**：项目开发规则问题 → 本文档；环境 / 基础设施问题 → `docs/INFRA-BASELINE.md`；领域知识 → 对应 `docs/` 文档
3. **固化格式**：触发条件 + 正确做法 + 禁止事项（+ 反例，如适用），保证下次同类操作前可被检索到
4. **优先级判断**：
   - 已有规则但未执行 → 纠正执行纪律（问题在 Agent 不在文档）
   - 已有规则存在缺口 → 补充细化（如补全缺失的 SOP 步骤）
   - 完全无规则 → 新增规则条目
5. **声明产出**：固化后必须在当轮回复中用 `yyb-product` 声明被修改的规则文件，并告知用户新增/修改的规则条目
6. **双问前置（强制）**：固化前必须先完成 §28 两问——判定该故障是偶发还是稳定复现、修复方法能否归纳成规则；偶发形态同样要给出触发条件或登记观察项，不得以"偶发"跳过固化

**反例（2026-08-24）**：admin 容器重建时未先查 INFRA-BASELINE.md，凭 compose 逻辑网络名 `forge` 误挂网络导致网关 502——基线已明确 `docker_forge` 与禁止事项，属执行纪律问题；同日补充 §4 完整重建 SOP（含网络名实测、gateway 502 处理），堵住"只禁止不给出路"的文档缺口。

---

## 18. Admin 请求层与路由层自愈兜底（失效连接 / 旧产物场景）（强制）

> **背景**：admin 后台服务重启后，旧标签页点击登录出现请求无限挂起（login 请求无响应），新标签页正常。根因是浏览器复用指向旧容器的失效 keep-alive 连接（half-open 连接），服务端静默不响应；仅依赖 axios `timeout` 的自愈逻辑在此场景下 XHR timeout 事件不触发，导致永久挂起。

### 18.1 触发条件

- admin 页面出现"请求挂起 / 点按钮无反应 / 页面卡死"，且新标签页正常
- 修改 `admin/src/service/request/index.ts` 请求层逻辑
- 新增/调整任何前端请求超时、自动刷新逻辑

### 18.2 执行步骤（正确做法）

1. **应用层强制超时兜底**：在 `request/index.ts` 的 `onRequest` 中为每个请求挂 `AbortController` + `setTimeout`（10s），到点主动 `controller.abort()`，并置 `staleTimeoutFired` 标记到 config
2. **双识别超时**：`onError` 同时识别两种超时——`ECONNABORTED + /timeout/i`（axios 自带 timeout）与 `ERR_CANCELED + staleTimeoutFired`（应用层强制 abort），统一走自动刷新（`sessionStorage` 防循环计数 ≤3 次）
3. **清理定时器**：`transform`（成功）与 `onError`（失败）均需 `clearTimeout`，避免误伤已完成请求
4. **部署验证**：admin 无 HMR，必须 `build --no-cache` + `--force-recreate`（§3.2）；容器产物 grep `staleTimeoutFired` 特征确认修复已打包（§11.2）
5. **端到端验证**：重启 admin 后，用**旧标签页**直接点击登录，观察 10s 内是否自动刷新，禁止只在新标签页验证

### 18.3 禁止事项

- **禁止**仅依赖 axios `timeout` 兜底——失效 keep-alive 连接场景下 XHR timeout 事件不触发，自愈逻辑永远进不去
- **禁止**修改后不核对容器产物 hash 就宣布修复（§11.2 反例模式）
- **禁止**只用新标签页验证——本问题仅在复用旧连接的标签页复现

**反例（2026-08-26）**：admin 重启后旧标签页登录卡死，原代码已配置 XHR timeout(10s) + ECONNABORTED 自动刷新，但复用失效 keep-alive 连接时计时器不触发，请求永久挂起。修复：AbortController + setTimeout(10s) 主动 abort + `staleTimeoutFired` 标记识别，提交 73a2848（分支 fix/admin-stale-connection-reload）。

### 18.4 分支二：旧标签页 chunk 加载失败的自愈（2026-09-27 补）

**触发条件**：admin 重新构建/重建容器后，停留在旧页面的标签页通过路由懒加载请求已被替换的 chunk，动态 import 失败。

**表现**：点菜单/点按钮无反应、路由跳转卡住或白屏；Console 报 `Failed to fetch dynamically imported module` / `Importing a module script failed`；该 chunk 请求可能被 SPA fallback 命中返回 `index.html`（HTML 当 JS 执行必然失败）。

**背景**：admin 已用 `admin-assets-history` 卷持久化历史 assets（见 `docker/docker-compose.yml`），正常情况下重建后旧 chunk 仍可服务；本分支是历史卷缺失/被清理、或产物被替换时的兜底自愈。

**执行步骤**：

1. 自愈入口统一收敛在 `admin/src/service/request/stale-reload.ts`：`reloadOnStaleConnection({ quiet })`，与 §18.2 的失效连接刷新**共用同一个防循环计数**（`forge:stale-reload-count`，上限 3，请求成功即清零）
2. 识别路径两条，缺一不可：`router.onError` 捕获路由懒加载失败（特征串见 `isChunkLoadError`）；`window.addEventListener('vite:preloadError')` 捕获 Vite 动态 import 失败事件并 `preventDefault()`
3. chunk 失败走**静默刷新**（`quiet: true`）：不弹 `$message`——此时 message 组件自身可能就在未加载成功的 chunk 内，弹提示会二次抛错
4. 部署验证：`build --no-cache` + `--force-recreate`，容器产物 grep `stale-reload-count` 或 `vite:preloadError` 确认已打包（§11.2）

**禁止事项**：

- **禁止**为 chunk 失败新开独立计数 key——两类异常共用计数，才能保证同一 tab 的刷新次数不被放大
- **禁止**在 chunk 失败自愈中直接 `router.push` 原目标，必须先 reload 拉取新产物

---

## 19. 方案行业对标与标准化评审（强制）

> **核心原则**：方案质量以行业标准为锚。任何架构 / 重构 / 规范 / 交互设计方案（如错误契约、目录规范、部署流程等）必须先对照权威实践与成熟产品做对标评审，再进入实施；禁止按直觉直接出方案。

### 19.1 触发条件

- 输出任何涉及设计决策的方案（前后端架构、接口契约、错误码/响应体规范、命名与目录规范、流程 SOP、组件设计等）
- 用户要求"对比行业 / 看看成熟产品怎么做 / 方案是否合理"等评审类诉求
- 上一版方案被质疑或需要收敛时（如"别这里改一下那里改一下"）

### 19.2 执行步骤（对标评审六步）

1. **行业对标**：先找权威基准再谈方案——
   - 协议/规范类：优先 RFC（如错误响应 RFC 9457）、Google AIP、W3C 等正式标准
   - 产品惯例类：Stripe / AWS / Shopify / GitHub 等公开 API 文档或同规模成熟开源项目
   - 禁止凭记忆杜撰他人产品行为；引用具体结构时必须准确
2. **亮点高亮**：明确列出本方案与行业主线一致 / 优于行业惯例的点。设计评审不是批斗会，符合主流的部分要显式认可，避免为改而改
3. **差距补齐**：以对比表逐项列出差异（方案 vs 行业），识别缺项（字段级错误、幂等、语义边界、可扩展性等），逐项给出修正；对不采纳的差异说明原因
4. **合理性评估**：说明关键取舍的 why——哪些是行业标准做法、哪些是因团队规模 / 项目阶段 / 兼容成本主动简化；标注简化是否留了演进路径
5. **标准化评估**：字段语义无歧义、可扩展（新增场景不散落改动）、可自动化校验（lint/CI/pre-commit）、有文档承载
6. **结论先行**：先给"方向成立与否"结论 → 修订项 → 待用户决策项；修订后的方案才算定稿

### 19.3 输出结构要求

- 必须使用**对比表**（方案 vs 行业基准），逐行给差距与修正
- 必须同时出现三个评价面：亮点（高亮）、差距（修正）、合理性/标准化结论
- 方案定稿前标注待用户决策项，未经确认不进入实施

**反例（2026-09-03）**：错误提示优化第一版直接输出自研 `{code, detail}` 结构，未对照 RFC 9457 / Stripe / Google AIP-193，缺字段级校验错误、message 语义未定义、双字段兼容埋债。经对标评审后收敛为标准两层结构 `{code, message, status, errors[]}` + type/code 双层错误码模型。

---

## 20. Admin 页面冻结观测（stall watchdog）

> **背景**：2026-09-28 出现「`login` / `me` 返回 200 后浏览器停发全部请求（含 30s 自检）」的冻结指纹，应用侧无死循环，判定为主线程级停转。为在下一次复现时一次性拿到证据链，前端内置冻结观测器，并配套网关日志侧检测脚本。

### 20.1 前端观测器（`admin/src/utils/stall-watchdog.ts`）

- **常驻心跳**：2s 心跳写 `sessionStorage`（`forge:stall-hb`，含当前阶段与最近 6 条阶段历史）；页面启动时若发现上一会话心跳陈旧 > 8s 且非正常退出，判定上一会话冻结并落结构化记录。
- **阶段打点**：`markPhase(phase, extra)` 记录 app 启动、路由初始化、守卫、登录、请求生命周期、chunk 恢复等关键阶段，并同步刷新心跳（阶段历史仅内存维护 16 条）。
- **结构化报告**：环形缓冲（12 条）落 `localStorage`（`forge:stall-reports`），跨刷新可回溯冻结现场。
- **关键过渡**：`beginCriticalTransition` / `endCriticalTransition` 覆盖登录与路由导航（30s TTL 防漏调用悬挂）；自动刷新必须先用 `isCriticalTransitionActive()` 判断，避免刷新打断登录、导航。
- **阻塞与长任务**：心跳定时器实际延迟 > 3s 判定主线程阻塞（后台节流场景不做判定）；内置 `PerformanceObserver`（longtask）统计，单次 > 1s 的长任务上报（5s 内不重复）。
- **浏览器内自取**：`window.__forgeStallDump()` 打印报告，`window.__forgeStallReports()` 取报告数组，`window.__forgeStallClear()` 清空，`window.__forgeStallStats()` 查看当前阶段与长任务统计。

### 20.2 网关日志侧检测（`scripts/analyze-admin-stalls.ps1`）

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\analyze-admin-stalls.ps1 -LogPath <gateway access log> -GapSeconds 30
```

- 按 client IP 聚合访问日志，输出同一客户端**静默间隔 ≥ 阈值**的时间窗（默认 30s），并标注该间隔前最后一条请求及是否为 `index.html` 自检。
- 判读口径：间隔 ≥30s 且间隔前为自检请求 → 页面自检停发，属主线程冻结指纹；仅 `/api/*` 静默而自检仍持续 → 请求层问题，非冻结。
- 报告默认写 `temp/admin-stall-gaps-<ts>.txt`（禁止提交）；脚本为 ASCII 文本（§1.5 规则 5），改动脚本本体先过 PowerShell Parser 预检（§1.5 规则 4）。

### 20.3 复现时的取数顺序

1. 冻结发生后先在浏览器控制台执行 `window.__forgeStallDump()` 取前端报告（或事后读 `forge:stall-reports`）。
2. 取对应时段网关日志，跑 `analyze-admin-stalls.ps1` 定位静默窗口。
3. 两份证据按时间戳对齐，确认「最后一帧打点 / 停发时刻 / 自检是否消失」三要素后再定根因；禁止仅凭单侧证据宣布结论。

---

## 21. 重建范围纪律与旧产物处置（强制）

> **背景**：本地 podman-compose 环境下，容器常因 `io.podman.compose.config-hash` 标签缺失/不同步，导致"单服务重建"被判定为全量重建——实测 `up -d --force-recreate --no-deps admin` 仍会连带重建 gateway；不带服务名的 `up -d` 更会把整个依赖图重跑一遍。连带重建会更换容器 IP、清空容器内日志，既污染复现实验，也让排查证据丢失。

### 21.1 重建范围纪律

- **禁止**执行不带服务名的全量重建：`podman-compose ... up -d [--force-recreate]`、不带服务名的 `restart`（例外：显式全量重建走 §3.4 `rebuild-service.ps1 -Service all`，且执行前须向用户说明将重建哪些服务）
- **禁止**把 `--no-deps` 当作"只重建一个服务"的保证：该参数在本环境下不改变连带重建行为（见 §17 踩坑记录），必须按实际结果核对
- **强制**核对重建范围：重建前记录目标容器 `StartedAt`（`podman ps --format "{{.Names}}|{{.Status}}|{{.StartedAt}}"`），重建后逐个比对；出现非目标容器的 StartedAt 变化（如 gateway 被连带重建）必须**显式告知用户**，不得默认"只重建了某服务"
- 需要真正精细的单容器重建时，不依赖 compose 的服务过滤：`podman rm -f <容器>` 后用等价方式单独起容器，再核对 StartedAt

### 21.2 重建后必须提示旧标签页处置

admin / portal 重建后，旧标签页持有的是**指向旧容器的失效连接与旧产物 chunk**（§18），必须主动提示用户：

- 关闭旧标签页，或对当前页执行 `Ctrl+Shift+R` 硬刷新（入口 `http://127.0.0.1:8080/`，勿用 localhost——IPv6 会超时）
- 前后端产物已变化时，禁止只用"新开标签页"验证就宣布问题解决（§18.3）
- 重建执行完毕后，回复中必须包含"旧标签页需关闭/硬刷新"这一条

### 21.3 网关 access log 必须落盘

- nginx 访问日志**双写**：`/dev/stdout`（`podman logs` 实时看）+ `/var/log/nginx-persist/access.log`（compose 命名卷 `gateway-logs`，容器重建后不丢）
- 落盘目录**必须**是镜像内无软链接的目录（镜像内 `/var/log/nginx/access.log` 软链到 `/dev/stdout`，直接挂载 `/var/log/nginx` 会让落盘失效）
- `log_format` 是 **http 上下文**指令，必须写在 `server` 块**之外**；写在 `server` 内会报 `log_format directive is not allowed here`，表现为 gateway 容器 `Exited (1)` 且容器日志里看不到明确 error（**2026-09-28 已踩**）。改完 nginx.conf 先做语法预检再动运行栈：`podman run --rm -v "<仓库>\gateway\nginx.conf:/etc/nginx/conf.d/default.conf:ro" -v docker_gateway-logs:/var/log/nginx-persist nginx:alpine nginx -t`
- 查看落盘日志：`podman exec forge-gateway tail -n 50 /var/log/nginx-persist/access.log`
- 日志格式 `forge_main` 含 `rt / uct / urt / ua / us`：判断"请求是否到达网关、是否转发到后端"时必须先看这几个字段，禁止仅凭前端现象推断
- 卷无自动轮转，排查结束后清空：`podman exec forge-gateway sh -c ': > /var/log/nginx-persist/access.log'`

### 21.4 禁止事项（重申）

- **禁止**重建后不核对 StartedAt 就宣布"只重建了某服务"
- **禁止**在未查看网关（落盘）访问日志的情况下，对"请求是否到达网关/后端"下结论
- **禁止**用"环境优化""整理"等中性词掩盖连带重建、日志清空等实际影响，必须直述范围与后果

**反例（2026-09-27）**：为验证 admin 修复执行 `up -d --force-recreate --no-deps admin`，gateway 被连带重建（StartedAt 刷新、access log 随容器丢失），复现实验一度失去网关侧证据。

---

## 22. Admin 拖拽组件插槽规范（vue-draggable-plus，强制）

> **背景**：2026-10-23 排查「admin 商品图片区空白、C 端正常」时发现：products-detail/index.vue 误用 vuedraggable 的 `<template #item="{ element, index }">` 旧 API，但项目实际使用的 vue-draggable-plus 0.6.1 组件内部只调用 default 插槽（`e.default?.call(e, u)`），#item 插槽被静默忽略——组件拿到完整数据数组却渲染出空容器，页面无任何报错。

### 22.1 触发条件

- 在 admin/ 中使用 `<VueDraggable>`（vue-draggable-plus）编写拖拽列表
- 排查"拖拽列表有数据但渲染为空 / 子节点数量为 0 / 无报错"类问题

### 22.2 执行步骤（正确做法）

1. **必须使用 default 插槽 + v-for 自渲染列表项**：
   ```html
   <VueDraggable v-model="images" :item-key="(item) => item.key || item.url" :animation="150">
     <template #default>
       <div v-for="(img, idx) in images" :key="img.key || img.url"> ... </div>
     </template>
   </VueDraggable>
   ```
2. 项目内其它组件（ProductDetailBlocks、PropertyPanel、ai-config）均按此写法，新增拖拽列表一律对齐
3. 排查此类问题时直接核对组件源码渲染逻辑（`node_modules/vue-draggable-plus/dist` 中是否 `call(e.default)`），再对照模板插槽名

### 22.3 禁止事项

- **禁止**在 VueDraggable 中使用 `<template #item="{ element, index }">`（vuedraggable 旧 API）——插槽名不匹配被静默忽略，容器为空且无报错
- **禁止**看到"组件拿到数据、DOM 为空"就归咎于请求/缓存/构建，先核对插槽 API 与组件版本

**反例（2026-10-23）**：products-detail/index.vue 图片区误用 #item 插槽，商品 37 的 images 数组 9 条数据正常（接口/DB/MinIO 全通、无 JS 报错）但图片区渲染 0 张；改为 default 插槽 + v-for 后重建 admin，9 张图正常渲染。

*最后更新：2026-10-23*

---

## 23. 本地开发环境约束：Podman Machine 运维基线（强制）

> **背景**：podman machine（wsl 后端）的 ext4.vhdx 默认落在系统盘用户目录且动态扩展，`build --no-cache` 会产生大量中间层镜像使 vhdx 只增不缩，是系统盘主要占用源之一。2026-10 实测 vhdx 膨胀至 117.3 GB，系统盘可用仅 25.6 GB（8.9%），逼近处置水位。本章固化 machine 存储位置、重建、清理与监控约束。

### 23.1 machine 存储位置纪律（系统盘排除）

**铁律**：podman machine 的默认存储**必须排除系统盘（C 盘）**，系统盘严禁作为 machine vhdx 的存放位置。

**执行步骤**：

1. 用户未指定存储位置时，**必须先询问用户是否要指定位置**，禁止默认将 machine 建在系统盘用户目录
2. 用户已指定位置时，machine init / 重建必须落在该指定位置
3. **当前用户（老板）的指定**：存储位置 `F:\podman-machine`，网络模式 User mode networking（`UserModeNetworking=true`）
4. **禁止迁移策略**：本章不提供 vhdx 迁移方案（如 `wsl --export/import` 搬家、compact 后迁移等）；位置不符时走 §23.2 重建流程，重建前必须先备份

**当前基线（2026-11-11 重建后，以 `podman machine inspect` 为准）**：

| 项 | 值 |
|----|----|
| machine 名 | `podman-machine-default`（wsl 后端，rootless） |
| 磁盘上限 | 50 GiB（`--disk-size 50`） |
| 内存 | 4096 MiB（`--memory 4096`） |
| CPU | 8（`--cpus 8`） |
| 网络模式 | `UserModeNetworking=true` |
| vhdx 实体路径 | `F:\podman-machine\podman-machine-default\ext4.vhdx` |
| vhdx 告警阈值 | 45 GB（preflight `-MaxVhdxGB`），宿主盘剩余 20 GB |

**落盘实现方式（必须按此复现）**：`podman machine init` 没有指定存储路径的参数，`F:\podman-machine` 通过目录 junction 实现——

1. 直接 `podman machine init --cpus 8 --disk-size 50 --memory 4096`，vhdx 落 `C:\Users\<user>\.local\share\containers\podman\machine\wsl\wsldist\podman-machine-default\ext4.vhdx`
2. `wsl --shutdown` 释放文件句柄（否则报"另一个进程正在使用此文件"）
3. `Move-Item ...\wsldist\podman-machine-default F:\podman-machine\`（保持 `podman-machine-default\ext4.vhdx` 层级）
4. `cmd /c rmdir ...\wsl\wsldist` 删空目录，再 `cmd /c mklink /J ...\wsl\wsldist F:\podman-machine`

陷阱：`init` 前若残留 `wsldist` 目录或 junction（如上次中断），会报 `could not create wsldist directory: ... already exists`，必须先清空 `...\machine\wsl\` 下除 `cache` 外的所有内容再重试。

**反例（2026-10）**：默认路径 `C:\Users\<user>\.local\share\containers\podman\machine\wsl\wsldist\podman-machine-default\ext4.vhdx` 膨胀至 117.3 GB，系统盘仅剩 25.6 GB（8.9%）。

### 23.2 machine 重建纪律（高风险）

**铁律**：`podman machine rm`（或 `wsl --unregister`）会删除整个发行版，内部所有容器、镜像、Local Volumes 数据**全部丢失**。

**执行步骤**：

1. 重建前必须备份：卷数据用 `podman volume export` 或容器内打包；仅存本地的镜像先 `podman save` 导出
2. 重建属于 🔴 高风险操作，执行前必须向用户说明影响并**获得明确授权**
3. 重建后核对：machine 存储落在指定位置（§23.1）、`UserModeNetworking=true`、端口与 system connection 正常（ssh 端口可能被重分配，需更新 connection）

**反例**：曾出现 podman machine 启动后 ssh 端口冲突被重分配（56736→51528），未更新 system connection 导致后续命令失败。

**标准重建流程（save/load 版，2026-11-11 实测）**：

1. **备份**（落非系统盘，如 `G:\backup`）
   - `podman exec forge-postgres bash -c "pg_dump -U postgres -d forge --clean --if-exists -f /tmp/x.sql"` + `podman cp` 取回
   - 卷：`podman volume export <vol> --output <tar>`（postgres-data / minio-data / admin-assets-history / gateway-logs；redis-data 为缓存可跳过）
   - 镜像：`podman save -o images_forge.tar`（4 个 localhost/forge-*）+ `podman save -o images_base.tar`（postgres/redis/minio/rocketmq/nginx）
   - `docker\.env` 拷贝（gitignore 文件；compose 本体在 git 内不需备份）
2. **销毁**：`podman machine stop` → `podman machine rm --force` → `wsl --unregister <闲置 distro>`；残留目录用 `delete` 工具清理（禁止 shell 递归删除，会被安全策略拦截）
3. **重建**：按 §23.1 落盘流程 init + junction
4. **恢复**：`podman machine start` → `podman volume create` 5 个卷 → `podman volume import <vol> <tar>` → `podman load -i` 两组镜像 → `podman-compose --project-name docker -f docker\docker-compose.yml up -d`
   - **顺序铁律**：卷必须 import 完成后再 `up -d`，否则 postgres 会用空库初始化
5. **验证（不得省略）**：`information_schema` 表数 43、`products` 32 行、`alembic_version` 有版本、minio bucket（forge / product-images）、8002/health、8001/health、3000、8080、8080/admin/ 均 200、10 个容器 Up

### 23.3 无用容器与镜像清理

**触发条件**：磁盘水位告警、长时间未清理、`build --no-cache` 大量构建后。

**执行步骤**：

1. 先用 `podman system df` 查镜像/容器/卷的 SIZE 与 RECLAIMABLE，确认占用来源
2. 回收悬空镜像与无用对象：`podman system prune`（必要时加 `--volumes`，但须先确认卷无业务数据）
3. 关键陷阱：prune 后 vhdx **物理文件不会自动缩小**，要真正归还宿主磁盘需容器内 `fstrim` + `wsl --shutdown` + 压缩 vhdx（`optimize-vhd` / diskpart compact）
4. 清理动作涉及容器/镜像删除，执行前按 §21 核对影响范围

### 23.4 磁盘水位与 machine 监控

**触发条件**：每次环境操作会话、每周例行检查。

**执行步骤**：

1. 系统盘水位：可用 <15% 必须评估处置，<10% 必须立即处置并告知用户
2. 监控重点：`podman system df` 占用、machine vhdx 大小（主要占用源）、无用容器/镜像堆积
3. **machine 侧阈值**（与 `docker\preflight.ps1` 保持一致）：vhdx > 45 GB 告警（磁盘上限 50 GB，逼近即走重建而非 compact）；vhdx 所在盘（F:）剩余 < 20 GB 告警
4. 水位与占用情况必须在会话中如实同步给用户，禁止用"环境优化""整理"等中性词掩盖删除/清理动作

**反例**：仅凭 `build --no-cache` 成功就宣布环境健康，未核对磁盘水位，导致系统盘逼近 <10% 处置线才被发现。

---

## 24. 运行态版本一致性：分支 · 镜像 · DB 三方对齐（强制）

> **背景**：2026-11-12 admin「税费配置 / 支付通道」页面能打开，但所有接口返回 404「请求的内容不存在」。根因不是代码 bug，而是运行态三方版本错位：**DB 已迁到 `0054_tax_config_perms`、admin 镜像已是 feature 分支产物，但 backend 容器跑的是 dev 分支代码**（dev 上根本没有 `tax_config.py` / `payment_config.py`）。页面（前端产物）在、接口（后端代码）不在 → 典型"半套环境"。

**核心铁律**：`git checkout` 会改变运行态。backend 源码是 bind mount（`../backend/src:/app/src`），工作区切到哪个分支，容器内跑的就是哪个分支的代码——切分支等价于改线上代码，必须重启并验证，不能当作"只是本地操作"。

### 24.1 触发条件

- admin 页面能打开、菜单可见，但接口报 404「请求的内容不存在」/ 功能"莫名消失"
- migration 已执行（`alembic current` 已是新版本），但对应接口仍 404
- 刚从别的分支切回/切走、或他人分支与本分支交叉验证后
- 重构、拆模块、新增 admin 子路由后出现"某几个接口只在部分人环境存在"

### 24.2 排查口径：先做三方对齐，再查代码（禁止反序）

1. **确认后端源码来源**：`git branch --show-current` + 容器内核对文件是否真实存在，例：
   `podman exec forge-backend ls /app/src/forge/api/admin/v1/ | Select-String 'tax_config|payment_config'`
   文件不存在 → 根本不用往下查业务逻辑，问题在分支错位
2. **确认路由是否注册**：backend 的 admin 路由用 `_safe_include`（静默失败）注册，缺模块时**不报错、直接注册不到路由** → 表现为 404 而非 500，正是本坑特征。核对 `backend/src/forge/api/admin/v1/router.py` 的 `_safe_include(...)` 与目标文件是否同时存在
3. **确认 admin 产物来源**：容器内产物特征串 grep（§11.2），确认前端镜像构建自哪个分支的源码
4. **确认 DB 版本**：`podman exec forge-backend alembic current`，与代码分支携带的 migration 是否匹配
5. **三方一致后**才重启 backend（bind mount 改代码只需 `restart`，无需重建镜像）并做端到端验证（§10）

> 版本错位时的正确处置：把工作区切到**与镜像/DB 匹配的那个分支**（本例 `feature/payment-config-tax`），重启 backend，再做全链路验证；**不要**为了"让页面不报错"去临时补写接口。

### 24.3 快速判定 404 归属（前端 / 网关 / 后端）

1. 网关访问日志（`gateway-logs` 卷，§21）确认请求是否到达上游，未到达 → 网关路由问题
2. `curl 127.0.0.1:8002/openapi.json` grep 目标路径，直连后端就 404 → 后端未注册（99% 是 §24.2 第 1~2 步）
3. 直连 200、经 8080 404 → 网关/路由前缀问题，与代码无关

### 24.4 禁止事项

- **禁止**看到 admin 页面存在就断定后端接口已就位——前端产物与后端代码可以来自不同分支
- **禁止**把 `_safe_include` 的静默失败当作"路由配置正确"，新增模块时必须核对容器内文件与路由双存在
- **禁止**在报 404 时先改前端请求路径或加兜底提示，必须先证明问题在不在链路上
- **禁止**切分支后跳过重启与端到端验证就宣布修复完成（§10、§11）
- **禁止**在待合并分支未同步 dev 时直接跑合并脚本——本地 `scripts/*.ps1` 可能尚不存在（脚本由 dev 引入）

### 24.5 反例（2026-11-12）

现象：admin「站点 / 税费配置」提示"加载税费配置失败""请求的内容不存在"。误判方向为前端接口地址写错。实际 `git ls-tree dev` 确认 dev 分支的 admin 与 backend **都不含** tax/payment 配置代码，源码只在 `feature/payment-config-tax`；DB 已被该分支 migration 迁移过。处置：切到该分支 + `restart backend`，`tax-config / payment-config / tax preview / /admin/` 全部 200，未改任何业务代码。

---

## 25. Git 执行通道与写操作落地校验（强制）

> **背景**：2026-12-19 排查发现，在 agent 会话内嵌 shell 通道执行 git 写操作时，命令返回 `rc=0`、输出正常，但 `.git/refs` 下的引用**没有真正落地**（读回仍是旧值或文件不存在）；改用 WMI 独立进程（`Invoke-CimMethod -ClassName Win32_Process`）执行同一条命令则真实生效。已排除：仓库损坏（`git fsck --full` 0 error）、文件系统、Defender、Git 版本（Git for Windows 2.55.0.windows.3 与便携版 2.56.1.windows.2 均复现）、`core.fscache` / `core.preloadIndex` / `core.fsmonitor` / `core.ignorecase` / `core.longpaths` / `core.symlinks` / `maintenance.auto` / `gc.auto` / `core.hooksPath` 等配置项。结论：这是**执行通道差异**，不是仓库问题。

### 25.1 通道铁律

1. **写操作走独立进程**：`add` / `commit` / `merge` / `rebase` / `cherry-pick` / `revert` / `reset` / `checkout` / `switch` / `branch -d` / `stash` / `tag` / `update-ref` / `fetch` 后的引用更新 / `push` 等一切会改 `.git` 状态的命令，必须通过独立进程树执行（WMI `Win32_Process.Create` 拉起 `cmd.exe /c <bat>`，或 `Start-Process` / 计划任务），**不得**依赖 agent 会话内嵌 shell 直接调用 git。
2. **统一使用本机 Git**：固定 `D:\Program Files\Git\cmd\git.exe`（Git for Windows）。**禁止**使用 VS Code 内置 Git 面板 / SCM 做提交、合并、推送。
3. **路径含空格必须落 bat**：`D:\Program Files\...` 直接拼进 `cmd.exe /c` 会被空格截断（报 `'""d:\Program' 不是内部或外部命令`）。做法：把 `cd /d <repo>` + `"<git.exe>" <args> > <log> 2>&1` + `echo GIT_EXIT=%ERRORLEVEL%` 写进 `temp\_gitcmd.bat`，再由独立进程执行该 bat。
4. **每次写后必须校验落地**（不得跳过）：`git rev-parse <ref>`、`Test-Path .git\refs\heads\<branch>`、`git status --porcelain`。校验结果与预期不一致时按"未执行"处理，禁止宣布成功。
5. **只读查询可在会话 shell 执行**：`status` / `log` / `diff` / `show` / `rev-parse` / `ls-tree` / `fsck --no-progress` / `branch --show-current` 不改变引用，可直接跑；但合并、推送的结论判定必须以独立进程复核结果为准。
6. **远端操作先取代理**：`fetch` / `push` / `gh` 前按 §1.6 用 `scripts/get-proxy-port.ps1` 动态取端口并确认 listener OK，禁止写死端口。
7. **禁止绕过**：不得用 Base64 / 编码脚本规避上述通道要求；批处理与日志统一放 `temp/`（§12）。
8. **通道脚本纯 ASCII**：`temp/*.bat` / `temp/*.ps1` 不得含中文字面量（含注释、`Write-Host` 与内联标题）。中文标题 / 正文 / 提交信息一律外置为 UTF-8 文件，脚本内用 `Get-Content -Raw -Encoding UTF8`、`--body-file` 或 `git commit -F` 读取。原因与处置详见 §25.5。

### 25.2 标准模板

```bat
@echo off
cd /d D:\codeRepo\forge
"D:\Program Files\Git\cmd\git.exe" <subcommand> <args> > temp\git_last.txt 2>&1
echo GIT_EXIT=%ERRORLEVEL%>> temp\git_last.txt
```

```powershell
Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = 'cmd.exe /c D:\codeRepo\forge\temp\_gitcmd.bat'
}
# 等 ProcessId 退出后读 temp\git_last.txt，再用 git rev-parse 校验引用
```

会话内可复用封装：`temp\rungit.ps1 -GitArgs "<subcommand>" -Log <日志路径>`（临时件，不提交）。

### 25.3 禁止事项

- **禁止**在 agent 会话 shell 内直接 `git commit` / `merge` / `push` 后宣布"已合入"
- **禁止**用 VS Code Git 手动补做提交 / 合并来"绕过"通道问题
- **禁止**把 `rc=0` 当作成功凭证——必须读回引用校验
- **禁止**在未确认 `.git` 下 `*.lock` 数量为 0 时重试写操作（先 `Get-ChildItem .git -Recurse -Filter *.lock`）
- **禁止**让合并流程跑在会话 shell 里：`scripts/merge-dev.ps1`、`scripts/code-review-gate.ps1` 同样必须由独立进程拉起

### 25.4 反例（2026-12-19）

`git update-ref refs/heads/_verify/a/b <sha>` 在会话 shell 返回 `rc=0` 且无任何报错，但 `Test-Path .git\refs\heads\_verify\a\b` 为 False；同一条命令经 WMI 独立进程执行后该引用真实存在。当时误判方向指向"仓库损坏 / Git bug"，实际根因是执行通道。

### 25.5 脚本编码与中文载荷处置（2026-12-28 补，强制）

> **背景（TM-10 复盘）**：`temp/pr_tm10.bat` 与 `temp/pr_tm10.ps1` 内写有中文字面量（PR 标题、`Write-Host` 中文），执行后日志文件完全没有生成、`.ps1` 报 `CLIXML` 语法解析错误、退出码未落盘。根因：**UTF-8 无 BOM 的脚本被 PowerShell 5.1 按系统 ANSI（GBK）解析**，中文多字节序列破坏语法，脚本在第一条语句之前即失败。判定为**稳定复现**（同形态至少 2 次，脚本连首行日志都没写出）。改法：通道脚本保留纯 ASCII，中文载荷外置到 UTF-8 文件。

1. **通道脚本纯 ASCII**：`temp/*.bat` / `temp/*.ps1` 内禁止出现任何非 ASCII 字符——包括注释、`Write-Host` 提示语、内联 JSON 与标题字符串。需要中文说明时写在 UTF-8 文件里，不写在脚本里。
2. **中文载荷必须外置**：PR 标题 / 正文、commit message、评审意见等中文内容写入 UTF-8 文件（如 `temp/pr_title.txt`、`temp/commitmsg.txt`），脚本内用 `Get-Content <path> -Raw -Encoding UTF8` 读取，或改用 `gh pr create --body-file`、`git commit -F`。
3. **落盘编码显式声明**：`Set-Content` / `Out-File` 一律带 `-Encoding UTF8`；bat 内需要读中文文本时先 `chcp 65001`，或改为由 PowerShell 读取后传参，禁止依赖默认代码页。
4. **退出码必须紧随命令**：`echo RC=%ERRORLEVEL%`（bat）必须在对应命令执行后**立即**输出，不得放到脚本末尾统一输出——否则中间命令的退出码会被后续命令覆盖。
5. **日志缺失即视为未执行**：脚本执行后先确认日志文件存在且含退出码，再按 §25.1 第 4 条回读 ref。日志未生成时，判定为"脚本未执行"，**不得**认定"命令已成功"。同理，进度流 / `CLIXML` 包裹的输出不可作为成功判定依据，须以 `cmd /c "<cmd> > <log> 2>&1 & echo RC=%errorlevel%"` 形式取纯文本日志。
6. **编码类失败不重试**：脚本编码与代码页不匹配是**确定性失败**，重跑同一脚本不会变好。命中症状（无日志 / 语法错 / 中文乱码）时直接按第 1–2 条改写脚本，禁止换机器、清缓存或反复重试。

**禁止事项**：

- **禁止**在 bat / ps1 内内联中文标题、正文、提交信息与提示语
- **禁止**用 `> nul` 或静默重定向抹去脚本输出
- **禁止**在日志缺失时凭记忆宣布"命令已执行"
- **禁止**把编码不匹配当成偶发问题、靠重试掩盖

**反例（2026-12-28）**：`temp/pr_tm10.bat` 含中文 PR 标题 → 执行后 `temp/pr_tm10.log` 未生成、无退出码；`temp/pr_tm10.ps1` 含中文 `Write-Host` → 报 `CLIXML` 解析错误。改为纯 ASCII 的 `temp/pr_tm10b.ps1` + 中文标题存 `temp/pr_title.txt`（`-Raw -Encoding UTF8` 读取）后一次成功。同轮 `git commit` 因 CLIXML 进度流包裹输出被误判为失败，改用 `cmd /c "... > temp\commit.log 2>&1 & echo RC=%errorlevel%"` 后判定可靠。

---

## 25.6 脚本写入仓库文件时的字节换行纪律（强制）

> **背景（TM-16 复盘）**：PR #134 通过 GitHub API 上传工作区文件字节时，本机工作区文件为 CRLF，API 以二进制方式直接落盘到仓库存储层。仓库原有文件均为 LF；上传完成后仓库内四个文档整文件翻转成 CRLF，导致后续 `git diff dev HEAD` 显示数千行无意义改动、分支净改动失真。根因：**GitHub API / 脚本直传的是工作区原始字节，未做 LF/CRLF 转换**。判定为稳定复现——同一组合条件必现整文件翻转。规则：凡经 GitHub API 或脚本写入仓库文件的通道，必须以仓库存储字节为准（LF），不得把带 `\r\n` 的工作区字节直接传入 API。

1. **上传前统一转 LF**：经 `gh api` 或脚本向仓库写文档时，读取工作区内容后立即做 `CRLF → LF` 转换再传参，禁止原样透传。PowerShell 示例：
   ```powershell
   $content = Get-Content .\docs\xxx.md -Raw -Encoding UTF8
   $lf = ($content -replace "\r\n", "`n")
   # 再将 $lf 作为 body 传给 gh api PUT/PATCH …
   ```
   bat 中可先生成临时 LF 副本：`powershell -NoProfile -Command "$c=[System.IO.File]::ReadAllText('.\\docs\\xxx.md'); $c=$c.Replace(\"`r`n\",\"`n\"); [System.IO.File]::WriteAllText('temp\\\xxx.lf.txt',$c,[Text.UTF8Encoding]::new($false))"`，之后提交该副本而非源文件。
2. **优先复用已知的 LF 模板**：若修改对象是已有 LF 格式的文档（如本项目的 `docs/DEV-RULES.md`、`docs/API-REFERENCE.md`），可直接在本地编辑时保持 LF（VS Code 状态栏选 LF 或 `git config core.autocrlf input` 临时生效），避免额外转换步骤出错。
3. **批量/自动化场景加校验**：涉及多文件写入时，先抽取任意一个已知 LF 的跟踪文件（如 `docs/DEV-RULES.md`）做仓库基准抽检：`git ls-tree HEAD -- docs/DEV-RULES.md | git cat-file blob > temp\_check.lf`，再用 `Select-String "`r"` 统计其 `\r` 数量应为 0；非 0 说明仓库本身已是 CRLF，应改用对应策略。**禁止**在未确认仓库基准的情况下盲目转换。
4. **写操作后回读验证**：API 返回成功后，立即用 `git show HEAD:<路径> | Select-String "\r"` 抽查目标文件是否仍含 `\r`；发现含 `\r` 即视为失败，需重新走第 1 条转换流程。

**禁止事项**：

- **禁止**将工作区的 CRLF 字节不经转换直接传给 GitHub API 或任何写仓库的脚本
- **禁止**凭"文件能打开"判断写入成功——必须复查仓库实际字节
- **禁止**跳过 LF 校验就合并分支或打 tag

**反例（2026-12-28）**：TM-16 PR #134 经 GitHub API 直传工作区字节 → 仓库内 `CHANGELOG.md`、`TODO-MASTER.md`、`REQUIREMENT-ADMIN.md`、`DEVELOPMENT-LOG.md` 全部由 LF 翻转为 CRLF，`git diff dev HEAD` 报出上千行无意义改动；修复方式为从 `HEAD` 检出原始 LF 版本并重写四文件（见 `temp/fix_eol*.py`）。同轮诊断表明核心问题不在权限，而在「工作区 CRLF × API 二进制落盘」这一固定组合。

---

## 26. 文档 · 待办 · CHANGELOG 自动同步（强制）

### 26.1 触发时机

以下任一事件发生后，**必须在同一次任务内完成同步**，不得"下次再说"、不得只改代码：

| 事件 | 同步要求 |
|------|----------|
| 新功能 / fix 合入稳定分支（`dev`） | 全量同步（见 26.2） |
| hotfix 合入 `main` 后回灌 `dev` | 全量同步 |
| 功能只完成一部分（无论是否合入） | 写入完成进度与后续规划（见 26.3） |
| 方案在实现中变更（与文档记载不一致） | 回填文档实际实现与证据位置 |

**精度要求**：同步内容必须有证据，格式为 `文件路径:行号`、`表名`、`migration 编号` 或 `commit sha`。禁止"已优化""基本完成"这类无证据表述。

### 26.2 必须同步的载体

| 载体 | 要求 |
|------|------|
| `CHANGELOG.md` | 写入 `[Unreleased]`，按 新增 / 变更 / 修复 / 测试 / 验证 归类；每条写明模块与关键文件路径；同一批改动合并为一条，不拆成多行流水账 |
| `docs/TODO-MASTER.md` | 完成项移入"已核实完成"表并附证据；新增缺口登记新编号；被关闭项注明关闭原因（已完成 / 随功能下线 / 决策变更） |
| 受影响设计文档 | 实际实现与方案有偏差时回填真实路径与行号；方案整体失效时在头部标"状态核实（日期）… 本文档转为历史记录"，正文不删除 |
| `docs/API-REFERENCE.md` | 新增或变更接口必须更新路径、入参、响应结构、错误码 |
| `docs/DEVELOPMENT-LOG.md` | 记录本批次的关键决策与踩坑（可选，重大改动必填） |

**同一批次只做一次同步提交**，提交信息格式 `docs(sync): <批次名> 文档同步`，与代码提交分开。

### 26.3 未完成事项的写法（强制字段）

未完成的项一律禁止只写"进行中"，必须包含以下五项：

1. **完成进度**：`已完成子项 / 总子项`（如 `3/7`），不得用百分比代替可数的子项
2. **已完成子项清单**：逐条列出，附证据位置
3. **未完成子项清单**：逐条列出
4. **阻塞原因分类**：`代码未写` / `待凭证` / `待决策` / `待环境验证` 四选一，并写明具体卡点
5. **后续规划**：下一批次要做的动作 + 前置条件（前置未满足时明确写出）

### 26.4 执行步骤

1. 合并或阶段性完成后，先用 `git log --oneline -1` 记录对应提交，作为同步证据
2. 逐条对照需求核对状态，更新 `docs/TODO-MASTER.md` 的状态列、进度、证据列
3. 更新 `CHANGELOG.md` 的 `[Unreleased]`
4. 更新受影响的设计文档与 `API-REFERENCE.md`
5. 提交同步改动（`docs(sync): ...`），不与代码提交混在一起
6. 回复中用 `yyb-product` 声明被同步的文档

### 26.5 反例

- **只改代码不改文档**：2026-12-19 核查发现 5 份文档（双履约、客户管理、图片保护、反向代理网关、DIY 装修）标着"待实施 / 23% 实施中"，但对应 migration 与 CRUD 端点早已在 `dev`，导致后续会话按旧文档误判优先级、重复认领
- **未完成只写"进行中"**：无子项进度、无阻塞点，接手方无法判断能否继续
- **CHANGELOG 写"其他优化"**：无模块、无路径，日后无法回溯改动范围

---

## 27. Git 仓库元数据损坏排查与修复（packed-refs / refs / 锁文件）（强制）

> **背景**：2026-12-25 推送 TM-05/TM-06 分支时，`git fetch` 持续报 `fatal: unexpected line in .git/packed-refs: ^d754d5a...`，`git for-each-ref refs/heads` 报 `warning: ignoring ref with broken name refs/heads/dev?` 与 `refs/heads/feature/auth-cookie-refresh?`，`git push origin feature/auth-cookie-refresh` 报 `src refspec ... does not match any`。根因不是对象库损坏，而是 `.git/packed-refs` 元数据被破坏：**换行为 CRLF**（Git 把 `\r` 计入 refname，本地分支名实际变成 `dev\r` / `feature/auth-cookie-refresh\r`）、**尾部遗留孤立 `^<sha>` peel 行**（其父 ref 行已被删除）、**文件带 UTF-8 BOM**；另有 0 字节 `.git/objects/maintenance.lock` 阻塞引用维护与写回。全程 `git fsck --no-progress --no-dangling` 为 0 error，说明**对象库健康与引用层损坏必须分开判定**。本节与 §25 互补：§25 管"命令是否真的落地"，本节管"仓库元数据本身是否可信"。

### 27.1 排查顺序（禁止跳步）

1. **先分两层定位**：`git fsck --no-progress --no-dangling` 判定对象库；`git for-each-ref refs/heads` 判定引用层。两者结论分开记录，**禁止**用 fsck 通过就宣布仓库健康。
2. **读 packed-refs 首尾**：首字节为 `EF BB BF`（BOM）、任意行带 `\r`、末尾出现没有父 ref 行对应的 `^<sha>`，三者任一命中即判定为损坏。
3. **量行尾符**：统计 `\r` 数量，结果必须为 `0`；非 0 一律按 CRLF 损坏处理。
4. **校验对象完整性**：`git for-each-ref --format='%(objectname) %(refname)'` 全量导出后逐个 `git cat-file --batch-check`，缺失数必须为 `0`（本次 106 个引用缺失 0）。
5. **查锁文件**：`Get-ChildItem .git -Recurse -Filter *.lock`；任一为 0 字节且无 git 进程持有，判定为死锁残留。

### 27.2 修复铁律

1. **先备份**：改写 `.git/packed-refs` 之前，必须先复制到 `temp/`（§12），修复动作与备份路径写入回复。
2. **写回必须 LF + 无 BOM**：只用 `[System.IO.File]::WriteAllText($path, $text, (New-Object System.Text.UTF8Encoding($false)))`。**禁止** `Set-Content` / `Out-File` / `>` 重定向默认写回——Windows PowerShell 默认 CRLF，等于把本次故障原样复制一遍。
3. **只删孤立 `^` 行**：每删除一条必须能说出"其父 ref 行不存在"这一理由；其余行一律不动，禁止顺手 repack、重排、去重。
4. **清锁前先证明是死锁**：`0 字节 + 无进程持有` 才可删（`HEAD.lock` / `packed-refs.lock` / `AUTO_MERGE.lock` / `objects/maintenance.lock` 均按此判据）；非空 lock 说明有操作在进行，删除会造成二次破坏。
5. **修复后必须验证三件套**：`git fetch origin --prune` 退出码 `0` 且无 warning；`git for-each-ref refs/heads` 分支数与预期一致且无 `broken name`；`git status -sb` 工作区 clean。
6. **引用用命令写，不用文本编辑**：补齐跟踪引用用 `git update-ref refs/remotes/origin/<branch> <sha>`；**禁止**手工编辑 `.git/refs/**` 文件，**禁止**对 `HEAD` 取 sha 后再写回。
7. **应急推送用完整 SHA**：refname 解析异常时，可用 `git push origin <full-sha>:refs/heads/<branch>` 绕过本地引用解析。该通道**仅作应急**：事后必须先修好元数据再回到常规流程，且必须在回复中如实说明"本次用 SHA 直推"。

### 27.3 禁止事项

- **禁止**在元数据损坏未修复时执行 `git gc`、`git repack`、`git prune`
- **禁止**删除或重建 `.git` 目录来"图省事"
- **禁止**用 CRLF / 带 BOM 的文件写任何 Git 元数据
- **禁止**跳过 `git fsck` 与 ref 数量核对就 `push`
- **禁止**把 `warning: ignoring ref with broken name` 当无害提示忽略——它意味着该分支在本地根本不可见，后续 push/fetch/合并全部失效

### 27.4 反例（2026-12-25）

修复前 `git push origin feature/auth-cookie-refresh` 稳定报 `src refspec ... does not match any`，一度被误判为空分支或权限问题；实际是 `packed-refs` 的 CRLF 让 refname 带上了 `\r`。转 LF 后 `CR: 107 -> 0`，53 个 heads 全部正常解析，`git fetch origin --prune` 一次通过，`git fsck` 与 `cat-file --batch-check` 复核缺失对象 0 个。

### 27.5 复发形态：死锁残留导致 ref 写入静默失效（强制）

> **背景（2026-12-25 同日复发）**：§27 修复后再次出现"引用层看似正常、写入却不生效"的形态：`git update-ref refs/heads/<branch> <sha>`、`git reset`、`git fetch origin` 全部退出码 0 却没有任何落盘，`git rev-parse origin/dev` 长期停在旧值，`scripts/merge-dev.ps1` 在 push 成功后误报 `Push not synced`。根因是 `.git/objects/maintenance.lock`（0 字节）被反复生成，自动维护持锁失败后一切 ref 更新被静默丢弃。判据：`.git` 下存在 0 字节 `*.lock` + 无 `git` 进程 + `packed-refs` 的 mtime 早于最近一次 fetch/push。

1. **判据先于动作**：`git rev-parse <ref>` 与 `git ls-remote origin <ref>` 不一致时，先按 27.1 第 5 条查锁，**禁止**直接改 `.git/refs/**` 或反复 `reset`。
2. **标准处置序**：清死锁 → 关闭自动维护（`git config --local maintenance.auto false`、`gc.auto 0`、`gc.autoDetach false`）→ 显式 refspec 刷新（`git fetch origin '+refs/heads/<b>:refs/remotes/origin/<b>'`）→ `git pack-refs --all --prune` 固化 → 复核 `git rev-parse` 与 `git ls-remote` 一致、`git status` clean。
3. **远端为准**：只要 `git ls-remote origin <ref>` 与本地分支一致，即判定推送已成功；本地跟踪引用错误只做 `pack-refs` 修复，**不得**因此重新执行 `merge-dev.ps1` 或再次 merge。
4. **工作区被清空的恢复**：`git status` 出现大面积 ` D` 且无 ` M`/`??` 时（checkout 中断所致），用 `git checkout -- .` 从 index 恢复；恢复前必须先确认无本地未提交改动，**禁止**直接 `reset --hard`。
5. **脚本一致性**：任何"pushed / synchronized"后的自动校验，必须先清死锁、用显式 refspec 刷新，并在失败前用 `git ls-remote` 复核远端真值，避免把引用层故障误报为推送失败（`scripts/merge-dev.ps1` 已按此加固）。
6. **写操作后必须回读 ref（2026-12-25 补充）**：`git switch -c`、`git commit`、`git fetch` 退出码 0 **不等于** ref 已落盘。三者均实测出现"报告成功但目标 ref 未变/未生成"：`switch -c` 后 `rev-parse HEAD` 报 `ambiguous argument 'HEAD'`、`git status` 出现全量 `A`；`commit` 后 `git log -1` 仍为父提交；`fetch` 报 `a870e7e..881c441 dev -> origin/dev` 但 `rev-parse origin/dev` 仍旧值。判定：`refs/heads/**` 无 loose 文件、`packed-refs` 仍为旧 SHA、`.git` 下无 `*.lock`。处置：按第 2 条以无 BOM + LF 重写 loose ref 指向目标 SHA，`git pack-refs --all --prune` 固化，再 `rev-parse` 回读一致才继续下一步；禁止因此重复 `commit` 或重建分支。
7. **ref 丢失后产生的孤儿提交必须用 `commit-tree` 重建父链（2026-12-25 补充）**：第 6 条形态下若紧接着做第二次 `commit`，Git 因当前分支无历史而把新提交写成 `commit (initial)`——即**无 parent 的根提交**，内容对但历史断裂，直接推送会把整段分支历史替换成单个根提交。判据：`git cat-file -p <sha>` 输出无 `parent` 行、reflog 出现 `0000000... <sha> commit (initial)`、`git rev-list --count <base>..HEAD` 与预期提交数不符。处置：①从 `.git/logs/HEAD` 与 reflog 定位真实提交 SHA；②用 `git commit-tree <孤儿提交 tree> -p <应属父 SHA> -m "<原提交信息>"` 生成新提交，**保留原 tree 不动**；③以无 BOM + LF 写回 `refs/heads/<branch>`；④回读 `git log --format='%h %p %s'` 确认父链为 `<base> → <fix> → <test>`，`git status` clean，`git rev-list --left-right --count <base>...HEAD` 与预期一致。**禁止**用 `git reset --hard`、`git rebase` 或重新 checkout 分支来"修历史"——在 ref 不可靠时这些命令会再次制造丢失。

### 27.6 复发形态：`refs/heads` 子目录被外部清理导致带 `/` 的分支全部丢失（2027-01-03 补，强制）

> **背景（2027-01-02~03，TM-12 提交期间）**：提交前 `git rev-parse HEAD` 正常返回 `1327dc1`，首次 `commit` 因 hook 缺 node 失败后重试，随即出现 `fatal: your current branch ... does not have any commits yet`、`HEAD` 解析为 unborn、`git status --porcelain` 把整仓文件显示为 `A `（index 完好，106 KB）。排查发现 `.git/refs/heads` 下**只剩顶层文件，`feature/`、`fix/`、`docs/`、`test/`、`backup/` 等子目录连同其中 13 个分支引用全部消失**，而 `.git/logs/refs/heads/**` 的 reflog 仍在；同时 `.git/AUTO_MERGE.lock`、`HEAD.lock`、`index.lock`、`packed-refs.lock` 反复以 0 字节重建。判定：本机存在工具侧自动清理行为，持续移除 `.git` 下的**子目录与 0 字节锁**，顶层文件不受影响。属稳定复现（同一次任务内 4 次重建后再次被删）。

1. **判据（先判定再动手）**：`git rev-parse HEAD` 报 `ambiguous argument 'HEAD'` 或 `branch does not have any commits yet`，且 `.git/refs/heads` 下**没有子目录**、`.git/logs/refs/heads/**` 有内容、无 `git` 进程 → 判定为引用被外部清理，**不是**仓库损坏，**禁止** `fsck` 重写、`reset --hard`、重新 `checkout` 或重建分支。
2. **恢复口径（reflog 为真值）**：遍历 `.git/logs/refs/heads/**`，取每个文件**最后一行**的 new-SHA，对缺失的 ref 执行 `git update-ref refs/heads/<name> <sha>`；恢复后回读 `git for-each-ref refs/heads` 与 `git rev-parse HEAD` 校验。`git status` 从"全量 `A `"恢复为仅真实改动，即为修复成功的判据。
3. **分支命名规避（关键）**：本形态下含 `/` 的分支名必然不持久。**新建工作分支一律使用无斜杠名**（如 `tm12-shipping-providers`），推送时显式改写到远端规范名：`git push origin <local>:refs/heads/feature/<name>`；`-u` 写入 upstream 配置可能因 `.git/config.lock` 被清理而失败，失败不影响推送结果，以 `git ls-remote` 为准。
4. **锁清理前置于每次 git 写操作**：`AUTO_MERGE.lock` / `HEAD.lock` / `index.lock` / `packed-refs.lock` 四类 0 字节锁必须在 `add` / `commit` / `push` 前统一清除（`attrib -r -h -s` 后 `del /f /q`），否则报 `Unable to create '.../.git/index.lock': File exists`。**注意**：`for` 循环内混用变量与重定向曾导致清除无效，务必单条执行并回显 `DEL_RC`。
5. **hook 不可绕**：本形态诱因之一是 hook 缺 node（`node: command not found`）。处置是**在提交脚本内注入 fnm node 路径**（`C:\Users\<user>\AppData\Roaming\fnm\node-versions\v<ver>\installation`），**禁止** `--no-verify`。若 hook 内 `uv` 不可用而跳过 backend 门禁，必须在容器内独立执行 `ruff check` / `ruff format --check` / `mypy`，并在 PR 与回复中**显式披露**跳过原因与替代证据。
6. **收尾必做**：提交与推送完成后，必须同时回读 `git log --oneline -3`、`git status --porcelain`（应为空）、`git ls-remote origin refs/heads/<branch>`（SHA 与本地一致）三件套；`dev` 未被移动也必须核对。

---

## 28. 故障复盘双问：偶发判定与规则归纳（强制）

> **背景（2026-12-25）**：同日连续处理 4 类故障——`packed-refs` CRLF（稳定复现）、0 字节 `maintenance.lock` 致 ref 写入静默失效（偶发但可命名触发条件，当日复发两次）、`test-frontend` 依赖审计失败（稳定复现）、`src refspec matches more than one`（稳定复现）。其中"偶发"形态被当作一次性噪音跳过，直接导致同日复发。故把"故障修好之后再多想一步"固化为强制收尾动作。

**触发时机**：任何故障处理完成后（修复成功或明确失败），在进入下一任务之前，**必须**完成本节两问并在当轮回复中给出结论。故障范围包括但不限于：CI 红灯、构建/镜像失败、部署失败、接口异常、容器或服务不可用、Git 引用层异常、数据异常、脚本误报、性能骤降。

### 28.1 第一问：偶发还是稳定复现（必须给证据，禁止凭感觉）

1. **复现尝试**：相同条件下重复同一操作 ≥2 次，记录命中次数（如 `3/3`、`4/5`），并写明"相同条件"具体指什么。
2. **条件变量表**：逐项核对并标注"已控制 / 未控制"——时间窗、代理与网络、并发与锁、容器/进程状态、依赖版本、缓存与旧产物、工作区是否 dirty、执行通道（agent 会话 shell 与独立进程，见 §25）。
3. **证据留痕**：命令原文、退出码、关键日志/异常栈、文件 mtime 与 size、commit SHA、锁文件存在性。只写"重启后好了"不构成判定。
4. **结论三选一**（必须落到其中一个）：
   - **稳定复现**：相同条件必现，可写成判据；
   - **偶发可解释**：触发条件可命名（例："存在 0 字节 `*.lock` 且无 `git` 进程"）；
   - **偶发不可解释**：必须登记观察窗口与下次触发判据，不允许静默结案。
5. **禁止**把清理/重启后恢复当作偶发证据；未定位根因时要明说"未定位"，并给出下一次的识别特征。

### 28.2 第二问：修复方法能否归纳成规则（必须给落点）

**归纳门槛（满足任一条即必须固化）**：

1. 相同形态已发生 ≥2 次（含跨日复发）；
2. 根因属于可预防的流程 / 工具 / 纪律缺口；
3. 修复动作可枚举为可执行 SOP；
4. 判定口径可写成"触发条件 + 正确做法 + 禁止事项"；
5. 已有现成章节可挂靠（补子条款优于新开章节）。

**落点选择**（先检索现有章节，按 §17 第 4 步优先级判断，禁止重复建设）：

| 问题性质 | 落点 |
| --- | --- |
| 项目开发流程 / 纪律 / 验证口径 | 本文档（新章节或现有章节子条款） |
| 环境、容器、机器基线 | `docs/INFRA-BASELINE.md` |
| Git 通道与引用层 | §25、§27（含 §27.5） |
| 领域知识、架构约定 | 对应 `docs/` 设计文档 |

**不固化也必须留痕**：偶发不可解释、或单次纯外部故障（上游 registry 5xx、第三方服务抖动），需在当轮回复中记录"未固化原因 + 观察项 + 复发判据"；已合入稳定分支的，按 §26 同步 `CHANGELOG.md`。

**固化后动作**：按 §7.5 同步 `docs/DEV-RULES-INDEX.md`（映射 + 变更记录），按 §17 第 5 步用 `yyb-product` 声明被修改文件，并告知用户新增/修改的规则条目。

### 28.3 当轮回复格式（强制）

收尾回复中必须包含下表（无故障轮次不适用）：

| 故障 | 偶发/稳定 | 证据 | 修复 | 规则落点 |
| --- | --- | --- | --- | --- |
| 例：`packed-refs` CRLF 致 `src refspec` 不匹配 | 稳定复现 | 同条件 3/3，CR 107 处 | 转 LF + `pack-refs` | §27.1 |
| 例：0 字节 lock 致 ref 静默失效 | 偶发可解释 | 同条件 4/5，判据=lock 存在且无 git 进程 | 清锁 + 关自动维护 + 显式 refspec | §27.5 |

### 28.4 禁止事项

- **禁止**修复后不复盘直接进入下一任务；
- **禁止**用"偶发"作为免复盘理由；
- **禁止**把一次性环境抖动写成宽泛规则（规则必须可执行、可验证、可检索）；
- **禁止**只改规则不更新索引（§7.5）、只改文件不声明产出（§17）；
- **禁止**用"已修复"替代证据链——没有证据即视为未完成判定。

### 28.5 反例（2026-12-25）

`git switch -c fix/...` 返回 0 但 `refs/heads/fix/*` 未落盘、`git fetch` 报告已更新但 `origin/dev` 仍为旧值：首轮被判为"偶发一次性"跳过、未固化，当日复发两次；固化 §27.5 后，同类形态凭"0 字节 lock + 无 git 进程 + `packed-refs` mtime 偏旧"判据在数分钟内定位。说明偶发形态同样可规则化，且不固化的代价是可复现的复发。

---

## 29. 写事务提交时机：写后读一致性（强制）

> **背景（2026-12-29）**：TM-09 端到端验证发现 `POST /api/v1/pets/` 返回 `201` 后**立即**请求 `GET /api/v1/pets/{id}/recommendations`，同条件 5 轮中 3 轮 404，`GET /api/v1/pets/{id}` 同样 404；而数据库内记录已存在、`owner_id` 与 token 用户一致。根因：`SQLAlchemyPetProfileRepository.create()` 只 `await db.flush()`，真正的 `commit()` 由 `get_db` 依赖在**响应发送之后**执行，客户端在提交完成前读到的是未提交状态。同形态此前已在 auth 域出现过一次——`GET /auth/me` 偶发 404 `USER_NOT_FOUND`，CHANGELOG 已记录"会话变更改为端点内显式 `await db.commit()`"的修复。按 §28 门槛（相同形态 ≥2 次、可执行 SOP、可写成"触发条件 + 正确做法 + 禁止事项"）固化本节。

**铁律**：任何写端点（`POST` / `PATCH` / `PUT` / `DELETE`）必须在**返回响应之前**显式 `await db.commit()`。禁止依赖 `get_db` 依赖 teardown 阶段的提交来保证"写后立即读"可见性。

### 29.1 正确写法

```python
payload = pet.to_dict()      # 1. 先把响应载荷取出来
await db.commit()            # 2. 再提交，保证客户端收到响应时已落库
return payload               # 3. 最后返回
```

三步顺序不可颠倒：ORM `expire_on_commit` 默认开启，`commit()` 之后再访问 ORM 属性会触发懒加载，在 async 会话下报 `MissingGreenlet`。

### 29.2 执行步骤

1. **端点内提交**：写端点收尾按 §29.1 三步走；仓储层保持只 `flush()`，不把 `commit` 下沉到仓储。
2. **写后读实测（新增 / 修改写端点后必做）**：写请求返回后**不插入任何其他请求**，立即读同一资源，连续 ≥5 轮。参考脚本 `temp/diag_race.ps1`：注册 → 循环「创建资源 → 立即 GET 详情 → 立即 GET 关联资源」。期望 5/5 成功；出现任一 404 或旧值即判定未修复。
3. **三类写操作都要覆盖**：`create` / `update` / `delete` 逐个验证（更新后立即读应见新值，删除后立即读应 404）。
4. **横向巡检**：`api/` 下所有写端点对齐本规则。截至 2026-12-30（TM-17 / PR #141）已完成全量审计：`api/v1` 全域与 `api/admin/v1` 17 个端点已对齐；`admin/v1/ai_config.py`、`admin/v1/supplier_sources.py`、`api/v1/ai.py` 由 service 层提交（`_save_store()` / `supplier_source_service` / `ai_chat_service`），端点内**不重复** `commit()`；纯只读与外部调用端点（`check-names` / `search-similar` / `forensics-verify` / `test_channel` / `preview_tax`）不适用。
5. **走 repo 的批量操作同样适用**：归档 / 取消归档这类端点在 `repo.xxx()` 内只 `execute()` / `flush()`，`await db.commit()` 必须落在**端点内、`return` 之前**（如 `admin/v1/orders.py` 的 `archive_orders`、`shipments.py` 的 `archive_shipments`）。禁止因为「写操作在 repo 里」就默认已提交。
6. **审计方法**：用 AST 扫描 `api/` 下所有写端点，判定函数体内是否存在 `commit` 调用，未命中的再按调用链区分「端点内直接写库 / 经 service 已自提交 / 纯只读」。凭函数名或印象巡检会漏（`pets.py` 已修不等于其余域已修），扫描脚本每次横向审计都重跑。

### 29.3 禁止事项

- **禁止**依赖 `get_db` teardown 提交，把"响应已返回"当成"数据已落库"；
- **禁止**只修 `create` 不修 `update` / `delete`；
- **禁止**用前端重试、`sleep`、加大连接池等方式掩盖提交时序；
- **禁止**在 `commit()` 之后再读取 ORM 属性构造响应体；
- **禁止**把"重启后好了""重跑就过了"当作写后读已修复的证据（§28.1）。

### 29.4 反例

| 时间 | 域 | 表现 | 同条件命中 |
| --- | --- | --- | --- |
| 2026-12 上旬 | auth | `GET /auth/me` 偶发 404 `USER_NOT_FOUND`，refresh 轮换结果可能不落地 | 已修复，CHANGELOG 有记录 |
| 2026-12-29 | pets | `POST /pets/` 201 后立即 GET 详情 / 推荐返回 404，DB 内数据与 owner 均正常 | 修复前 3/5，修复后 5/5 |

---

*最后更新：2026-12-29*
