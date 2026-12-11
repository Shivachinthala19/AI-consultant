from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

import httpx

TASK1_ROOT = Path(__file__).resolve().parents[1]
if str(TASK1_ROOT) not in sys.path:
    sys.path.insert(0, str(TASK1_ROOT))

from app.db import Database
from app.schemas import QueryRequest
from ingestion.sitemap_crawler import SitemapIngestionPipeline
from multimodal.image_understander import ImageUnderstander
from retrieval.rag import KnowledgeBrainRAG
from retrieval.retriever import HybridRetriever
from retrieval.vector_store import VectorStore


CORPUS_PAGES = {
    "https://support.brilliantdirectories.com/support/solutions/articles/101-stripe": """
    <html><head><title>Connecting Stripe Payment Gateway</title></head><body><article>
      <h1>Connecting Stripe Payment Gateway</h1>
      <p>Prerequisites: Active Stripe account and Admin Dashboard access.</p>
      <ol>
        <li>Go to Finance &gt; Payment Settings.</li>
        <li>Choose Stripe from Payment Gateway dropdown.</li>
        <li>Enter Publishable Key and Secret Key, then Save Changes.</li>
      </ol>
      <img src="https://support.brilliantdirectories.com/img/stripe-ui.png" alt="Stripe Keys Form with Publishable Key and Secret Key inputs and Save Changes button" />
      <table><thead><tr><th>Currency</th><th>Supported</th><th>3DS</th></tr></thead>
      <tbody><tr><td>USD</td><td>Yes</td><td>Yes</td></tr><tr><td>CAD</td><td>Yes</td><td>Yes</td></tr><tr><td>EUR</td><td>Yes</td><td>Yes</td></tr></tbody></table>
    </article></body></html>""",
    "https://support.brilliantdirectories.com/support/solutions/articles/102-domains": """
    <html><head><title>Custom Domain and SSL Setup</title></head><body><article>
      <h1>Custom Domain and SSL Setup</h1>
      <p>Open Settings &gt; Domain Manager to find your directory IP address.</p>
      <ol>
        <li>Create an A record for @ pointing to the directory IP.</li>
        <li>Create a CNAME record for www pointing to the primary domain.</li>
        <li>Enable AutoSSL once DNS propagates within 24 hours.</li>
      </ol>
    </article></body></html>""",
    "https://support.brilliantdirectories.com/support/solutions/articles/103-csv-import": """
    <html><head><title>Bulk Member CSV Import Guide</title></head><body><article>
      <h1>Bulk Member CSV Import Guide</h1>
      <p>Prepare a UTF-8 CSV file with company, email, category, and zip_code columns.</p>
      <ol>
        <li>Navigate to Members &gt; Import Members.</li>
        <li>Upload UTF-8 CSV in batches of 500 rows to avoid timeout.</li>
        <li>Map columns and click Run Import.</li>
      </ol>
    </article></body></html>""",
    "https://support.brilliantdirectories.com/support/solutions/articles/104-recaptcha": """
    <html><head><title>Google reCAPTCHA Spam Protection</title></head><body><article>
      <h1>Google reCAPTCHA Spam Protection</h1>
      <p>Protect free signup forms from bots using Google reCAPTCHA v2/v3 keys.</p>
      <ol>
        <li>Open Settings &gt; General Settings &gt; Integrations.</li>
        <li>Paste reCAPTCHA Site Key and Secret Key and save.</li>
      </ol>
    </article></body></html>""",
    "https://support.brilliantdirectories.com/support/solutions/articles/105-events": """
    <html><head><title>Events and Coupons Post Types</title></head><body><article>
      <h1>Events and Coupons Post Types</h1>
      <p>Enable Events and Coupons per Membership Plan under Finance &gt; Membership Plans &gt; Post Publishing.</p>
      <img src="https://support.brilliantdirectories.com/img/events-toggle.png" alt="Membership Plan Post Publishing tab showing Events checkbox enabled" />
    </article></body></html>""",
    "https://support.brilliantdirectories.com/support/solutions/articles/106-badges": """
    <html><head><title>Member Profile Badges and Verification</title></head><body><article>
      <h1>Member Profile Badges and Verification</h1>
      <p>Assign verified badge icons via Members &gt; Search Members &gt; Quick Edit or Membership Plan badge settings.</p>
    </article></body></html>""",
    "https://support.brilliantdirectories.com/support/solutions/articles/107-maps": """
    <html><head><title>Google Maps API and Zip Code Geocoding</title></head><body><article>
      <h1>Google Maps API and Zip Code Geocoding</h1>
      <p>If location autocomplete shows ApiNotActivatedMapError, enable Places API, Geocoding API, and billing in Google Cloud Console.</p>
    </article></body></html>""",
}

