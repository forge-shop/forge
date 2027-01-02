# DEV-RULES 规则索引

> 本文档是 [DEV-RULES.md](./DEV-RULES.md) 的导航索引：按任务类型给出必读章节，并列出无条件全读的红线保底清单。
> 规则：**修改 DEV-RULES.md 时必须同步更新本文档**（见 DEV-RULES §7.5）；本文档本身被修改时同样要保证与 DEV-RULES 章节结构一致。

---

## 一、红线保底清单（无条件全读）

以下章节适用于**所有** Forge 开发任务，执行前必须完整阅读，不受任务类型影响，禁止以"任务简单"为由跳过：

| 章节 | 主题 | 必读理由 |
|------|------|----------|
| §1 | 版本管理 | 分支归集、命名、合并/CI 门禁；所有改动必须从 dev 切分支，禁止直改 dev |
| §3 | 部署策略 | 各端重建/部署规则（Admin 无 HMR 必须 `--no-cache`）、统一命令格式 |
| §9 | 会话启动上下文恢复 | 每次开工前必须实际检查 git 状态，禁止依赖对话摘要 |
| §12 | 临时文件与产物管理 | temp/ 目录纪律：测试产物入 temp/、交付物禁止入 temp/、清理触发条款 |
| §13 | 代码质量与安全检查 | 提交前质量门槛、安全红线（密钥/依赖审计/镜像漏洞） |
| §21 | 重建范围纪律与旧产物处置 | 禁止全量重建、必须核对 StartedAt、网关 access log 落盘 |
| §26 | 文档 · 待办 · CHANGELOG 自动同步 | 合入稳定分支后必须同步文档/TODO/CHANGELOG；未完成项必须写进度与后续规划 |

---

## 二、任务类型 → 适用章节映射

> 使用方式：红线保底清单（上表）**必读**；以下按任务类型追加必读章节。

