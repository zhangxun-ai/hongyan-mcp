---
name: hongyan
description: 使用红研专业版调研小红书、抖音和哔哩哔哩，或读取浏览器当前打开的作品/视频/笔记与本地收藏资料。当用户要拆解正在浏览的作品、提取评论痛点与原话、挖掘长尾搜索词、找低粉高赞对标、读取视频逐字稿、或盘活已收藏选题/对标监控时（即使未提「红研」或平台名）应先核对本技能。
---

# 红研小红书 / 抖音 / 哔哩哔哩数据获取技能（Codex / Claude Code / WorkBuddy）

当用户需要分析小红书、抖音或哔哩哔哩的爆款笔记、视频、搜索选题、博主主页、评论痛点、视频逐字稿或红研对标监控数据时，使用红研工具。客户端已连接 `hongyan` MCP 时优先调用 `hongyan_*` 工具，不需要终端权限；否则用本机 `hongyan` CLI。CLI 每次只运行一条 `hongyan` 命令，不要用 `||`、管道、`$()` 或 `cd ... &&` 组合，组合命令常被客户端权限拦截。找不到命令时直接改用 `~/.local/bin/hongyan`。

## 一、采集前判断能否核实

- 先确定用户要找的是作品、作者还是商品，记下平台、主题、时间范围、硬条件和排序指标。不同口径会改变入选范围或结论时才确认。明确的单篇读取可以直接用 `status` 和 `current`。
- 复杂调研或数据能力不明确时，先运行 `hongyan preflight --goal <目标> [--platform xhs|douyin|bilibili]`，或调用 MCP 的 `hongyan_preflight`。这一步无需连接浏览器，`platformRequests` 为 0。按主要目标选 `work_evidence`（指定作品）、`content_search`（主题搜索）、`low_follower_benchmarks`（低粉对标）、`comment_research`（评论调研）、`own_work_review`（作品复盘）或 `product_sales_trend`（商品销量趋势）。
- 按预检的 `requirements` 和 `nextStep` 决定下一步。`supported` 按最小范围取证，`conditional` 先检查已有材料能否满足前提。收到 `unsupported` 时，说明缺少的证据并停止该目标的在线采集。预检判断能力边界，每条结果仍需核实证据。
- 新用户没有历史资料时，能做的任务从用户已打开的页面、指定链接或一个小搜索样本开始。例如「小红书近 7 天新上架且日销量持续增长的虚拟商品 TOP5」走 `hongyan preflight --goal product_sales_trend --platform xhs`。缺少商品实际上架日期和同一商品的可比较逐日销量时，报告无法核验。若要求新上架且有七个完整观测日，逐商品检查覆盖范围，上架前日期留空。

## 二、保护账号和浏览器会话

1. **先读取已加载页面或已有资料**：
   - 先运行 `hongyan status`（连接器用对应的状态工具），核对目标标签页、扩展与助手能力。安装自检、客户端发现和真实读回分别报告。
   - 当前客户端技能与随包版本不同，保留个人改动，对照状态中的技能路径核对参数。其他客户端缺少技能不影响本次读取。收费能力不兼容或无法核实，停止收费步骤，保留已读材料，说明需要升级哪一端。
   - 如果用户浏览器里**已经打开**了目标小红书/抖音页面，直接调用 `hongyan current --tab <id>`，**读取已加载内容**。`status` 的 `openPlatformTabs[].pageKind` 标出 `detail`、`search`、`profile` 或 `home`。不带 `--tab` 且有多个候选页时返回 `TAB_SELECTION_REQUIRED` 和 `candidates`，按用户说的那一页选 `tabId` 再读，不要读首页凑数。
   - 追问已有结果时，从上次回执的 `runDir` 用 `hongyan evidence` 或 `hongyan_evidence` 查原文、图页、毫秒片段或评论父链，无需再访问平台。
   - 如果用户要查自己已有的对标监控、收藏选题或历史拆解报告，可调用 `hongyan library monitor|topics|reports`。
2. **禁止并发刷平台**：
   - 绝对不要同时并行发起多个 `hongyan search` / `hongyan author` / `hongyan enrich` 调用（红研后台也会按平台强制串行排队并插入冷却间隔）。
   - 默认从目标平台的一个直接相关词、一个排序小样本开始，例如 `--sort general --limit 8`。只有明确需要比较榜单才开第二个池。先筛相关性、去重和核日期，再按实际缺口决定是否继续。
