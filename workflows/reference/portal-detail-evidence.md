# 四平台职位证据与抽取规则（2026-12-24 更新）
本表只记录实际观测或已有真实平台实施证据；未观察到的样式不作推断。链接状态、正文完整性、简历匹配、投递状态彼此独立。职位仍有申请入口不等于录用，也不意味着已经发送。

## 共用安全流程
- 核对原官方详情URL与最终职位ID；不根据公司名/标题相似合并不同ID。每次只导航/读取一次，加载完检查当前主区。重定向首页/列表、搜索缓存、无正文、网络错误均不确认下线。
- 推荐卡上的招聘方可能是猎头。已有记录的 `recommendationRecruiterCompany` 只代表推荐卡展示的招聘方。详情页明确标注的客户公司单独存为 `clientCompany`，复核签约主体时与原记录的 `company` 分开看。用人单位匿名时保留匿名名称，不用招聘方替换，也不据此合并不同岗位。
- 登录或验证提示立即停止该站并把当前页面位置交给用户，不自行解决、不自动刷新、不改Cookie、不跨渠道规避限流。站点动作共享 `portal_budget`。
- 只读当前职位可见区域；排除推荐、浮动重复按钮、弹窗、样式脚本、aria-hidden/hidden 内容及 iframe。只以当前主状态确切原文判断；未观察到的关闭标记不能猜。
- 头部/卡片字段和 JD 原文分别保存：职责/明确任职要求/加分优先分开；硬要求优先，存在卡片年限学历矛盾则列出原文、标先核实并禁止自动投递预留。不存在/未读不得转成0或默认值。