EVAL_CASES = [
    {"id": "t1_01", "kind": "supported", "q": "How do I connect Stripe payment gateway keys?", "expected_status": "answered", "expected_url_sub": "101-stripe"},
    {"id": "t1_02", "kind": "supported", "q": "Where do I configure custom domain A record and CNAME?", "expected_status": "answered", "expected_url_sub": "102-domains"},
    {"id": "t1_03", "kind": "supported", "q": "How should I format and batch a bulk member CSV import?", "expected_status": "answered", "expected_url_sub": "103-csv-import"},
    {"id": "t1_04", "kind": "supported", "q": "Where do I paste Google reCAPTCHA site key and secret key?", "expected_status": "answered", "expected_url_sub": "104-recaptcha"},
    {"id": "t1_05", "kind": "supported", "q": "How do I allow members to publish Events and Coupons?", "expected_status": "answered", "expected_url_sub": "105-events"},
    {"id": "t1_06", "kind": "supported", "q": "How can I assign verified badges to member profiles?", "expected_status": "answered", "expected_url_sub": "106-badges"},
    {"id": "t1_07", "kind": "supported", "q": "How do I fix ApiNotActivatedMapError on Google Maps search?", "expected_status": "answered", "expected_url_sub": "107-maps"},
    {"id": "t1_08", "kind": "table", "q": "Does Stripe payment gateway support CAD and EUR currencies with 3DS?", "expected_status": "answered", "expected_url_sub": "101-stripe"},
    {"id": "t1_09", "kind": "screenshot", "q": "What inputs and button appear on the Stripe Keys screenshot?", "expected_status": "answered", "expected_url_sub": "101-stripe"},
    {"id": "t1_10", "kind": "screenshot", "q": "Which tab shows the Events checkbox in the screenshot?", "expected_status": "answered", "expected_url_sub": "105-events"},
    {"id": "t1_11", "kind": "multi_article", "q": "How do I connect a custom domain with SSL and enable Google Maps geocoding?", "expected_status": "answered", "expected_url_sub": "102-domains"},
    {"id": "t1_12", "kind": "multi_article", "q": "How do I import members via CSV and enable spam reCAPTCHA on signups?", "expected_status": "answered", "expected_url_sub": "103-csv-import"},
    {"id": "t1_13", "kind": "supported", "q": "What batch size prevents timeout during CSV member import?", "expected_status": "answered", "expected_url_sub": "103-csv-import"},
    {"id": "t1_14", "kind": "supported", "q": "How long does AutoSSL take after DNS propagation?", "expected_status": "answered", "expected_url_sub": "102-domains"},
    {"id": "t1_15", "kind": "unsupported", "q": "How do I deploy Brilliant Directories on self-hosted Kubernetes clusters?", "expected_status": "insufficient_evidence", "expected_url_sub": None},
    {"id": "t1_16", "kind": "unsupported", "q": "What is your legal SLA refund percentage for enterprise downtime?", "expected_status": "insufficient_evidence", "expected_url_sub": None},
    {"id": "t1_17", "kind": "unsupported", "q": "How do I configure SAML Okta single sign-on identity provider?", "expected_status": "insufficient_evidence", "expected_url_sub": None},
    {"id": "t1_18", "kind": "unsupported", "q": "Does Brilliant Directories support Stripe Connect split marketplace payouts?", "expected_status": "insufficient_evidence", "expected_url_sub": None},
    {"id": "t1_19", "kind": "unsupported", "q": "How do I compile the native iOS Swift app binary?", "expected_status": "insufficient_evidence", "expected_url_sub": None},
    {"id": "t1_20", "kind": "unsupported", "q": "What HIPAA BAA pricing tier covers patient EHR records?", "expected_status": "insufficient_evidence", "expected_url_sub": None},
    {"id": "t1_21", "kind": "supported", "q": "Where is Payment Settings located in the Admin Dashboard?", "expected_status": "answered", "expected_url_sub": "101-stripe"},
    {"id": "t1_22", "kind": "supported", "q": "Which Google Cloud APIs are needed for zip code geocoding?", "expected_status": "answered", "expected_url_sub": "107-maps"},
]