3. **遇到验证码立即暂停**：
   - `VERIFY_REQUIRED` 或 `PLATFORM_COOLDOWN` 时，停掉该平台的在线读取，使用已有材料。禁止自动重试、切换入口或开页补量。`retryAt` 是最早可再次尝试的时间。需要继续时，等冷静期结束并确实完成平台要求的验证，再续跑有编号的原任务。
   - `PLATFORM_RISK_UNAVAILABLE` 或 `riskPersistence: failed` 表示无法确认或保存冷静期。停读并保留回执，勿为清除状态而重启或重载。
   - `XHS_WORK_UNAVAILABLE` 表示原帖无法访问。保留已有数据并标缺，勿重抓。遇到 `XHS_SOURCE_REQUIRED` 时只读已打开的原帖或使用用户提供的完整分享链接。不要用作品编号拼接地址重试。
   - `BRIDGE_NOT_RUNNING` 时按回执核对连接状态。`BROWSER_WINDOW_REQUIRED` 表示当前无法创建工作页，`BROWSER_VISIBILITY_REQUIRED` 表示平台需要可见页面。先使用已有样本分析，保留任务编号和进度。须恢复时简要说明需要用户确认的窗口或可见页。**严禁 Agent 自行通过终端命令启动浏览器或打开网页**，包括只开一个页面。不要检查浏览器进程命令行或切换外部浏览器补采。
4. **转录通道与整批预算门禁**：
   - 先看 `hongyan status` 返回的 `defaultTranscriptionMode`、`localAsr` 和 `cloudAsr`（是否已配 Key、当前服务商、单批自动放行上限：自备 Key 按金额 `autoApproveYuan`，红研官方积分按分钟 `autoApproveCreditMinutes`，默认 30 分钟）。
   - 逐字稿优先复用已有稿或已提交的任务。默认 `--asr auto` 对超过用户设定时长（`status` 的 `cloudAsr.agentOfficialAfterMinutes`，默认 3 分钟，0 表示不自动用积分）的新视频使用红研官方积分，转得更快更准；不超过该时长的沿用插件设置与本地可用性。`--asr local` 只走本地 Whisper，任何设置下都不扣积分。时长未核实、积分不足或账号未登录时，该篇自动转录暂停。用户指定本地或已配置的云端通道时，分别使用 `--asr local` 或 `--asr cloud`。
   - 整批 `enrich` 最多 10 篇视为 1 个完整大任务：未超上限（金额 `autoApproveYuan` 或官方积分分钟 `autoApproveCreditMinutes`）会自动放行并汇报 `asrSummary`。整批预估超过上限、时长待核对或报价变化时可能返回 `"code": "CLOUD_ASR_CONFIRM_REQUIRED"` 与整批合并报价，征得用户同意后执行 `hongyan task resume <taskId> --confirm-cloud-asr --asr-quote-id <costEstimate.quoteId>`。先核对任务与原范围，保留第一次读取的内容。状态不确定时先运行 `hongyan task status <taskId>`（没有编号可用 `latest`），查实际扣费，勿自动重试。报价绑定发起账号、转录配置和本批费用，30 分钟内限用一次。取消后先查原任务，已发出的请求仍可能计费。

## 三、常用命令速查

```bash
# 1. 一键诊断本机安装/MCP/扩展连接，或检查实时能力与已打开标签页
hongyan doctor
hongyan status
# 若终端提示 command not found，可直接调用 ~/.local/bin/hongyan doctor

# 2. 读取当前（或指定）已打开页面
hongyan current
hongyan current --tab 12345

# 3. 按一个与目标一致的关键词和排序开始小样本
hongyan search --platform douyin --query "桌面改造" --sort general --limit 8
hongyan search --platform xhs --query "露营装备" --sort general --limit 8

# 4. 读取原生下拉长尾词（不消耗 DeepSeek 费用，直接拿原词分析）
hongyan suggest --platform xhs --query "副业"

# 5. 博主主页作品样本与红研确定性统计总览
hongyan author --url "https://www.xiaohongshu.com/user/profile/..."

# 6. 只补和问题相关的字段。先用刚取得的 noteKey，仅需正文时关闭评论
hongyan enrich xhs:6b043e1b0000000022039cdd --comments 0
hongyan enrich dy:7712123449040467151 --comments 8

# 7. 读取插件本地对标监控、选题库、历史拆解报告
hongyan library monitor
hongyan library topics --query "AI"
hongyan library reports --limit 20

# 8. 明确要读小红书配图时，保存原图并在本机识字
hongyan current --tab 12345 --ocr

# 9. 复查上次结果的第 2 页，或查抖音口播 5:29 处
hongyan evidence --run <上次结果目录> --work xhs:6b043e1b0000000022039cdd --section images --page 2
hongyan evidence --run <上次结果目录> --work dy:7712123449040467151 --section transcript --at-ms 329000
```

## 四、高效分析与数据口径规范

1. **优先读回执中的 `digestPreview` 并核查 `gaps`，不要重复抓取**：
   - 从搜索回执的 `pool`、`scopeLabel`、`works.json` 各条原榜名次核对口径。筛选后的资料保留原名次和作品编号。需要正文、评论或逐字稿时，仅补指定样本所缺的字段。
   - `enrich`、`current` 和续跑有摘要时，直接用 `digestPreview`。预览按作品保留作者、来源和内容，`digestTruncated` 为真时只补读缺少的部分。需要精确时间点、完整评论或图页时，使用 `hongyan_evidence`。完整速读稿见回执的 `files.digestMd`，目录以 `runDir` 为准。工作区只读时结果可能保存在红研本地缓存。
   - 务必检查返回的 `gaps`（如 `image_only_note` 正文很短但含多图、`comments_truncated_bg` 后台仅取部分评论、`transcript_unavailable`），在分析结论中如实说明信息边界，不把“图片未读”误判为“作品没写内容”。
