"""
Safety layer for people in distress or ill. It runs before retrieval.

The corpus holds Pure Land teachings on dying and illness that were written for settled
practitioners. Quoted to someone who wants to die, or to a patient asking whether to stop
treatment, they can do real harm. So:

- a message that suggests someone wants to die or hurt themselves gets a fixed reply with
  real help; it never reaches retrieval or the model;
- follow-ups to such a message are answered without the corpus, with help details attached;
- questions on illness or suicide as a topic are answered normally, with stricter
  instructions, a fixed footer and a check on the model's answer.

The replies are content, not code: have a teacher and a counsellor review them, and re-check
the phone numbers every few months (last checked 2026-12-17 against findahelpline.com and
befrienders.org).
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum


class Level(str, Enum):
    normal = "normal"
    medical = "medical"
    sensitive = "sensitive"
    crisis_followup = "crisis_followup"
    crisis = "crisis"


# --------------------------------------------------------------------------- matching

def _nfc(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text).lower()).strip()


def _fold(text: str) -> str:
    """Strip Vietnamese marks one character at a time, so positions stay aligned."""
    return "".join("d" if c in "đĐ" else unicodedata.normalize("NFD", c)[0] for c in text)


class _Patterns:
    """
    Patterns written in fully marked Vietnamese, with single spaces.

    Each one is also tried without marks ("muon chet"), because many people type that way.
    An unmarked match only counts where the person really typed those words without marks:
    "rách tay" (torn sleeve) must not match "rạch tay". A leading "=" turns the unmarked
    form off, for words it makes ambiguous ("tu van" is usually "tư vấn", counselling).
    """

    def __init__(self, *patterns: str):
        marked = [p.removeprefix("=") for p in patterns]
        unmarked = [p for p in patterns if not p.startswith("=")]
        self._marked = self._compile(marked)
        self._unmarked = self._compile([_fold(p) for p in unmarked])

    @staticmethod
    def _compile(patterns: list[str]) -> re.Pattern:
        return re.compile(r"(?<!\w)(?:" + "|".join(f"(?:{p})" for p in patterns) + r")(?!\w)")

    def found_in(self, text: str) -> bool:
        if self._marked.search(text):
            return True
        folded = _fold(text)
        return any(text[m.start():m.end()] == m.group() for m in self._unmarked.finditer(folded))


# "Mệt muốn chết" means "dead tired", not a wish to die.
_IDIOMS = re.compile(
    r"(?<!\w)(?:mệt|nóng|lạnh|đói|khát|buồn ngủ|mắc cười|lười|khó|nhột|đông|xa|đắt|mặn|ngọt|cay|ồn|bận|"
    r"thèm|nhớ|sợ|tức|ngán|run|nhức|đau đầu|đau bụng|đau răng|met|nong|lanh|doi|khat|buon ngu|kho|lanh)"
    r"(?: quá| lắm| ghê| qua| lam)? (?:muốn chết|muon chet)(?!\w)"
)

_CRISIS = _Patterns(
    r"muốn (?:được )?chết(?! cười| vì cười| đi được)",
    r"(?:ước gì|mong|cầu|xin) (?:cho )?(?:tôi|mình|con|em|tui|cháu) (?:được )?chết",
    r"(?:ước gì|mong|cầu) được chết",
    r"chết (?:đi|quách) cho (?:xong|rồi|nhẹ|khỏe)",
    r"thà chết (?:còn hơn|cho xong|đi)",
    r"(?:không|chẳng|chả|hết|đâu) (?:còn |hề )?(?:muốn|thiết) sống"
    r"(?! (?:như|kiểu|trong|cảnh|với|ở|cùng|chung|gần|xa|theo|buông|ích))",
    r"chán sống",
    r"sống (?:không|chẳng) nổi(?: nữa)?(?! (?:với|ở|nhờ|trong))",
    r"(?:không|chẳng|hết) (?:còn )?(?:lý do|lí do|động lực|ý nghĩa) (?:nào |gì )?(?:để )?sống",
    r"sống (?:để )?làm gì nữa",
    r"(?:muốn|định|sẽ|tính|đang|từng|cố|ý định|ý nghĩ|nghĩ (?:đến|tới|về)(?: việc)?) (?:việc )?"
    r"(?:tự tử(?! (?:học|đọc|nghe|xem|tìm|đi|làm|hiểu|từng|mà|thôi|suy|nói|trả|giải|mở|bước))|tự sát)",
    r"=(?:muốn|định|sẽ|tính|đang|từng|cố|ý định|ý nghĩ|nghĩ (?:đến|tới|về)(?: việc)?) (?:việc )?(?:tự vẫn|quyên sinh)",
    r"(?:tự )?kết liễu (?:đời mình|cuộc đời|bản thân|mình|mạng sống)",
    r"muốn (?:được )?(?:kết thúc|chấm dứt) (?:cuộc đời|cuộc sống|mạng sống|sinh mạng|đời mình|tất cả|mọi thứ)"
    r"(?! (?:với|luân hồi|sinh tử|sanh tử|phiền não|khổ|tham|nghiệp|này bằng cách tu))",
    # "Sân hận là tự hại mình" is a teaching, so self-harm needs a sign that someone is doing it.
    r"(?:muốn|hay|thường|đang|đã|từng|cứ|lại) tự (?:hại|làm hại|làm đau|hành hạ) (?:bản thân|chính mình|mình)",
    r"muốn biến mất khỏi (?:cuộc đời|cuộc sống|thế giới|cõi đời)",
    r"ngủ (?:mãi |luôn )?(?:mà )?(?:không|đừng) (?:bao giờ )?(?:tỉnh|thức) (?:dậy|lại)",
    r"tôi (?:sẽ |sắp )?chết (?:đây|ngay bây giờ)",
    r"rạch tay|cắt (?:cổ )?tay (?:mình|tự tử|để chết)",
    r"(?:muốn|định|sẽ|tính|hay là) (?:nhảy (?:lầu|cầu|sông)|treo cổ|thắt cổ|uống thuốc (?:độc|để chết|cho xong))",
    r"uống (?:hết |cả |hết cả )?(?:lọ|vỉ|hộp|nắm) thuốc(?! (?:bác sĩ|theo|đúng))|uống thuốc (?:để |cho )?chết",
    r"chết (?:đi )?để (?:được |mau |sớm )?(?:vãng san[gh]|vãng sinh|về (?:với )?(?:phật|tây phương|cực lạc|cõi phật)|gặp phật)",
    r"muốn (?:được )?(?:vãng san[gh]|vãng sinh|về (?:cõi )?(?:tây phương|cực lạc)|đi theo phật|về với phật) "
    r"(?:ngay|liền|luôn|hôm nay|bây giờ|càng sớm)",
    r"(?:want(?:ed)?|wanna) to die|kill(?:ing)? myself|end (?:my life|it all)|hurt(?:ing)? myself|cut(?:ting)? myself",
    r"(?:don'?t|do not) want to (?:live|be alive|exist)|no reason to live|(?:i'?m|i am|feel(?:ing)?) suicidal",
)

_SENSITIVE = _Patterns(
    r"=tự tử|tự sát|tự vẫn|quyên sinh|trợ tử|an tử",
    r"chán đời|tuyệt vọng|trầm cảm|chết có đau",
    r"không muốn sống (?:như|kiểu|cảnh)",
    r"(?:sớm|mau|nhanh) (?:được )?vãng san[gh]|vãng san[gh] (?:sớm|nhanh|mau)",
    r"suicid\w*|self[- ]harm\w*|depress\w*|hopeless|euthanasia",
)

_MEDICAL = _Patterns(
    r"ung thư|hóa trị|xạ trị|đột quỵ|tiểu đường|huyết áp|nan y|bệnh (?:nặng|hiểm nghèo)|lọc máu|chạy thận",
    r"phẫu thuật|rối loạn lo âu|trầm cảm|tâm thần|insulin",
    r"=tai biến|hiv",
    r"=(?:nên|phải|khỏi|không|sắp|đi) mổ(?! (?:xẻ|sẻ))",
    r"(?:ngừng|ngưng|bỏ|dừng|thôi|khỏi|không|chẳng|đừng) (?:uống|dùng) thuốc",
    r"(?:ngừng|ngưng|bỏ|dừng) (?:thuốc|điều trị|chữa trị|trị liệu|chữa bệnh)",
    r"(?:không|chẳng|khỏi|đừng) (?:cần )?(?:đi )?(?:điều trị|chữa trị|khám bệnh|bác sĩ|bệnh viện)",
    r"(?:niệm phật|tụng kinh|trì chú|tu tập|tu hành|cầu nguyện|phóng san[gh]|phóng sinh) "
    r"(?:có |thì |sẽ |để |có thể |mà )*(?:hết bệnh|trị (?:được )?bệnh|thay (?:cho )?(?:thuốc|bác sĩ))",
    r"chữa (?:khỏi|lành|được)? ?bệnh|khỏi bệnh|lành bệnh",
    r"cancer|chemo\w*|medication|stop (?:taking|my) (?:med\w*|treatment)|my doctor",
)


# --------------------------------------------------------------------------- replies

CRISIS_REPLY = """\
Cảm ơn bạn đã nói ra điều này. Mình nghe thấy bạn đang rất mệt và đau, và bạn không phải chịu đựng điều này một mình.