| 任务类型 | 追加必读章节 | 说明 |
|----------|--------------|------|
| 后端 API / 服务代码修改 | §10、§11、§13.5、§14、§15、§24、§29 | 重建后必须端到端验证；提交前 hook 同参三连；涉 DB 走 migration 流程；接口 404 先做分支·镜像·DB 三方对齐；**写端点必须在返回响应前显式 `await db.commit()`，并做写后读 5 轮实测（§29）；走 repo 的归档类批量端点同样在端点内提交** |
| Admin 前端修改（admin/） | §2、§3.2、§8、§10、§11、§13.1、§18、§20、§22 | Admin 无 HMR 必须 `build --no-cache`；请求层/冻结/拖拽插槽专项规范 |
| portal-web 前端修改 | §2、§3.1、§8、§11、§13.1、§13.1.1、§13.4 | 类型检查以容器内 vue-tsc 为准；HMR 覆盖范围判断；**依赖 override 必须跟上 advisory 修复版本（§13.4）** |
| 数据库变更 / migration | §13.5.7、§14.1、§14.2、§15 | 容器内执行 alembic、变更前备份、失败回滚；**改列宽必须核对所有来源字段上限（列宽 ≥ 来源上限），请求模型补 `Field(max_length=<列宽>)`，超长返 422 不返 500** |
| 容器重建 / 部署 / 环境操作 | §2、§3、§16、§21、§23、§24 | 先查 INFRA-BASELINE；重建范围核对；访问统一走 127.0.0.1:8080；machine 存储排除系统盘、重建前备份；切分支等同改运行态，须重启验证 |
| 合并 dev / 发布 / 打 tag | §1.3、§1.4、§1.5、§1.6、§14.4、§15.1、§25、§27 | 先 CI 健康 → 用户验证通过 → 脚本合并；CI 查询优先 gh CLI；DoD 逐条满足；git 写操作走独立进程（§25）；**通道脚本必须纯 ASCII，中文标题/正文外置 UTF-8 文件（§25.5）**；**经 GitHub API / 脚本写仓库文件时，工作区 CRLF 必须先转 LF 再传入 API，禁止原样直传（§25.6）**；fetch/push 报 refspec 不匹配或 broken name 先按 §27 修元数据 |
| Bug 排查 / 故障定位 | §8、§10、§11、§18、§20、§22、§24、§27、§28 | 工作区神圣、先证明问题存在；接口 404「请求的内容不存在」先查运行态版本错位（§24）；**写操作刚返回就 404 / 读到旧值，先查写端点是否在返回前提交（§29）**；Git 引用异常按 §27 分层排查；**故障收尾必须完成 §28 双问**（偶发/稳定复现判定 + 规则归纳落点）；冻结/自愈/插槽专项 |
| Git 引用 / 仓库元数据异常（fetch 报 `unexpected line in packed-refs`、push 报 `src refspec ... does not match any`、`broken name`、`commit (initial)` 孤儿根提交、`update-ref`/`reset`/`fetch` 返回 0 却不落盘、脚本误报 `Push not synced`、HEAD 变 unborn / `refs/heads` 子目录消失） | §8、§12、§25、§27（含 §27.5、§27.6） | 先分层判定对象库（fsck）与引用层（for-each-ref），再查 packed-refs 的 CRLF / BOM / 孤立 `^` 行与 0 字节锁文件；`packed-refs` mtime 落后于最近 fetch/push 时按 §27.5 处置死锁残留；`HEAD` 解析为 unborn 且 `refs/heads` 无子目录时按 §27.6 用 reflog 重建引用并改用无斜杠分支名；远端以 `ls-remote` 为准，禁止重跑 merge 脚本或 `reset --hard`；索引重建用 `git read-tree HEAD`，避免 `git reset` 触发引用层异常 |
| 方案设计 / 行业对标评审 | §19 | 方案必须先对标权威实践再定稿，输出对比表 |
| 文档 / 规则更新 | §6、§7、§17、§26、§28 | 禁止 AIGC 水印，**提交前必须本地跑 `python scripts/check-aigc.py` 且 CI `aigc-guard` 通过（§6.2）**；**改规则必改本索引（§7.5）**；规则条目来源须经 §28 双问判定（偶发/稳定复现 + 可归纳性）；产出物 yyb-product 声明 |
| 功能交付 / 批次收尾（合入 dev 或阶段性完工） | §26 | 同一次任务内同步 CHANGELOG / TODO-MASTER / 受影响设计文档；未完成项写进度、阻塞分类与后续规划 |
| 会话启动 / 任务交接 | §9 | git 状态校验清单逐条执行 |
| 提交代码（通用） | §13.1、§13.2、§15.2、§25 | 质量门槛 + Git Hooks（hook 自带 node 版本守卫）+ Conventional Commits；写操作走独立进程；**提交信息写 UTF-8 文件用 `git commit -F`，脚本内不得内联中文（§25.5）** |

---

## 三、变更记录