2. **严格遵守红研统计口径**：
   - 作品指标按 `precision` 判断，评论点赞以 `likeMetric.precision` 为准：`exact`（精确值）、`approximate`（旧名 `approx`，平台约数，如 `1.2万`）、`lowerBound`（旧名 `lower_bound`，下限，如 `10万+`）、`unknown`（未知）。
   - 计算平均数、中位数或赞粉比时，**只使用 `exact` 精确值并标明有效样本分母**；绝不将 `unknown` 视为 `0`，也不将 约数 / 下限 伪装为精确统计值。
   - 严格筛选先用本地 `evidence` 核对已记录字段。用 `--require-source` 核对链接与作品编号。用户要求按点赞等精确指标排序时用 `--rank-by likes` 等（MCP 为 `requireSource`、`rankBy`）。返回的顺序只覆盖已保存且合格的样本。保留原榜名次、链接和观察日期。合格数少于要求时如实交付，并说明 `missingEvidenceCounts` 中的缺项。
   - 若回执有 `browserActivity`，可说明本次新开、复用及结束时仍打开的任务页。它只记录标签页，平台网络请求数仍需独立观测。

## 五、根据用户的任务选取证据

**小红书原帖只展示完整的 `sourceMarkdown`。** `public_share_verified` 表示通过独立页核验，`public_share_session` 表示当次会话实时获取。需要独立核验时，优先使用完整的 `sourceUrl`，保留全部参数。仅同一会话刚取得有效来源时可用 `noteKey` 补采，每次 1–3 篇。遇到 `sourceIssue`、登录或验证要求立即停止。`public_share_unverified` 和 `no_share_link` 只能作为查找线索，展示标题、作者和 `fallbackMarkdown`。`canonicalUrl` 和 `--require-source` 只用于确认作品身份。严禁按编号拼接 `/explore/<id>` 裸链。

- **拆解指定的 1–3 篇作品**。优先读取已打开页。需要小红书图页时显式用 `--images`，需要图中文字时用 `--ocr`。OCR 的漏字和版式、图片表达均需对照本地图页。只分析确实读到的页。抖音需要分析口播时才补 `--transcript`，引用附作品链接与毫秒起止位置。
- **找近期低粉对标**。先从已有结果用 `evidence --from <上海日期> --through <上海日期> --followers-below 30000 --require-source` 确认符合硬条件的样本。搜索卡片不带粉丝数时，回执的 `missingFollowerAuthors` 列出待核验作者；只对相关候选逐位运行 `author`，再对原搜索结果重跑同一筛选，`followerJoin` 会联查同目录已保存的作者结果，不再访问平台。确定超过阈值的约数或下限（如 `52万`、`10万+`）直接计入 `outside`。小红书 1 万粉以上主页仅显示平台约数（如 `2.2万`），默认只放行精确值；如需把保守数学上界确定低于阈值的 1–3 万粉账号纳入核验，可显式追加 `--allow-approximate-bounds`（MCP: `allowApproximateBounds: true`），输出仍须标注 `约 2.2万`，跨边界账号（如 `2.9万` 对 `<3万`）仍保留为未知。报告符合、超出、证据不足各有多少。主页粉丝是观测时的粉丝数。稳定度需要同一作者的多篇作品样本；一次命中只支持单篇入选。样本不足时交付现有确证并写明缺项。
- **从评论找需求**。默认复用当前页已经加载的样本。只有目标需要才显式补小样本。用 `--section comments --comment-id <编号>` 核验引用和父链，保留出处和采样范围。区分原话中出现的需求、使用障碍和对付费的明确表达。
- **复盘已发作品**。在用户指定的作品和对照组中，比较已核实的选题、标题、图页或口播。曝光、点击和完播需要用户提供创作者后台数据。缺少数据时给出可验证的改动假设，便于用户后续对照自己的数据。
- **盘活旧资料**。先从 `library monitor|topics|reports` 和用户提供的本地落盘中查重、复用。需要更新外部资料库时核对用户给出的目标位置和写入范围。

## 哔哩哔哩

用 `--platform bilibili` 读取综合搜索或 UP 主主页。搜索排序传 `general` 或 `auto`。作品链接使用包含 BV 号的完整视频地址，并保留分集参数 `?p=2`。作品键形如 `bili:BV1TJxCzSEEZ:p2`。播放、弹幕、点赞、投币分别记录，缺失指标保持未知。逐字稿优先复用本集已有内容。视频课的评论属于整条视频。
