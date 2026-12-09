import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dealbot.config import Settings, load_wishlist, load_sources
from dealbot.llm import parse_verdict
from dealbot.matcher import prefilter
from dealbot.models import Deal, Verdict, WishItem
from dealbot.pipeline import run_cycle
from dealbot.pricing import extract_prices, lowest_price
from dealbot.storage import Store
from dealbot.llm import LLMTransient

ROOT = Path(__file__).resolve().parent.parent


def deal(title, summary="", link="http://x/1", ts=None, id=None):
    return Deal(id=id or title, title=title, link=link, source="test", summary=summary, published_ts=ts)


def test_prices():
    assert lowest_price("boAt Airdopes @ Rs 799 (MRP Rs 4,490)") == 799
    assert lowest_price("MRP ₹2999, now ₹799") == 799
    assert lowest_price("only 1,299/- today") == 1299
    assert lowest_price("₹1.5k deal") == 1500
    assert lowest_price("great deal no price") is None
    assert extract_prices("50% off") == []


def test_prefilter():
    item = WishItem(name="Laptop backpack", keywords=["laptop backpack", "backpack"], exclude=["kids"], max_price=700)
    assert prefilter(item, deal("Wildcraft Laptop Backpack 30L @ ₹549"))[0]
    assert not prefilter(item, deal("Wildcraft Laptop Backpack @ ₹2499"))[0]  # over budget
    assert not prefilter(item, deal("Kids backpack @ ₹300"))[0]  # excluded
    assert not prefilter(item, deal("Bluetooth speaker @ ₹300"))[0]  # no keyword
    assert prefilter(item, deal("Backpacks sale, no price shown"))[0]  # plural + unknown price passes
    ok, price = prefilter(item, deal("Skybags backpack Rs 599"))
    assert ok and price == 599


def test_parse_verdict():
    v = parse_verdict('```json\n{"match": true, "confidence": 88, "reason": "fits"}\n```')
    assert v.match and v.confidence == 88
    assert not parse_verdict("garbage").match


class FakeLLM:
    def __init__(self, verdict=None, fail=False):
        self.verdict = verdict or Verdict(True, 90, "good fit")
        self.fail = fail
        self.calls = 0

    def judge(self, item, deal, price):
        self.calls += 1
        if self.fail:
            raise LLMTransient("rate limited")
        return self.verdict


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send(self, text):
        self.sent.append(text)


def make_cfg():
    cfg = Settings.from_env()
    cfg.max_deal_age_hours = 12
    cfg.min_confidence = 70
    cfg.max_llm_calls_per_cycle = 20
    return cfg


def test_pipeline_alerts_once_and_dedupes():
    wishlist = [WishItem(name="Wireless earbuds", keywords=["earbuds"], max_price=1200)]
    deals = [deal("boAt earbuds @ ₹799", id="a", ts=time.time()), deal("Cotton shirt @ ₹299", id="b")]
    with tempfile.TemporaryDirectory() as d:
        store = Store(str(Path(d) / "t.db"))
        n, llm = FakeNotifier(), FakeLLM()
        s1 = run_cycle(deals, wishlist, make_cfg(), store, llm, n)
        assert s1.alerts == 1 and llm.calls == 1 and "boAt earbuds" in n.sent[0]
        s2 = run_cycle(deals, wishlist, make_cfg(), store, llm, n)  # same feed again
        assert s2.alerts == 0 and len(n.sent) == 1 and llm.calls == 1


def test_pipeline_low_confidence_and_stale():
    wishlist = [WishItem(name="Wireless earbuds", keywords=["earbuds"])]
    with tempfile.TemporaryDirectory() as d:
        store = Store(str(Path(d) / "t.db"))
        n = FakeNotifier()
        run_cycle([deal("earbuds ₹500", id="a")], wishlist, make_cfg(), store, FakeLLM(Verdict(True, 40, "meh")), n)
        assert n.sent == []
        old = deal("earbuds ₹500", id="old", ts=time.time() - 3 * 86400)
        run_cycle([old], wishlist, make_cfg(), store, FakeLLM(), n)
        assert n.sent == []  # too old


def test_pipeline_retries_after_llm_failure():
    wishlist = [WishItem(name="Wireless earbuds", keywords=["earbuds"])]
    deals = [deal("earbuds ₹500", id="a")]
    with tempfile.TemporaryDirectory() as d:
        store = Store(str(Path(d) / "t.db"))
        n = FakeNotifier()
        s1 = run_cycle(deals, wishlist, make_cfg(), store, FakeLLM(fail=True), n)
        assert s1.deferred == 1 and n.sent == []
        s2 = run_cycle(deals, wishlist, make_cfg(), store, FakeLLM(), n)  # works next cycle
        assert s2.alerts == 1


def test_no_llm_mode_sends_keyword_matches():
    wishlist = [WishItem(name="Wireless earbuds", keywords=["earbuds"], max_price=1000)]
    with tempfile.TemporaryDirectory() as d:
        store = Store(str(Path(d) / "t.db"))
        n = FakeNotifier()
        s = run_cycle([deal("earbuds ₹500", id="a")], wishlist, make_cfg(), store, None, n)
        assert s.alerts == 1 and "not AI-checked" in n.sent[0]


def test_shipped_config_files_load():
    items = load_wishlist(ROOT / "wishlist.yaml")
    assert len(items) == 3 and items[1].keywords[0] == "mechanical keyboard"
    assert [s["name"] for s in load_sources(ROOT / "config.yaml")] == ["Desidime", "r/dealsindia"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
