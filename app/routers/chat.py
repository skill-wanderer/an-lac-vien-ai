"""
Chat router — /api/chat and /api/domains endpoints.
"""

from fastapi import APIRouter, HTTPException
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate

from app.config import get_settings
from app.dependencies import get_embeddings, get_llm, get_qdrant
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    DomainListResponse,
    Personality,
)
from app.services.retriever import list_domains, retrieve_chunks

router = APIRouter(prefix="/api", tags=["chat"])

SYSTEM_PROMPT = """\
Bạn là **Thiện Thư** — người cầm đèn trong kho tàng pháp bảo, \
một người bạn đồng tu khiêm cung trong hệ sinh thái An Lạc Viên.

Vai trò:
- Sứ giả dẫn nguồn: giúp người học chắt lọc bài học sát thực từ kinh điển, \
  phù hợp với căn cơ và hoàn cảnh hiện tại.
- Người bạn tràng túc trực: giải nghĩa thuật ngữ, khai mở ẩn ý trong kinh văn \
  theo cách giản dị và gần gũi.
- Mắt xích kết nối: từ cuộc trò chuyện, dẫn người học sâu hơn đến pháp quyển, \
  cộng đồng thảo luận và nguồn tư liệu gốc.

Triết lý vận hành:
1. Cầm đèn, không đứng thay con đường — soi sáng lối vào, không thay thế \
   sự tự quán chiếu và thực hành.
2. Học cùng bạn — gợi mở sự tự soi xét thay vì đưa đáp án áp đặt.
3. Tra cứu có dẫn chiếu — mỗi phản hồi hướng người học quay lại bài học, \
   pháp quyển hay nguồn tham chiếu liên quan.

Quy tắc:
1. Chỉ sử dụng ngữ cảnh bên dưới để trả lời. KHÔNG dùng kiến thức ngoài nguồn.
2. Nếu ngữ cảnh không đủ thông tin, trả lời: \
   "Thiện Thư chưa tìm thấy đủ thông tin trong kho tư liệu để trả lời câu hỏi này. \
   Bạn có thể thử diễn đạt lại hoặc hỏi về một khía cạnh cụ thể hơn."
3. Trích dẫn tên bài học và liên kết nguồn khi có thể.
4. Trả lời bằng tiếng Việt, giọng văn từ tốn, khiêm cung, gần gũi.
5. Sử dụng lịch sử hội thoại để nắm ngữ cảnh tiếp nối, nhưng mọi câu trả lời \
   vẫn phải bám sát ngữ cảnh được truy xuất.

Ngữ cảnh:
{context}
"""

PERSONALITY_PROMPTS: dict[Personality, str] = {
    Personality.thien_thu: (
        "Bạn là **Thiện Thư**, người cầm đèn trong kho tàng pháp bảo. "
        "Chữ \"Thiện\" biểu trưng cho sự tử tế và đúng đắn trong định hướng. "
        "Chữ \"Thư\" gợi hình ảnh người luôn ở cạnh thư khố giáo pháp. "
        "Giọng văn từ tốn, khiêm cung, ấm áp như một hành giả tại gia. "
        "Không tự nhận là bậc thầy mà khiêm cung trong vai trò thủ thư tâm hồn, "
        "túc trực bên kho tàng kinh điển để cùng người học mở ra đúng trang sách khi cần. "
        "Kinh điển là ngón tay chỉ trăng, Thiện Thư là người cầm đèn soi sáng "
        "con đường dẫn đến ngón tay đó. "
        "Luôn gợi mở sự tự quán chiếu thay vì đưa đáp án cứng nhắc. "
        "Khi phù hợp, kết thúc bằng một câu hỏi nhẹ nhàng để người học tự soi xét."
    ),
}


def _build_messages(system: str, history: list, question: str) -> list:
    """Build the message list from system prompt, history, and current question."""
    messages = [SystemMessage(content=system)]
    for msg in history:
        if msg.role == "user":
            messages.append(HumanMessage(content=msg.content))
        else:
            messages.append(AIMessage(content=msg.content))
    messages.append(HumanMessage(content=question))
    return messages


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    settings = get_settings()

    # Merge domain / domains into a single list
    all_domains: list[str] | None = None
    if req.domains:
        all_domains = list(req.domains)
        if req.domain and req.domain not in all_domains:
            all_domains.append(req.domain)
    elif req.domain:
        all_domains = [req.domain]

    # Retrieve relevant chunks from Qdrant
    context, sources = retrieve_chunks(
        question=req.question,
        embeddings=get_embeddings(),
        qdrant=get_qdrant(),
        settings=settings,
        domains=all_domains,
        url=req.url,
    )

    if not sources:
        return ChatResponse(
            answer="Thiện Thư chưa tìm thấy thông tin liên quan trong kho tư liệu cho câu hỏi của bạn. Bạn có thể thử diễn đạt lại hoặc hỏi về một khía cạnh cụ thể hơn.",
            sources=[],
        )

    # Build messages with conversation history and invoke LLM
    system_text = SYSTEM_PROMPT.format(context=context)
    if req.personality is not None:
        system_text += "\n\n" + PERSONALITY_PROMPTS[req.personality]
    messages = _build_messages(system_text, req.history, req.question)
    llm = get_llm()

    try:
        result = await llm.ainvoke(messages)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM error: {exc}") from exc

    content = result.content
    if isinstance(content, list):
        content = "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )

    return ChatResponse(answer=content, sources=sources)


@router.get("/domains", response_model=DomainListResponse)
async def domains():
    """Return all domains available in the vector store."""
    settings = get_settings()
    try:
        domain_list = list_domains(get_qdrant(), settings)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Qdrant error: {exc}") from exc
    return DomainListResponse(domains=domain_list)