| 字段 | 猎聘 | BOSS直聘 | 智联招聘 | 前程无忧 |
|---|---|---|---|---|
| 原URL / ID | `/job/<id>.shtml` 直招、`/a/<id>.shtml` 猎头；官方CLI绑定目标与最终路径 | `/job_detail/<id>.html`；列表/首页/安全页面不等同原详情 | `/jobdetail/<ID>.htm` | `/all/<数字ID>.html` 或 `/<城市-区码>/<ID>.html`；排除公司页 `/all/co...` |
| 标题 | 现有CLI结构化 JobPosting；主职位标题；不读相邻推荐 | 实测主 `.job-primary.detail-box .info-primary .name > h1` | 实测 `h1.summary-planes__title` | 实测详情 `.cn > .jTitle > h1`；旧列表 `.joblist-item .jname`；关闭页不把推荐名当原职位 |
| 公司、地点、薪资 | 官方CLI现有解析（JSON-LD招聘主体、主精确 `span.salary`；年/月薪口径保持；详情结构和标题绑定） | 既往卡片+详情实测；工资字体混淆用可见值，`.sider-company` 补公司行业/阶段/规模；实测主 `.name > span.salary`；`.info-primary > p > .text-city/.text-experiece/.text-degree`，原站拼写；`.sider-company > .company-info > a` 有文字的公司链接为发布主体，客户公司仅当前主摘要明确注明时单列 | 主 `.summary-planes__salary` 薪资及 `.summary-planes__info > li` 前三项地点/年限/学历，其余可以有兼职、招人数与 `.summary-planes__info-company` 客户公司；`.seo-card` 标题公司基本信息下 `.company-summary__name-link` 发布主体；`.seo-card__title` 对应同卡 `.seo-card__content` 读地址/公司资料，不跨卡推断；匿名工资显示“**-**元”为未知，不能按0；来源与招聘公司字段分离 | 列表实际 `.cname/.shrink-0/.sal/.dc/.tag`；实测详情 `.cn > .jTitle > strong` 薪资，`.job-address .bmsg.inbox > p.fp` 地址，`.corp-card.tBorderTop_box .initiator .com_tag > p.at.p-l-0` 企业主体；年/月薪原单位保留 |
| 卡片年限 / 学历 | 保留官方CLI原字段与JD约束分开 | 历史卡 `.tag-list li` 前两项年限学历；后项技能不是硬指标 | 2026-12-24 实测摘要1–3年/本科，JD明确5年以上B端/工业软件、一本及以上；列冲突 | 实测详情 `.cn > p.msg.ltype > span.type_2` 地点，`span.type_3` 年限；同一主摘要可见明确学历独立词（实测本科）方可填，缺学历不填 |
| JD | 主 `dd[data-selector=job-intro-content]`；只取当前正文 | `.job-detail .job-detail-section .job-sec-text` 可见 innerText，排除分享/招聘者和推荐区 | `.describtion-card__content-wrap > .describtion-card__detail-content`；`--guest-clamp` 及“登录查看完整内容”为截断，不能覆盖完整缓存JD | 现场确认 `.job-detail.tBorderTop_box > .bmsg.job_msg.inbox` 主职责/基本需求/亮点；末尾职能类别链接不混作职责 |
| 在招/入口 | 正文可读不等于在招；实测主 `.job-apply-operate` 可用 `data-selector=chat-chat` 的“聊一聊”，按钮 jobId 等于当前 JobPosting identifier.value 且 JobPosting.url 等于原URL；直招jobKind=2、猎头=1；内部ID不是直招URL后缀，推荐按钮不算 | 实测主 `.job-status > span` 精确“招聘中”且同一主 `.job-op .btn-startchat` 可用“立即沟通”；不点击 | 主 `.summary-planes__action > button.a-button` 可用“立即投递”，与主H1同页；访客正文状态仍独立partial | 实测 `.op > .jobapply-wrapper.apply-btn-wrapper.but_sq > .apply-btn-new.big` 的 ID 必须匹配当前目标，按钮可见且“立即投递” |
| 下线 / 暂停 | 当前原URL+主 `.stop-apply-header .apply-stop-title` 精确“该职位已暂停招聘”以及副标题；HTTP200、原职位title仍正常仍可下线；推荐可有可无 | 现场实测同一主标题区域精确“职位已关闭”，主操作变为“查看更多优选职位”，即便完整JD和工资仍可读也确认下线；未取得关闭状态具体class，只限定已实测主区域，跳首页不算 | 当前 `.summary-planes__info.invalid` 与主 `.summary-fixed__action` 精确“查看更多相似职位”实际出现多次；用户现场确认此结构即原职位已失效；精确离线图片位于主 `.summary-planes > .summary-planes__content > .summary-planes__top > .summary-planes__other > img.summary-planes__invalid-text`，独立校验域 `fecdn3.zhaopin.cn` 和 `ic-offline.<hash>.png`。图片无alt故AX/文本漏读。两证据路径均可下线；单独相似按钮、单独invalid、推荐区图片或主CTA同时可用不能下线；公司其它在招数不算 | 现场登录态 `.job-empty.tBorderTop_box.job_hintBox > .research > p` 精确“当前职位审核中或已下线”＝确认下线；不是一般审核字样 |
| 验证/登录 | 公开CLI Rate Limit、验证、通用落地页均为未确认；立即停该通道 | 实测 `/web/passport/zp/security.html` 或“请稍候”、登录扫码页为受限；用户登录后继续剩余链接 | `passport.zhaopin.com/login` 为登录；正文内的登录门是部分正文，不是下线；用户完成登录后才继续 | 实测“为了更好的访问体验，请进行验证”为WAF访问受限，不能下线 |

实现：`tools/review_links.py` 识别各站身份、主DOM、可读与可投入口状态、分离正文/职责/要求/加分；`tools/check_links.py` 共享原有节流及证据写回，不使用旧全页正则判断；已验证证据可用 `review_links.py --input ... --apply` 写回。猎聘正式CLI自身解析主停招与正文，证据不足保持unknown。具体用户当前页面、职位和所有真实招聘联系人均只存私人目录，不进入公共文档与回归fixture。
