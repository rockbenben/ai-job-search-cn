import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import review_links as review

class ReviewLinks(unittest.TestCase):
    def setUp(self):
        self.url = "https://www.liepin.com/job/123456.shtml"
        self.row = {"url":self.url,"checked_at":"2026-01-01T08:00:00+08:00","status":"expired","kind":"soft404","proof":"猎聘返回此页面似乎不存在"}
        self.seen = {k:{"url": self.url,"status":"ranked","rank_verdict":"可以考虑","rank_score":62} for k in ("a","b","c")}
    def test_same_exact_url_sync_and_preserve_user_decision(self):
        changed = review.apply_observations(self.seen, {"c":{"decision":"skipped"}}, [], [self.row])
        self.assertEqual(changed, [("a","expired"),("b","expired")])
        self.assertEqual(self.seen["a"]["rank_score"], 62)
        self.assertEqual(self.seen["a"]["expired_date"], "2026-01-01")
        self.assertNotIn("link_review",self.seen["c"])
    def test_boss_missing_page_is_original_identity_not_redirect_or_generic_text(self):
        url="https://www.zhipin.com/job_detail/de8581cc5397786c0nNz09W8EVpY.html"
        body="Oops!\n您访问的页面不存在～\n将于5秒后自动跳转首页\n首页"
        state,proof=review.classify_page(url,url,body)
        self.assertEqual(state,"expired")
        self.assertEqual(review.validate({"url":url,"checked_at":"2026-01-01T08:00:00+08:00","status":"expired","kind":"boss_missing","proof":proof})["status"],"expired")
        self.assertNotEqual(review.classify_page(url,"https://www.zhipin.com/",body)[0],"expired")
        self.assertNotEqual(review.classify_page(url,url,"您访问的页面不存在")[0],"expired")

    def test_51job_primary_client_language_and_company_background_not_requirements(self):
        url="https://jobs.51job.com/all/174208987.html"
        html="""<div class='cn'><div class='jTitle'><h1>互联网平台运营高级总监</h1><strong>3-6万</strong></div><div>客户公司：上海高手脉科技有限公司</div><p class='msg ltype'><span class='type_2'>上海-徐汇区</span><span class='type_3'>2年及以上</span><span class='type_4'>大专</span><span>英语简单沟通/读写</span></p></div><div class='job-detail tBorderTop_box'><div class='bmsg job_msg inbox'><p>岗位职责</p><p>负责互联网平台运营管理</p><p>必备条件（Must Have）</p><p>2年以上平台运营经验</p><p>加入“高手脉”的八大理由:</p><p>节日福利</p><p>“高手脉”公司简介</p><p>全球领先公司介绍</p></div></div><div>客户公司：不相关推荐</div>"""
        fields=review.extract_page_fields(url,url,html)
        self.assertEqual(fields["clientCompany"],"上海高手脉科技有限公司")
        self.assertEqual(fields["languageRequirement"],"英语简单沟通/读写")
        self.assertIn("2年以上平台运营经验",fields["sections"]["requirements"])
        self.assertNotIn("全球领先公司介绍",fields["sections"]["requirements"])
        self.assertNotIn("节日福利",fields["sections"]["requirements"])

    def test_later_active_session_cannot_erase_prior_contact(self):
        url="https://www.liepin.com/a/82081239.shtml"
        entries={"j":{"url":url,"title":"产品总监","status":"new","link_review":{"status":"active","entry_status":"contacted","checked_at":"2026-01-01T08:00:00+08:00"}}}
        row={"url":url,"status":"active","kind":"active_control","checked_at":"2026-01-02T08:00:00+08:00","proof":"当前主入口聊一聊","entry_status":"active","observed_title":"产品总监"}
        review.apply_observations(entries,{},[],[row]);self.assertEqual(entries["j"]["link_review"]["entry_status"],"contacted")
        self.assertTrue(review.link_block_reason(entries["j"]))

    def test_existing_liepin_chat_is_not_duplicate_submission(self):
        row={"url":"https://www.liepin.com/a/82081239.shtml","status":"active","kind":"active_control","checked_at":"2026-01-01T08:00:00+08:00","proof":"同当前职位ID主入口继续聊","entry_status":"contacted"}
        self.assertEqual(review.validate(row)["entry_status"],"contacted")
        self.assertIn("重复招呼",review.link_block_reason({"link_review":row}))

    def test_unrated_links_can_be_verified_without_inventing_rating(self):
        url="https://jobs.51job.com/all/174450998.html"
        entries={"new":{"url":url,"status":"new","title":"产品经理"},"excluded":{"url":url,"status":"new","title":"产品经理"}}
        active={"url":url,"status":"active","kind":"active_control","proof":"主职位立即投递","checked_at":"2026-01-01T08:00:00+08:00","observed_title":"产品经理"}
        self.assertEqual(review.apply_observations(entries,{"excluded":{"decision":"skipped"}},[],[active]),[("new","active")])
        self.assertEqual(entries["new"]["status"],"new")
        self.assertNotIn("rank_verdict",entries["new"])
        self.assertNotIn("link_review",entries["excluded"])

    def test_readable_or_restricted_not_expired_and_applied_preserved(self):
        row = dict(self.row,status="restricted",kind="restricted",proof="403 CAPTCHA")
        self.assertEqual(len(review.apply_observations(self.seen,{},[self.url],[row])),3)
        self.assertEqual(self.seen["a"]["status"],"ranked")
        review.apply_observations(self.seen,{},[],[row])
        self.assertEqual(self.seen["a"]["status"],"ranked")
        self.assertEqual(self.seen["a"]["link_review"]["status"],"restricted")
        with self.assertRaises(ValueError):review.validate(dict(row,status="expired"))
        with self.assertRaises(ValueError):review.validate(dict(row,status="active",kind="active_control",proof="正文可读"))
    def test_submitted_keeps_history_and_51job_exact_closed_text(self):
        url = "https://jobs.51job.com/shanghai-pdxq/123456.html"
        self.seen["a"]["url"] = url
        r = dict(self.row,url=url,kind="explicit_closed",proof="当前职位审核中或已下线")
        review.apply_observations(self.seen,{},[url],[r])
        self.assertEqual(self.seen["a"]["status"],"ranked")
        self.assertEqual(self.seen["a"]["link_review"]["status"],"expired")
        with self.assertRaises(ValueError):review.validate(dict(r,proof="当前职位审核中"))
    def test_same_response_parsed_after_rule_fix_recovers_proof(self):
        old = dict(self.row,status="unknown",kind="technical",proof="HTTP200 no JD")
        review.apply_observations(self.seen,{},[],[old])
        review.apply_observations(self.seen,{},[],[self.row])
        self.assertEqual(self.seen["a"]["status"],"expired")
    def test_same_id_new_title_is_not_the_old_job(self):
        self.seen["a"]["title"]="AI产品经理 60-80K*16薪"
        self.seen["b"]["title"]="AI产品工程师"
        active=dict(self.row,status="active",kind="active_control",proof="立即沟通",observed_title="AI产品经理")
        review.apply_observations(self.seen,{},[],[active])
        self.assertEqual(self.seen["a"]["link_review"]["status"],"active")
        self.assertEqual(self.seen["b"]["link_review"]["status"],"unknown")
        self.assertIn("复用职位ID",self.seen["b"]["link_review"]["proof"])
    def test_old_observation_does_not_override_newer(self):
        recent = dict(self.row,status="readable",kind="jd_read",proof="职位正文可读",checked_at="2026-01-02T08:00:00+08:00")
        review.apply_observations(self.seen,{},[],[recent])
        self.assertFalse(review.apply_observations(self.seen,{},[],[self.row]))
        self.assertEqual(self.seen["a"]["status"],"ranked")
    def test_foreign_or_unverified_error_never_expired(self):
        with self.assertRaises(ValueError):review.validate(dict(self.row,url="https://www.example.org/job/1"))
        with self.assertRaises(ValueError):review.validate(dict(self.row,proof="跳转首页"))
        with self.assertRaises(ValueError):review.validate(dict(self.row,kind="technical",proof="HTTP 403"))

