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
        self.seen["a"]["title"]="AI产品经理 60-80K"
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
        <div class="job-detail tBorderTop_box"><div class="bmsg job_msg inbox">岗位职责：<p>负责需求</p>任职要求：<p>有经验</p>加分项：<p>开源经验</p></div></div>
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