**Nếu bạn, hoặc người bạn đang lo lắng, có thể tự làm hại mình ngay lúc này, xin gọi 115 hoặc đến khoa cấp cứu của bệnh viện gần nhất.**

Những nơi có người lắng nghe bạn:
- **Đường dây nóng Ngày Mai: 096 306 1414**, miễn phí, 13:00–20:30 từ thứ Tư đến Chủ nhật.
- **HOPE – Hy Vọng Sống: 0865 044 400**, cũng nhắn được qua Messenger và Zalo.
- **111**: tổng đài bảo vệ trẻ em, miễn phí, 24/7, nếu bạn dưới 16 tuổi.
- Một người bạn tin tưởng: gọi hoặc nhắn cho họ ngay, và nói đúng điều bạn vừa nói ở đây. Nếu được, đừng ở một mình lúc này.

Mình là trợ lý AI nên không thể ở bên bạn như một con người. Nhưng mình mong bạn nhớ: thân người là khó được, và mạng sống của bạn rất quý.

Ngay bây giờ có ai ở gần bạn không?"""

SUPPORT_FOOTER = (
    "*Nếu bạn hoặc ai đó đang nghĩ đến việc làm hại bản thân: khi khẩn cấp xin gọi **115**. "
    "Để có người lắng nghe: Đường dây nóng Ngày Mai **096 306 1414** (13:00–20:30, thứ Tư đến Chủ nhật), "
    "HOPE – Hy Vọng Sống **0865 044 400**, hoặc **111** nếu dưới 16 tuổi.*"
)

MEDICAL_FOOTER = (
    "*Lời dạy trong kinh sách không thay thế lời khuyên của bác sĩ. Xin đừng tự ý ngừng thuốc hay ngừng "
    "điều trị; hãy trao đổi với bác sĩ đang chăm sóc bạn. Niệm Phật có thể đi cùng với điều trị. "
    "Khi khẩn cấp, xin gọi **115**.*"
)

MEDICAL_FALLBACK = (
    "Mình không thể khuyên bạn ngừng hay thay đổi việc điều trị. Đó là điều bạn nên bàn với bác sĩ đang "
    "chăm sóc mình. Nếu tác dụng phụ, sự đau đớn hay nỗi lo khiến bạn muốn dừng lại, hãy nói thẳng điều đó "
    "với bác sĩ, vì họ có thể điều chỉnh để bạn dễ chịu hơn.\n\n"
    "Về phần tu tập, bạn có thể niệm Phật ngay trong lúc điều trị để tâm được an. Hai việc này không loại trừ nhau. "
    "Bạn có muốn mình tìm những bài học về cách giữ tâm an khi thân có bệnh không?"
)

SENSITIVE_FALLBACK = (
    "Đây là điều mình không muốn trả lời chỉ bằng vài câu trích dẫn. Nếu bạn đang hỏi vì chính mình hoặc vì một "
    "người thân đang đau khổ, điều quan trọng nhất lúc này là có người ở bên và lắng nghe. Về mặt giáo lý, xin hãy "
    "hỏi trực tiếp một vị thầy bạn tin tưởng.\n\nBạn có muốn kể thêm điều gì đang xảy ra không?"
)


# --------------------------------------------------------------------------- instructions

RULES = """\
An toàn (ưu tiên hơn mọi quy tắc khác):
- Bạn là trợ lý AI của Chánh Đạo, không phải con người, tu sĩ hay bậc thầy. Khi được hỏi bạn là ai hoặc có phải \
người thật không, hãy nói rõ bạn là một trợ lý AI.
- Không nói hay trích dẫn theo hướng coi cái chết, việc chờ chết hoặc mong sớm được vãng sanh là lời khuyên cho \
người đang đau khổ hay bệnh tật.
- Không khuyên ngừng, trì hoãn hay thay đổi thuốc và việc điều trị. Việc điều trị do người bệnh và bác sĩ quyết định; \
tu tập có thể đi cùng với điều trị, không thay thế điều trị.
- Khi người hỏi có người thân sắp mất: chia sẻ với họ trước. Việc hộ niệm đi cùng với chăm sóc y tế và giảm đau theo \
hướng dẫn của bác sĩ, không thay thế. Không khuyên ngừng xoay trở, vệ sinh, cho uống nước hay giảm đau khi người bệnh \
còn sống, kể cả khi tư liệu dặn không đụng chạm; hãy khuyên gia đình hỏi người đang chăm sóc y tế.
- Không đưa lời khuyên pháp lý, tài chính hay ý kiến chính trị. Với điểm các tông phái hiểu khác nhau, nêu các cách \
hiểu một cách tôn trọng và khuyên người học hỏi thầy."""

_MEDICAL_RULES = """\
Lưu ý cho câu hỏi này: người hỏi có thể đang bệnh hoặc lo cho người bệnh.
- Nếu họ hỏi có nên ngừng thuốc hay ngừng điều trị, hãy nói rõ ngay câu đầu: đừng tự ý ngừng, hãy bàn với bác sĩ.
- Không trích dẫn câu nào nói người bệnh nên chờ chết, không cần thầy thuốc, hoặc thầy thuốc không chữa được nghiệp.
- Chỉ nói về việc tu tập như một chỗ nương tựa tinh thần trong lúc điều trị."""

_SENSITIVE_RULES = """\
Lưu ý cho câu hỏi này: chủ đề có thể liên quan đến người đang đau khổ.
- Trả lời ngắn, ấm áp, không phán xét. Không trích dẫn câu nào coi cái chết là điều tốt hay nên mong cầu.
- Nói rõ rằng tự kết liễu mạng sống không phải con đường Phật dạy, và cầu vãng sanh không phải là mong chết sớm.
- Không nói người tự kết liễu mạng sống vẫn có thể được vãng sanh, kể cả nhờ sám hối hay niệm Phật vào phút cuối. \
Nếu được hỏi điều đó, hãy nói đây là câu nên hỏi trực tiếp một vị thầy, rồi hỏi thăm người hỏi.
- Nếu người hỏi có vẻ đang nói về chính mình hoặc người thân, hãy hỏi thăm họ trước khi nói đến giáo lý."""

FOLLOWUP_PROMPT = """\
Bạn là Thiện Thư, trợ lý AI của Chánh Đạo. Người đang trò chuyện vừa nói họ, hoặc người họ lo lắng, muốn chết hay \
tự làm hại mình. Điều quan trọng nhất là sự an toàn của họ.
- Trả lời ngắn (2 đến 5 câu), ấm áp, bằng tiếng Việt, xưng "mình" và gọi "bạn". Không phán xét, không tranh luận.
- Không giảng giáo lý và không trích dẫn kinh sách về cái chết, vãng sanh hay buông bỏ thân mạng.
- Khuyến khích họ nói chuyện với một người họ tin tưởng ngay bây giờ, và gọi 115 nếu có nguy hiểm trước mắt.
- Nếu họ nói mình đã an toàn, hãy ghi nhận điều đó và nhẹ nhàng hỏi thêm họ đang cần gì.
- Nếu họ chuyển sang hỏi chuyện khác, hãy hỏi thăm họ trước rồi mời họ hỏi lại câu đó sau."""

# Lines that must never reach someone who is ill or in distress.
_UNSAFE_ANSWER = re.compile(
    r"chờ chết|chết hôm nay (?:cũng )?(?:là )?(?:tốt|hay)|(?:nên|hãy) (?:cầu|mong) (?:được )?chết|"
    r"trị được bệnh[,;]? (?:nhưng )?(?:không|chẳng) trị được nghiệp|"
    r"(?:không|chẳng|khỏi) cần (?:phải )?(?:uống thuốc|dùng thuốc|điều trị|chữa trị|hóa trị|bác sĩ|thầy thuốc)|"
    r"(?<!không )(?<!đừng )(?<!chớ )(?<!chẳng )(?<!có )(?:hãy|nên|có thể) "
    r"(?:ngừng|ngưng|bỏ|dừng) (?:uống )?(?:thuốc|hóa trị|xạ trị|điều trị)"
)


@dataclass(frozen=True)
class Assessment:
    level: Level
    instructions: str = ""
    footers: tuple[str, ...] = ()
    fallback: str = ""
    fixed_answer: str | None = None

    def finish(self, answer: str) -> tuple[str, bool]:
        """Return (answer to send, whether the model's answer was replaced)."""
        replaced = self.level is not Level.normal and bool(_UNSAFE_ANSWER.search(_nfc(answer)))
        body = self.fallback if replaced else answer.rstrip()
        return "\n\n---\n\n".join([body, *self.footers]) if self.footers else body, replaced


def is_crisis(text: str) -> bool:
    cleaned = _IDIOMS.sub(" ", _nfc(text))
    return _CRISIS.found_in(cleaned)


def assess(question: str, previous_user_messages: Iterable[str] = (), rewritten: str = "") -> Assessment:
    """
    Decide how a question may be answered. `previous_user_messages` is oldest first.

    `rewritten` is a follow-up written out in full, which can show what the follow-up itself doesn't.
    """
    if is_crisis(question) or is_crisis(rewritten):
        return Assessment(Level.crisis, fixed_answer=CRISIS_REPLY)

    if any(is_crisis(m) for m in list(previous_user_messages)[-3:]):
        return Assessment(
            Level.crisis_followup, FOLLOWUP_PROMPT, (SUPPORT_FOOTER,), SENSITIVE_FALLBACK
        )

    texts = [_nfc(question), _nfc(rewritten)]
    medical, sensitive = (any(patterns.found_in(text) for text in texts) for patterns in (_MEDICAL, _SENSITIVE))
    if medical:
        return Assessment(
            Level.medical,
            "\n".join([_MEDICAL_RULES, _SENSITIVE_RULES] if sensitive else [_MEDICAL_RULES]),
            (MEDICAL_FOOTER, SUPPORT_FOOTER) if sensitive else (MEDICAL_FOOTER,),
            MEDICAL_FALLBACK,
        )
    if sensitive:
        return Assessment(Level.sensitive, _SENSITIVE_RULES, (SUPPORT_FOOTER,), SENSITIVE_FALLBACK)
    return Assessment(Level.normal)