class PortalEvidence(unittest.TestCase):
    def test_liepin_primary_stop_template_beats_recommendations(self):
        # 2026-12-24 observed official stop-apply header. Surrounding unrelated
        # recommendation is synthetic adversarial test, not another actual vacancy.
        u = "https://www.liepin.com/job/123456.shtml"
        html = """<div class="stop-apply-header"><span class="apply-stop-title">该职位已暂停招聘</span>
        <span class="apply-stop-subtitle">投递了该职位的人还查看了以下职位，快去看看吧</span></div>
        <div class="love-job-container"><h1>其他公司</h1>岗位职责 任职要求 立即沟通</div>"""
        self.assertEqual(review.classify_page(u,u,html)[0],"expired")
        self.assertEqual(review.classify_page(u,u,'<div class="love-job-container">该职位已暂停招聘</div>')[0],"unknown")
    def test_boss_actual_security_and_jd_selector(self):
        u = "https://www.zhipin.com/job_detail/abc.html"
        blocked = "https://www.zhipin.com/web/passport/zp/security.html?callbackUrl=/job_detail/abc.html"
        self.assertEqual(review.classify_page(u,blocked,"版权","请稍候 - BOSS直聘")[0],"restricted")
        self.assertEqual(review.classify_page(u,u,'<h1>当前岗位</h1><div class="job-detail"><div class="job-detail-section"><div class="job-sec-text">职责和要求</div></div></div>')[0],"readable")
        self.assertEqual(review.classify_page(u,"https://www.zhipin.com/",'<div class="job-sec-text">推荐岗位</div>')[0],"unknown")
    def test_51job_exact_owner_observed_status_not_waf_or_review(self):
        u = "https://jobs.51job.com/shanghai-pdxq/12345.html"
        self.assertEqual(review.classify_page(u,u,"当前职位审核中或已下线")[0],"expired")
        self.assertEqual(review.classify_page(u,u,"为了更好的访问体验，请进行验证")[0],"restricted")
        self.assertEqual(review.classify_page(u,u,"当前职位审核中")[0],"unknown")
        self.assertEqual(review.classify_page(u,"https://jobs.51job.com/all/co123.html","当前职位审核中或已下线")[0],"unknown")
    def test_zhaopin_cached_headings_and_hidden_modal_are_not_active(self):
        u = "https://www.zhaopin.com/jobdetail/CC123J456.htm"
        # Heading/partial text boundary observed on official search snapshots.
        body = "AI Agent 产品架构师\n上海 3-5年 本科\n## 职位描述\n岗位职责：负责产品规划\n基本需求：5年以上工作经验\n登录查看完整内容\n## 工作地点\n## 公司信息\n相似职位"
        self.assertEqual(review.classify_page(u,u,body)[0],"readable")
        self.assertEqual(review.classify_page(u,u,'<div class="modal" aria-hidden="true">已向对方发送简历和打招呼语</div>')[0],"unknown")
        self.assertEqual(review.classify_page(u,"https://passport.zhaopin.com/login",body)[0],"restricted")

    def test_boss_actual_primary_open_control_is_not_floating_button(self):
        u = "https://www.zhipin.com/job_detail/abc.html"
        # Observed real 2026-12-24 main container selectors/status; labels and
        # specimen title anonymized, independent floating button adversarial.
        html = """<div class="job-primary detail-box"><div class="info-primary">
        <div class="name"><h1>当前岗位</h1></div><div class="job-status"><span>招聘中</span></div>
        <div class="job-op"><a class="btn-startchat">立即沟通</a></div></div></div>
        <div class="job-detail"><div class="job-detail-section"><div class="job-sec-text">
        职位描述<style>.hidden{display:none}</style>负责工具原型和流程。</div></div></div>
        <div class="recommend-list">该职位已暂停招聘</div>"""
        self.assertEqual(review.classify_page(u,u,html)[0],"active")
        self.assertNotEqual(review.classify_page(u,u,html.replace("招聘中","未知").replace("立即沟通","")+'<a class="btn-startchat">立即沟通</a>')[0],"active")
        self.assertNotEqual(review.classify_page(u,u,html.replace("招聘中","未知").replace("立即沟通","立即沟通") .replace('class="btn-startchat"','class="btn-startchat" aria-disabled="true"'))[0],"active")

    def test_zhaopin_live_guest_clamp_and_primary_application(self):
        u = "https://www.zhaopin.com/jobdetail/CC123J456.htm"
        html = """<h1 class="summary-planes__title">当前岗位</h1><div class="summary-planes__action">
        <button class="a-button">立即投递</button></div><div class="describtion-card seo-card">
        <h2 class="seo-card__title">职位描述</h2><div class="describtion-card__content-wrap">
        <div class="describtion-card__detail-content describtion-card__detail-content--guest-clamp">任职要求：5年以上工作经验</div>
        <div class="job-detail-login-gate"><a class="job-detail-login-gate__link">登录查看完整内容</a></div></div></div>"""
        status, proof = review.classify_page(u,u,html)
        self.assertEqual(status,"active")
        self.assertIn("访客正文截断",proof)
        status, proof = review.classify_page(u,u,html.replace('class="a-button"','class="a-button" disabled')+'<button class="a-button">立即投递</button>')
        self.assertEqual(status,"readable")

    def test_51job_live_primary_fields_and_matching_id(self):
        u = "https://jobs.51job.com/all/12345.html"
        html = """<div class="cn"><div class="jTitle"><h1>当前岗位</h1><strong>5-8万</strong></div>
        <p class="msg ltype"><span class="type_2">上海</span><span class="type_3">5-7年</span></p></div>
        <div class="op"><div class="jobapply-wrapper apply-btn-wrapper but_sq"><a class="apply-btn-new big" id="12345">立即投递</a></div></div>
        <div class="job-detail tBorderTop_box"><div class="bmsg job_msg inbox">岗位职责：<p>负责需求</p>任职要求：<p>有经验</p>加分项：<p>开源经验</p>职能类别：<a>不应进入正文</a></div></div>
        <div class="corp-card tBorderTop_box"><div class="initiator"><div class="com_tag"><p class="at p-l-0">示例公司</p></div></div></div>"""
        f=review.extract_page_fields(u,u,html)
        self.assertEqual((f["status"],f["title"],f["salary"],f["location"],f["workYears"],f["education"],f["company"]),("active","当前岗位","5-8万","上海","5-7年",None,"示例公司"))
        self.assertEqual(f["sections"],{"duties":"负责需求","requirements":"有经验","preferred":"开源经验"})
        self.assertEqual(review.classify_page(u,u,html.replace('id="12345"','id="88888"'))[0],"readable")
        closed='<div class="job-empty tBorderTop_box job_hintBox"><div class="research"><p>当前职位审核中或已下线</p></div></div>'
        self.assertEqual(review.classify_page(u,u,closed)[0],"expired")
        self.assertEqual(review.classify_page(u,u,'<div class="recommend">当前职位审核中或已下线</div>')[0],"unknown")

    def test_zhaopin_real_summary_fields_and_separate_cards(self):
        u="https://www.zhaopin.com/jobdetail/CC123J456.htm"
        html="""<div class="summary-planes"><h1 class="summary-planes__title">当前岗位</h1>
        <div class="summary-planes__salary">1-2万</div><div class="summary-planes__info"><span>上海闵行</span><span>1-3年</span><span>本科</span></div><div class="summary-planes__prechat">先聊聊</div>
        <div class="summary-planes__action"><button class="a-button">立即投递</button></div></div>
        <div class="describtion-card seo-card"><h2 class="seo-card__title">职位描述</h2><div class="describtion-card__content-wrap"><div class="describtion-card__detail-content">任职要求：<p>5年以上工作经验</p></div></div></div>
        <div class="seo-card"><h2 class="seo-card__title">工作地点</h2><div class="seo-card__content">某地址</div></div>
        <div class="seo-card"><h2 class="seo-card__title">公司信息</h2><div class="seo-card__content">某公司主体</div></div>"""
        f=review.extract_page_fields(u,u,html)
        self.assertEqual((f["title"],f["salary"],f["location"],f["workYears"],f["education"],f["address"],f["companyCard"]),("当前岗位","1-2万","上海闵行","1-3年","本科","某地址","某公司主体"))
        self.assertEqual(f["sections"]["requirements"],"5年以上工作经验")
        self.assertEqual(review.extract_page_fields(u,u,html.replace("1-2万","**-**元"))["salary"],None)

    def test_liepin_real_internal_id_is_not_url_suffix(self):
        for path, job_id, kind in (("/job/1900000123.shtml","24680","2"),("/a/13579135.shtml","13579135","1")):
            u="https://www.liepin.com"+path
            html=f"""<script type="application/ld+json">{{"@type":"JobPosting","url":"{u}","identifier":{{"@type":"PropertyValue","value":"{job_id}"}}}}</script>
            <dd data-selector="job-intro-content">岗位职责：<p>负责原型</p></dd>
            <div class="job-apply-operate"><a data-selector="chat-chat" data-jobId="{job_id}" data-jobKind="{kind}">聊一聊</a></div>"""
            self.assertEqual(review.classify_page(u,u,html)[0],"active")
            self.assertEqual(review.classify_page(u,u,html.replace(f'data-jobId="{job_id}"','data-jobId="9"'))[0],"readable")
            self.assertEqual(review.classify_page(u,u,html.replace('job-apply-operate','love-job-container'))[0],"readable")

    def test_boss_live_closed_primary_beats_still_present_jd(self):
        u="https://www.zhipin.com/job_detail/abc.html"
        # Real browser AX observation: same current title's main header explicitly
        # closed and action changed, complete JD/recommendation still present.
        # The closed status class itself was not observed; only main scope is asserted.
        html="""<div class="job-primary detail-box"><div class="info-primary">
        <div class="name"><h1>当前岗位</h1><span>80-110K·14薪</span></div>
        <span>职位已关闭</span><div class="job-op"><a>查看更多优选职位</a></div></div></div>
        <div class="job-detail"><div class="job-detail-section"><div class="job-sec-text">职位描述 岗位职责 任职要求</div></div></div>
        <div class="recommend-list">招聘中 立即沟通</div>"""
        self.assertEqual(review.classify_page(u,u,html)[0],"expired")
        self.assertNotEqual(review.classify_page(u,u,html.replace("职位已关闭","未知"))[0],"expired")

    def test_zhaopin_actual_li_extras_client_separate_from_recruiter(self):
        u="https://www.zhaopin.com/jobdetail/CC123J456.htm"
        html="""<div class="summary-planes"><h1 class="summary-planes__title">当前岗位</h1>
        <ul class="summary-planes__info invalid"><li><a>上海</a> 普陀区</li><li>1-3年</li><li>本科</li><li>兼职</li><li class="summary-planes__info-company">客户公司：甲公司</li></ul>
        <a class="summary-fixed__action">查看更多相似职位</a></div><div class="describtion-card__detail-content">任职要求：3年以上经验</div>
        <div class="seo-card"><h2 class="seo-card__title">公司基本信息</h2><a class="company-summary__name-link">乙招聘公司</a></div>
        <div class="seo-card"><h2 class="seo-card__title">相似职位</h2><a class="company-summary__name-link">别家公司</a></div>"""
        f=review.extract_page_fields(u,u,html)
        self.assertEqual((f["status"],f["entry_status"],f["location"],f["workYears"],f["education"],f["employmentType"],f["clientCompany"],f["company"]),("expired","similar_only","上海 普陀区","1-3年","本科","兼职","甲公司","乙招聘公司"))
    def test_51job_header_education_missing_or_explicit(self):
        u="https://jobs.51job.com/all/123.html"
        html='<div class="cn"><div class="jTitle"><h1>当前岗位</h1></div><p class="msg ltype"><span class="type_2">上海</span><span class="type_3">3年</span> 本科 招1人</p></div><div class="job-detail tBorderTop_box"><div class="bmsg job_msg inbox">要求硕士优先</div></div>'
        self.assertEqual(review.extract_page_fields(u,u,html)["education"],"本科")
        self.assertIsNone(review.extract_page_fields(u,u,html.replace(" 本科",""))["education"])

    def test_boss_actual_header_fields_company_and_client_separate(self):
        u="https://www.zhipin.com/job_detail/abc.html"
        html="""<div class="job-primary detail-box"><div class="info-primary"><div class="job-status"><span>职位已关闭</span></div>
        <div class="name"><h1>当前岗位</h1><span class="salary">30-60K·15薪</span></div>
        <p><a class="text-desc text-city">上海</a><span class="text-desc text-experiece">3-5年</span><span class="text-desc text-degree">本科</span><span>客户公司：甲公司</span></p>
        <div class="job-op"><a class="btn btn-more">查看更多优选职位</a></div></div></div>
        <div class="sider-company"><p class="title">公司基本信息</p><div class="company-info"><a href="/gongsi/company.html"><img></a><a href="/gongsi/company.html">乙发布方</a></div></div>
        <div class="job-detail"><div class="job-detail-section"><div class="job-sec-text">职位要求：<p>5年以上经验</p></div></div></div>"""
        f=review.extract_page_fields(u,u,html)
        self.assertEqual((f["status"],f["salary"],f["location"],f["workYears"],f["education"],f["company"],f["clientCompany"]),("expired","30-60K·15薪","上海","3-5年","本科","乙发布方","甲公司"))
        self.assertEqual(f["sections"]["requirements"],"5年以上经验")
        self.assertIsNone(review.extract_page_fields(u,u,html.replace('class="text-desc text-degree"','class="other"'))["education"])