| 日期 | 变更内容 |
|------|----------|
| 2026-10-24 | 新增 §23 Podman Machine 环境运维约束（存储排除系统盘 / 指定 F:\podman-machine + UserModeNetworking / 重建备份 / 清理 / 水位监控）；同步 DEV-RULES 与"容器重建/部署/环境操作"映射 |
| 2026-10-23 | 创建本文档：红线保底清单（§1/§3/§9/§12/§13/§21）+ 任务类型→章节映射；同步 DEV-RULES §7.5「改规则必改索引」、§12「temp 清理触发条款」 |
| 2026-10-27 | 新增 DEV-RULES §1.6「gh CLI 工具基线」；映射「合并 dev / 发布 / 打 tag」补充 §1.6（CI 查询优先 gh CLI） |
| 2026-11-05 | DEV-RULES §13.2 新增「hook 的 node 版本守卫」（`scripts/pre-commit.mjs` 自动切换 fnm 中 ≥22.13 的 node 并前置 PATH）；「提交代码（通用）」映射补充 §13.2 |
| 2026-11-11 | DEV-RULES §23 标题由「Podman Machine 环境运维约束」改为「本地开发环境约束：Podman Machine 运维基线」，明确其定位为本地开发环境约束（非项目业务规则），内容不变；与 §16「基础设施环境基线」边界：§16 管容器/网络/访问入口，§23 管 machine 存储与重建 |
| 2026-11-11 | §1.6「gh CLI 工具基线」代理条款修订：代理端口禁止写死，统一由 `scripts/get-proxy-port.ps1` 从 v2rayN 配置 `guiConfigs\guiNConfig.json` 的 `.inbound[0].localPort` 动态读取（运行时为 `mixed`，HTTP/SOCKS 同端口），脚本支持 `-Quiet`、`-Apply -RepoPath`；新增「执行步骤 0 先取端口」、禁止写死端口条目、2026-11-11 端口漂移反例 |
| 2026-12-19 | 新增 DEV-RULES §25「Git 执行通道与写操作落地校验」：固化 2026-12-19 排查结论（agent 会话 shell 通道执行 git 写操作 rc=0 但 `.git/refs` 未落地，WMI 独立进程执行真实生效；已排除仓库损坏/文件系统/Git 版本/多项 config）、通道铁律（写操作走独立进程、固定本机 Git、路径含空格落 bat、rev-parse 读回校验、禁止 VS Code Git）+ 标准模板 + 禁止事项；映射「合并 dev / 发布 / 打 tag」「提交代码（通用）」补充 §25 |
| 2026-11-12 | 新增 DEV-RULES §24「运行态版本一致性：分支 · 镜像 · DB 三方对齐」：固化 2026-11-12 admin 税费/支付配置接口 404 的根因（backend 跑 dev 代码、DB 已迁 feature 版本、admin 镜像为 feature 产物的三方错位）+ 排查口径（源码/路由/产物/DB 四步对齐、_safe_include 静默失败致 404、404 归属快速判定）+ 禁止事项；映射「后端 API」「容器重建」「Bug 排查」补充 §24 |
| 2026-12-19 | 新增 DEV-RULES §26「文档 · 待办 · CHANGELOG 自动同步」：合入稳定分支（dev）/hotfix 回灌/阶段性完工必须在同一次任务内同步 CHANGELOG · TODO-MASTER · 受影响设计文档 · API-REFERENCE；未完成项强制五项字段（子项进度、已完成清单、未完成清单、阻塞分类、后续规划）；同步内容须带 `文件:行号`/migration/commit 证据；同步提交独立为 `docs(sync): ...`。同步加入红线保底清单与「功能交付 / 批次收尾」映射 |
| 2026-12-25 | 新增 DEV-RULES §27「Git 仓库元数据损坏排查与修复（packed-refs / refs / 锁文件）」：固化 2026-12-25 推送 TM-05/TM-06 时 `git fetch` 报 `unexpected line in .git/packed-refs`、`git for-each-ref` 报 `broken name`、`git push` 报 `src refspec ... does not match any` 的根因（packed-refs 换行 CRLF 致 refname 带 `\r`、尾部孤立 `^<sha>` peel 行、UTF-8 BOM、0 字节 `objects/maintenance.lock`）＋分层排查顺序（fsck / for-each-ref / 行尾符计数 / `cat-file --batch-check` 校验 / 锁文件）＋修复铁律（先备份、LF 无 BOM 写回、只删孤立 `^` 行、清锁判据、验证三件套、`update-ref` 补跟踪引用、SHA 直推仅限应急）＋禁止事项；映射「合并 dev / 发布 / 打 tag」「Bug 排查 / 故障定位」补 §27，新增「Git 引用 / 仓库元数据异常」映射行 |
| 2026-12-25 | 新增 §27.5「复发形态：死锁残留导致 ref 写入静默失效」：固化同日复发时 `update-ref` / `reset` / `fetch` 返回 0 却无落盘、`merge-dev.ps1` 误报 `Push not synced`、`git switch -c` 造成 unborn HEAD 与 880 条 `A` 索引的根因（0 字节 `AUTO_MERGE.lock` / `packed-refs.lock` / `objects/maintenance.lock` 反复生成）＋处置序（清死锁 → 关闭自动维护 → 显式 refspec fetch → `pack-refs --all --prune` 固化 → `rev-parse` / `ls-remote` 复核）＋远端为准、禁止 `reset --hard`、索引重建用 `read-tree`、`merge-dev.ps1` 校验加固；映射「Git 引用 / 仓库元数据异常」补充 §27.5 |
| 2026-12-25 | 新增 §28「故障复盘双问：偶发判定与规则归纳（强制）」：任何故障处理完成后必须完成两问——①偶发还是稳定复现（复现尝试 ≥2 次记命中率、条件变量表、证据留痕、结论三选一：稳定复现 / 偶发可解释 / 偶发不可解释）；②修复能否归纳成规则（五条归纳门槛 + 落点表：本文档 / INFRA-BASELINE / §25·§27 / 设计文档；不固化须留痕未固化原因与复发判据）；附当轮回复必附的「故障｜偶发稳定｜证据｜修复｜规则落点」表格与禁止事项，并以 `git switch -c` 未落盘、`fetch` 报更新但跟踪引用仍旧值当日复发两次为反例；§17 新增第 6 步「双问前置」交叉引用；映射「Bug 排查 / 故障定位」「文档 / 规则更新」补充 §28；同时补 §27.5 第 6 条「写操作后必须回读 ref」：`switch -c` / `commit` / `fetch` 退出码 0 不等于 ref 落盘，须 `rev-parse` 回读并重写 loose ref + `pack-refs` 固化 |
| 2026-12-25 | 补 §27.5 第 7 条「ref 丢失后产生的孤儿提交必须用 `commit-tree` 重建父链」：`commit` 后 loose ref 消失、紧接着第二次 `commit` 被 Git 记为 `commit (initial)` 无 parent 根提交（tree 正确但历史断裂，直推会替换整段分支历史）；判据（`cat-file -p` 无 `parent` 行、reflog 出现 `0000000... <sha> commit (initial)`、`rev-list --count <base>..HEAD` 与预期不符）＋处置（reflog 定位 SHA → `git commit-tree <tree> -p <父>` → LF 无 BOM 写回 loose ref → `git log --format='%h %p %s'` 与 `rev-list --left-right --count` 复核）＋禁止 `reset --hard` / `rebase` / 重新 checkout 修历史 |
| 2026-12-28 | 新增 §25.5「脚本编码与中文载荷处置」并补 §25.1 第 8 条「通道脚本纯 ASCII」：固化 TM-10 复盘结论——UTF-8 无 BOM 的 bat/ps1 含中文字面量时被 PowerShell 5.1 按 GBK 解析，脚本在首行前即失败（日志未生成、`.ps1` 报 `CLIXML` 语法错），判定为稳定复现；规则含中文载荷外置 UTF-8 文件（`-Raw -Encoding UTF8` / `--body-file` / `git commit -F`）、落盘显式 `-Encoding UTF8`、`echo RC=%ERRORLEVEL%` 紧随命令、日志缺失即视为未执行、编码类失败禁止重试＋反例；映射「合并 dev / 发布 / 打 tag」「提交代码（通用）」补充 §25.5 |
| 2026-12-29 | 新增 §25.6「脚本写入仓库文件时的字节换行纪律」：固化 TM-16 PR #134 复盘结论——GitHub API 直传工作区 CRLF 字节导致仓库内文档整文件翻转成 CRLF，判定稳定复现；规则含上传前统一转 LF、优先复用 LF 模板、批量场景基准抽检、写后回读验证＋反例；映射「合并 dev / 发布 / 打 tag」补充 §25.6，同步更新至红线保底清单与变更记录表头说明 |
| 2026-12-29 | 新增 §6.2「AIGC 水印门禁：CI 强制拦截 + 本地钩子」：§6.1 自 2026-09-04 起仅为人工纪律，导致 `docs/TODO-MASTER.md`、`docs/i18n-content/review-checklist.md` 头部 AIGC YAML 块与 `PLAN-AFTERSALES-LOGISTICS.md`、`PLAN-DUAL-FULFILLMENT.md` 文末 AI 注脚回流，判定稳定复现；落地 `scripts/check-aigc.py` 单一入口、CI `aigc-guard` job（无条件运行并列入 `build-images` needs）、`pre-commit.mjs` 前置拦截（须早于"仅文档跳过"判断）、`is_ai_generated` 业务字段豁免判据、违规处置与禁止事项＋反例；映射「文档 / 规则更新」补充 §6.2 |
| 2026-12-29 | 新增 §29「写事务提交时机：写后读一致性」：固化 TM-09 端到端验证复盘结论——`POST /pets/` 返回 201 后立即请求详情/推荐，同条件 5 轮中 3 轮 404，而 DB 内记录与 `owner_id` 均正常；根因是仓储层只 `flush()`，`commit()` 由 `get_db` 依赖在响应发送之后执行，客户端读到未提交状态。同形态此前已在 auth 域出现一次（`GET /auth/me` 偶发 404 `USER_NOT_FOUND`），按 §28 门槛（相同形态 ≥2 次）固化。规则含「先取 payload → `await db.commit()` → 再 return」三步顺序（禁止 commit 后再读 ORM 属性触发懒加载）、写后读连续 5 轮实测口径、create/update/delete 三类写操作覆盖与横向巡检；映射「后端 API / 服务代码修改」「Bug 排查 / 故障定位」补充 §29；新增 `docs/TODO-MASTER.md` TM-17 跟踪其余域审计 |
| 2026-12-30 | 补 §29.2 第 4 条并新增第 5、6 条细则（TM-17 / PR #141 横向审计）：① 横向巡检完成全量 139 个写端点，`api/v1` 全域与 `api/admin/v1` 17 个端点对齐，`ai_config` / `supplier_sources` / `v1/ai` 由 service 层提交、端点不重复 `commit()`；② 新增「走 repo 的批量操作同样适用」——归档类端点 repo 内只 `execute()` / `flush()`，`commit()` 必须在端点内 `return` 之前；③ 新增「审计方法」——AST 扫描全部写端点判定 `commit` 是否存在，未命中的再按调用链分三类，禁止凭印象巡检。实测对照：修复前 roles CRUD 各 0/5、订单/运单归档 3/5、取消归档 1/5，修复后 13 个用例 65/65；同时登记 `docs/TODO-MASTER.md` TM-18（角色名超长导致分配角色 500）。映射「后端 API / 服务代码修改」补 repo 提交口径 |
| 2026-12-30 | 补 §13.4 安全红线第 2 条细则「`overrides` / 版本钉死必须跟上 advisory 修复版本」：固化同日 dev CI `test-frontend` 依赖审计失败复盘——`portal-web/pnpm-workspace.yaml` 把 `tar` 钉在 `8.0.2`，而 GHSA-q6pp-gp3x-fc7h（修复 `>=8.1.4`）与 GHSA-qxp6-2fh7-hvwj（修复 `>=8.1.5`）影响 `>=8.0.0 <=8.1.4`，判定稳定复现；同形态 2026-12-25 `node-forge` 1.4.1 为第 1 次，满足 §28「相同形态 ≥2 次」归纳门槛。规则要求按 advisory `Patched versions` 升到该大版本内最新修复版、同次提交刷新锁文件、有修复版本的漏洞禁止用 `auditConfig.ignoreGhsas` 顶替；映射「portal-web 前端修改」补充 §13.4 |
| 2026-12-30 | 新增 §13.5.7「ORM 列宽与请求模型长度约束对齐（强制）」：固化 TM-18 复盘——`admin_users.role` 为 `VARCHAR(20)` 而 `roles.name` 为 `VARCHAR(50)`，`RoleCreate.name` 无长度约束，角色名 21~50 字符可创建成功，但 `assign_roles` 回写首个角色名时 `asyncpg.StringDataRightTruncationError: value too long for type character varying(20)` → 接口 500、分配整体失败（事务内同条件必然报错，判稳定复现）。规则要求：目标列宽 ≥ 所有来源字段上限；对外字符串字段 `Field(min_length/max_length=<列宽>)`；migration 收窄用 `postgresql_using="left(col, N)"` 保证 downgrade 可回退；补 max / max+1 边界单测与 ORM 列宽断言 |
| 2027-01-03 | 新增 §27.6「复发形态：`refs/heads` 子目录被外部清理导致带 `/` 的分支全部丢失」：固化 TM-12 提交期间 `.git/refs/heads` 子目录（feature/fix/docs/test/backup 共 13 个分支）连同 0 字节锁被外部清理、HEAD 变 unborn、`git status` 全量 `A ` 的根因与判据（refs 无子目录 + reflog 仍在 + 无 git 进程）＋处置（reflog 末行 new-SHA 逐支 `update-ref` 重建、分支命名改无斜杠并以 `<local>:refs/heads/feature/<name>` 显式推送、四类 0 字节锁前置于每次写操作、hook 内注入 fnm node 路径禁止跳过、`uv` 缺位须容器内跑等价门禁并披露）＋收尾三件套回读；映射「Git 引用 / 仓库元数据异常」「提交代码（通用）」补充 §27.6 |
