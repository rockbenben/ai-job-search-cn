import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli
import ingest
import jd_store
import query_yield
import recommendations as r
from review_links import link_block_reason


def liepin_row(id="82780515", kind="1", title="AI产品专家", **changes):
    return {"url": r.liepin_url(id, kind), "company":"真实公司", "title":title,
            "description":"负责智能产品策略和分析，设计交付流程，制定验收标准。" * 6,
            "recommendationEvidence": {"cardId":id,"cardKind":kind,"cardTitle":title,
               "detailId":id,"detailKind":kind,"detailTitle":title,"detailMode":"same-page",
               "detailScope":"search-job-detail","detailReady":True,"detailComplete":True}, **changes}


def meta(site="猎聘"):
    return {"url":r.DEFAULT_URLS[site],"pageObserved":True,"state":"results"}


class Recommendations(unittest.TestCase):
    def test_default_and_user_url_are_independent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(r.load_preferences("a", root)["智联"])
            url = "https://www.zhaopin.com/jobs/?jl=538&pageMode=recommend"
            self.assertEqual(r.save_preference("a", "智联", url, root), url)
            self.assertEqual(r.load_preferences("a", root)["智联"], url)
            self.assertIsNone(r.load_preferences("b", root)["智联"])
            self.assertIsNone(r.save_preference("a", "智联", "", root))

    def test_url_validation_rejects_wrong_site_wrong_path_and_secrets(self):
        for wrong in ("https://www.liepin.com.evil.invalid/zhaopin/", "https://www.liepin.com/a/82780515.shtml",
                      "http://www.liepin.com/zhaopin/", "https://www.liepin.com:443/zhaopin/",
                      "https://a@www.liepin.com/zhaopin/", "https://www.liepin.com/zhaopin/?key=产品",
                      "https://www.liepin.com/zhaopin/?access_token=secret"):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                r.validate_url("猎聘", wrong)
        with self.assertRaises(ValueError): r.validate_url("智联", "https://www.zhaopin.com/jobs/?jl=538")
        self.assertEqual(r.validate_url("猎聘", "https://www.liepin.com/zhaopin/?city=410&key="),
                         "https://www.liepin.com/zhaopin/?city=410&key=")

    def test_liepin_card_identity_and_stale_detail(self):
        self.assertEqual(r.liepin_url("84808713", "2"), "https://www.liepin.com/job/1984808713.shtml")
        row = liepin_row()
        clean, detail = r.verified_row("猎聘", row)
        self.assertEqual(detail["description"], row["description"])
        self.assertNotIn("description", clean)
        row["recommendationEvidence"]["detailKind"] = "2"
        self.assertIsNone(r.verified_row("猎聘", row)[1])
        row["recommendationEvidence"]["cardKind"] = "2"
        with self.assertRaises(ValueError): r.verified_row("猎聘", row)

    def test_requires_actual_page_and_correct_source(self):
        row = liepin_row()
        for m in ({"pageObserved":True,"state":"results"}, {**meta(),"pageObserved":False},
                  {**meta(),"url":"https://www.liepin.com/zhaopin/?city=410"}, {**meta(),"state":"empty"}):
            with self.assertRaises(ValueError): r.verify_batch("猎聘", r.DEFAULT_URLS["猎聘"], m, [row])

    def test_zhaopin_selected_card_requires_identity_company_and_changed_link(self):
        url = "https://www.zhaopin.com/jobdetail/CC000432740J40758350416.htm"
        proof = {"cardTitle":"AI产品总监/经理", "selectedCard":True,"detailReady":True,
                 "detailScope":"job-detail-modules__detail","detailMode":"same-page","detailComplete":True,
                 "detailTitle":"AI产品总监/经理","cardCompany":"神舟航天","detailCompany":"神舟航天",
                 "cardCompanyUrl":"https://www.zhaopin.com/companydetail/CC000432740.htm",
                 "detailCompanyUrl":"https://www.zhaopin.com/companydetail/CC000432740.htm",
                 "detailUrl":url,"previousDetailUrl":"https://www.zhaopin.com/jobdetail/CC542783320J40931875715.htm",
                 "primaryEnabled":True,"primarySelector":"job-detail-summary__apply","primaryText":"立即投递"}
        row = {"url":url,"title":"AI产品总监/经理","company":"神舟航天", "description":"真实职位正文及职责要求。"*20,
               "recommendationEvidence":proof}
        clean, detail = r.verified_row("智联", row)
        self.assertIsNotNone(detail)
        self.assertEqual(clean["_verifiedActive"]["entry_status"], "active")
        proof["previousDetailUrl"] = url
        with self.assertRaises(ValueError): r.verified_row("智联", row)
        proof["previousDetailUrl"] = "https://www.zhaopin.com/jobdetail/CC542783320J40931875715.htm"
        proof["detailCompany"] = "另一公司"
        with self.assertRaises(ValueError): r.verified_row("智联", row)

    def test_51job_must_open_actual_detail_same_id_company(self):
        url="https://jobs.51job.com/shanghai-cnq/174185118.html"
        proof={"cardId":"174185118","cardTitle":"AI产品经理","cardCompanyUrl":"https://jobs.51job.com/company/123.html",
               "detailId":"174185118","detailTitle":"AI产品经理","detailCompany":"某公司",
               "detailCompanyUrl":"https://jobs.51job.com/company/123.html","detailUrl":url,
               "detailMode":"detail-page","detailReady":True,"detailComplete":True,"detailScope":"job-detail .bmsg.job_msg.inbox",
               "primaryEnabled":True,"primarySelector":"apply-btn-new","primaryId":"174185118","primaryText":"立即投递"}
        row={"url":url,"title":"AI产品经理","company":"某公司","description":"岗位职责和任职要求。"*20,"recommendationEvidence":proof}
        clean,detail=r.verified_row("前程无忧",row)
        self.assertIsNotNone(detail); self.assertIn("_verifiedActive",clean)
        proof["primaryId"]="174185119"
        self.assertNotIn("_verifiedActive",r.verified_row("前程无忧",row)[0])
        proof["detailUrl"]="https://jobs.51job.com/shanghai-other/174185119.html"
        with self.assertRaises(ValueError): r.verified_row("前程无忧",row)

    def test_boss_bound_same_page_detail_and_main_chat(self):
        slug="a8bfc9fb856cfd1d0nxz3Nq-FVFW"
        url="https://www.zhipin.com/job_detail/"+slug+".html"
        proof={"cardScope":"job-card-box","cardLinkSelector":"a.job-name","cardUrl":"/job_detail/"+slug+".html?securityId=example",
               "cardTitle":"AI 产品研发负责人（GEO 方向）","cardCompany":"元聚变科技","detailScope":"job-detail-box",
               "detailLinkSelector":"a.more-job-btn","detailUrl":url+"?securityId=example","detailMode":"same-page",
               "detailTitle":"AI 产品研发负责人（GEO 方向）","detailCompany":"元聚变科技","detailReady":True,
               "detailComplete":True,"bodySource":"innerText","primaryEnabled":True,"primarySelector":"op-btn-chat",
               "primaryText":"立即沟通","primaryKa":"cpc_job_list_chat_"+slug,"salaryEvidence":"visible-text"}
        row={"url":url+"?securityId=example","title":proof["cardTitle"],"company":"元聚变科技","salary":"25-50K",
             "description":"职责和要求。"*30,"recommendationEvidence":proof}
        clean,detail=r.verified_row("BOSS",row)
        self.assertEqual(clean["url"],url); self.assertEqual(detail["url"],url)
        self.assertEqual(clean["salary"],"25-50K"); self.assertIn("_verifiedActive",clean)
        proof["primaryKa"]="cpc_job_list_chat_wrong"
        self.assertNotIn("_verifiedActive",r.verified_row("BOSS",row)[0])
        proof["primaryKa"]="cpc_job_list_chat_"+slug; proof["bodySource"]="textContent"
        self.assertIsNone(r.verified_row("BOSS",row)[1])
        proof["bodySource"]="innerText"; proof["detailUrl"]="/job_detail/121363b91d938f1b0nR_2dy4EFJV.html"
        clean,detail=r.verified_row("BOSS",row)
        self.assertIsNone(detail); self.assertNotIn("_verifiedActive",clean)
        proof["cardUrl"]="https://evil.invalid/job_detail/"+slug+".html"
        with self.assertRaises(ValueError): r.verified_row("BOSS",row)

    def test_boss_anonymous_employer_not_overwritten_by_verified_recruiter(self):
        slug="54fbce8cd6b046430n182tW4EVFV"; url="https://www.zhipin.com/job_detail/"+slug+".html"
        proof={"cardScope":"job-card-box","cardLinkSelector":"a.job-name","cardUrl":url,"cardTitle":"技术专家","cardCompany":"某知名计算机软件公司",
               "detailScope":"job-detail-box","detailLinkSelector":"a.more-job-btn","detailUrl":url,"detailTitle":"技术专家","detailCompany":"添才翰格",
               "detailMode":"same-page","detailReady":True,"detailComplete":True,"bodySource":"innerText","recruiterRole":"猎头顾问","recruiterCompany":"添才翰格"}
        row={"url":url,"title":"技术专家","company":"某知名计算机软件公司","description":"实际岗位职责和任职要求。"*20,"recommendationEvidence":proof}
        clean,detail=r.verified_row("BOSS",row)
        self.assertIsNotNone(detail); self.assertEqual(clean["company"],"某知名计算机软件公司")
        proof["recruiterRole"]="招聘经理"
        self.assertIsNone(r.verified_row("BOSS",row)[1])

    def test_boss_card_only_does_not_infer_salary_or_status(self):
        url="https://www.zhipin.com/job_detail/121363b91d938f1b0nR_2dy4EFJV.html"
        row={"url":url,"title":"供应链系统产品专家（供应链计划方向）","company":"叮咚买菜","salary":"\ue123-\ue124K","salaryMonths":15,
             "recommendationEvidence":{"cardScope":"job-card-box","cardLinkSelector":"a.job-name","cardUrl":url,
               "cardTitle":"供应链系统产品专家（供应链计划方向）","cardCompany":"叮咚买菜","salaryEvidence":"dom-clear"}}
        clean,detail=r.verified_row("BOSS",row)
        self.assertIsNone(detail); self.assertNotIn("_verifiedActive",clean)
        self.assertNotIn("salary",clean); self.assertNotIn("salaryMonths",clean)
        row["recommendationEvidence"]={"cardTitle":row["title"]}
        with self.assertRaises(ValueError): r.verified_row("BOSS",row)

    def test_recommendation_without_entry_never_implies_ready(self):
        self.assertTrue(link_block_reason({"recommendation":{"source":"personalized"}}))
        self.assertTrue(link_block_reason({"discovery":{"type":"recommendation"}}))
        self.assertFalse(link_block_reason({"recommendation":{"source":"personalized"},"link_review":{"status":"active"}}))

    def test_ingest_actual_shared_entry_provenance_and_jd_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); base=root/"users"/"u"/"job_scraper"; base.mkdir(parents=True)
            store=base/"seen_jobs.json"
            row=liepin_row(); inp=root/"batch.json"
            inp.write_text(json.dumps({"meta":{"portal":"liepin-browser","recommendation":meta()},"rows":[row]},ensure_ascii=False),encoding="utf-8")
            args=["--user","u","--recommendation","--input",str(inp),"--apply"]
            with patch.object(ingest,"ROOT",root), patch.object(jd_store,"ROOT",root), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ingest.main(args),0)
                data=json.loads(store.read_text(encoding="utf-8")); entry=next(iter(data["seen"].values()))
                self.assertEqual(entry["recommendation"]["source"],"personalized")
                self.assertNotIn("found_by",entry); self.assertEqual(data.get("query_log",[]),[])
                self.assertEqual(data["recommendation_log"][0]["new"],1)
                self.assertEqual(jd_store.load("u",row["url"],row["title"])["description"],row["description"])
                self.assertEqual(ingest.main(args),0)
                data=json.loads(store.read_text(encoding="utf-8"))
                self.assertEqual(len(data["seen"]),1); self.assertEqual(data["recommendation_log"][-1]["new"],0)
                self.assertEqual(data.get("query_log",[]),[])
                self.assertEqual(query_yield.late_misses(data["seen"])[0],0)

if __name__ == "__main__": unittest.main()