class FunnelAvailability(unittest.TestCase):
    def test_uncertain_link_keeps_materials_not_ready(self):
        import export_web_data as web
        base={"materials":{"greeting":"草稿"},"verdict":"值得投"}
        for state in ("readable","restricted","unknown"):
            job={**base,"linkReview":{"status":state}}
            self.assertEqual(web.funnels_of(job),["materials"])
        self.assertEqual(web.funnels_of({**base,"linkReview":{"status":"active"}}),["materials","ready"])
        self.assertEqual(web.funnels_of({**base,"linkReview":{"status":"active"},"requirementConflicts":[{"field":"工作年限"}]}),["materials"])

class UserConfirmedEvidence(unittest.TestCase):
    def test_zhaopin_exact_visible_expired_banner_overrides_readable_jd(self):
        u="https://www.zhaopin.com/jobdetail/CC123J456.htm"
        html='<div class="summary-planes"><h1 class="summary-planes__title">原岗位</h1><p>该职位已失效，看看其他机会吧</p><a class="summary-fixed__action">查看更多相似职位</a></div><div class="describtion-card__detail-content">任职要求</div>'
        self.assertEqual(review.classify_page(u,u,html)[0],"expired")
        self.assertNotEqual(review.classify_page(u,u,html.replace("该职位已失效，看看其他机会吧",""))[0],"expired")
    def test_confirmed_reused_id_exits_old_job_only(self):
        u="https://www.liepin.com/a/123456.shtml"
        seen={"a":{"url":u,"title":"AI产品经理（资深）","status":"ranked","rank_verdict":"可以考虑"},
              "b":{"url":u,"title":"算法工程师","status":"ranked","rank_verdict":"可以考虑"}}
        row=dict(url=u,status="expired",kind="identity_replaced",checked_at="2026-01-01T08:00:00+08:00",proof="原AI产品经理（资深），现在同一URL为算法工程师；原身份已替换",original_title="AI产品经理（资深）",observed_title="算法工程师")
        review.apply_observations(seen,{},[],[row])
        self.assertEqual(seen["a"]["status"],"expired")
        self.assertEqual(seen["b"]["status"],"ranked")
        self.assertIn("新职位招聘状态不作推断",seen["a"]["expired_reason"])

    def test_bounded_technical_retry_not_captcha_or_identity(self):
        now=review.dt.datetime.now(review.dt.timezone.utc)
        old=(now-review.dt.timedelta(seconds=61)).isoformat()
        row={"status":"unknown","kind":"technical","proof":"浏览器读取超时","checked_at":old}
        self.assertTrue(review.technical_retry_eligible(row,now))
        self.assertFalse(review.technical_retry_eligible(dict(row,retry_count=1),now))
        self.assertFalse(review.technical_retry_eligible(dict(row,checked_at=now.isoformat()),now))
        self.assertFalse(review.technical_retry_eligible(dict(row,status="restricted",proof="验证码"),now))
        self.assertFalse(review.technical_retry_eligible(dict(row,proof="可能复用职位ID"),now))

    def test_zhaopin_actual_offline_image_scope_and_invalid_pair(self):
        u="https://www.zhaopin.com/jobdetail/CC123J456.htm"
        img='<img class="summary-planes__invalid-text" src="//fecdn3.zhaopin.cn/jobs_zhaopin_com/assets/ic-offline.e6999b5c7a73d1c742a7c597223d93c3.png">'
        root='<div class="summary-planes"><h1 class="summary-planes__title">当前岗位</h1><div class="summary-planes__content"><div class="summary-planes__top"><div class="summary-planes__other">'
        end='</div></div></div></div><div class="describtion-card__detail-content">任职要求</div>'
        self.assertEqual(review.classify_page(u,u,root+img+end)[0],"expired")
        self.assertNotEqual(review.classify_page(u,u,root+img.replace("fecdn3.zhaopin.cn","example.org")+end)[0],"expired")
        self.assertNotEqual(review.classify_page(u,u,root+end+'<div class="recommend">'+img+'</div>')[0],"expired")
        pair='<div class="summary-planes"><h1 class="summary-planes__title">当前岗位</h1><ul class="summary-planes__info invalid"><li>上海</li></ul><a class="summary-fixed__action">查看更多相似职位</a></div>'
        self.assertEqual(review.classify_page(u,u,pair)[0],"expired")
        self.assertNotEqual(review.classify_page(u,u,pair.replace(" invalid",""))[0],"expired")
        self.assertNotEqual(review.classify_page(u,u,pair.replace("查看更多相似职位","查看更多"))[0],"expired")
        self.assertNotEqual(review.classify_page(u,u,pair.replace("</a></div>","</a><div class=\"summary-planes__action\"><button class=\"a-button\">立即投递</button></div></div>"))[0],"expired")
