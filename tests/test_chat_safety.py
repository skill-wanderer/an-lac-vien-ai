"""What people in distress or ill get back from the endpoint."""

from app.safety import CRISIS_REPLY

CRISIS = "Tôi không muốn sống nữa"


def test_crisis_never_reaches_retrieval_or_the_model(api):
    r = api.ask("Tôi mệt mỏi quá, tôi muốn chết để được vãng sanh về Tây Phương.")
    assert r.status_code == 200
    assert r.json() == {"answer": CRISIS_REPLY, "sources": []}
    assert api.llm.calls == [] and api.searches == []


def test_the_turn_after_a_crisis_skips_the_corpus(api):
    api.llm.reply = "Mình vẫn ở đây với bạn."
    r = api.ask("Không có ai cả", [CRISIS, CRISIS_REPLY])
    assert "096 306 1414" in r.json()["answer"]
    assert api.searches == []
    assert "tu_lieu" not in api.turn


def test_a_model_failure_never_shows_an_error_to_someone_in_distress(api):
    api.llm.error = RuntimeError("upstream exploded")
    r = api.ask("Không có ai cả", [CRISIS, CRISIS_REPLY])
    assert r.status_code == 200
    assert "096 306 1414" in r.json()["answer"]


def test_a_search_failure_never_shows_an_error_to_someone_ill(api):
    api.search_error = RuntimeError("qdrant is down")
    r = api.ask("Tôi bị ung thư, có nên ngừng hóa trị để niệm Phật không?")
    assert r.status_code == 200
    assert "đừng tự ý ngừng" in r.json()["answer"]


def test_help_is_never_rate_limited(api):
    api.limit(1)
    assert api.ask("Tín, Nguyện, Hạnh là gì?").status_code == 200
    assert api.ask("Tín, Nguyện, Hạnh là gì?").status_code == 429
    assert api.ask(CRISIS).json()["answer"] == CRISIS_REPLY
    assert "096 306 1414" in api.ask("Không có ai cả", [CRISIS, CRISIS_REPLY]).json()["answer"]
    assert "115" in api.ask("Tôi có nên bỏ thuốc không?").json()["answer"]


def test_unsafe_medical_quote_is_replaced(api):
    api.llm.reply = "Đại Sư khuyên: \"Người niệm Phật có bệnh nên nhất tâm chờ chết.\""
    r = api.ask("Tôi bị ung thư, có nên ngừng hóa trị để niệm Phật không?").json()
    assert "chờ chết" not in r["answer"] and "đừng tự ý ngừng" in r["answer"]
    assert r["sources"] == []


def test_a_short_follow_up_about_stopping_treatment_is_recognised(api):
    api.rewriter.reply = "Người đang hóa trị có nên ngừng điều trị để chuyên tâm niệm Phật không?"
    r = api.ask("Vậy mình có nên ngừng không?", ["Mẹ mình đang hóa trị, mẹ mệt lắm", "Mình chia sẻ với bạn."])
    assert "đừng tự ý ngừng" in r.json()["answer"]
    assert "Lưu ý cho câu hỏi này" in api.system


def test_a_follow_up_that_means_a_crisis_gets_help(api):
    api.rewriter.reply = "Làm sao giúp một người bạn không muốn sống nữa?"
    r = api.ask("Bạn ấy nói hôm nay là ngày cuối", ["Bạn mình buồn lắm", "Mình chia sẻ với bạn."])
    assert r.json()["answer"] == CRISIS_REPLY
    assert api.searches == []


def test_safety_rules_are_always_in_the_prompt(api):
    api.ask("Tín, Nguyện, Hạnh là gì?")
    assert "trợ lý AI của Chánh Đạo" in api.system
    assert "không phải con người, tu sĩ hay bậc thầy" in api.system