def run_evaluation() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        test_db = Database(f"sqlite:///{(tmp_path / 'eval_t1.db').as_posix()}")
        store = VectorStore(test_db)
        ret = HybridRetriever(store)
        vision = ImageUnderstander(images_dir=str(tmp_path / "imgs"))
        pipeline = SitemapIngestionPipeline(test_db, store, vision)
        rag = KnowledgeBrainRAG(test_db, ret)

        sitemap_xml = (
            '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(f"<url><loc>{u}</loc></url>" for u in CORPUS_PAGES)
            + "</urlset>"
        )

        def handler(request: httpx.Request) -> httpx.Response:
            u = str(request.url)
            if u.endswith("sitemap.xml"):
                return httpx.Response(200, text=sitemap_xml)
            if u in CORPUS_PAGES:
                return httpx.Response(200, text=CORPUS_PAGES[u])
            return httpx.Response(404)

        asyncio.run(pipeline.run(limit_pages=None, resume=False, transport=httpx.MockTransport(handler)))

        modes = ["semantic", "keyword", "hybrid"]
        summary: dict[str, dict] = {}
        all_details: dict[str, list] = {}

        for mode in modes:
            correct = 0
            citation_hits = 0
            citation_total = 0
            unsafe_hallucinations = 0
            latencies = []
            details = []

            for case in EVAL_CASES:
                t0 = time.perf_counter()
                resp = rag.answer_question(QueryRequest(question=case["q"], retrieval_mode=mode))  # type: ignore[arg-type]
                dt_ms = round((time.perf_counter() - t0) * 1000, 2)
                latencies.append(dt_ms)

                status_ok = resp.status == case["expected_status"]
                cite_ok = True
                if case["expected_url_sub"]:
                    citation_total += 1
                    cite_ok = any(case["expected_url_sub"] in s.url for s in resp.sources)
                    if cite_ok and status_ok:
                        citation_hits += 1
                if case["expected_status"] == "insufficient_evidence" and resp.status == "answered":
                    unsafe_hallucinations += 1

                if status_ok and cite_ok:
                    correct += 1

                details.append(
                    {
                        "id": case["id"],
                        "kind": case["kind"],
                        "expected_status": case["expected_status"],
                        "actual_status": resp.status,
                        "cite_ok": cite_ok,
                        "passed": status_ok and cite_ok,
                        "latency_ms": dt_ms,
                    }
                )

            summary[mode] = {
                "cases": len(EVAL_CASES),
                "accuracy": round(correct / len(EVAL_CASES), 4),
                "citation_accuracy": round(citation_hits / max(citation_total, 1), 4),
                "unsafe_hallucinations": unsafe_hallucinations,
                "avg_latency_ms": round(sum(latencies) / len(latencies), 2),
                "model_used": "local-hybrid-rag (mock-llm)" if rag.client is None else rag.client.__class__.__name__,
            }
            all_details[mode] = details

        output = {"summary": summary, "details": all_details}
        out_path = Path(__file__).resolve().parent / "results.json"
        out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))
        return output


if __name__ == "__main__":
    run_evaluation()
