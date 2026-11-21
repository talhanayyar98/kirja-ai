"""A manual demo of the chat: five questions about a fictional letter, with the REAL LLM.

Run from backend/, with the database running and the knowledge base ingested:
    uv run python -m eval.chat_demo

It costs six paid LLM calls (one letter analysis, five answers; more if an answer is
regenerated). The letter is the fictional Vero payment reminder. It is analysed by the
same pipeline as POST /letters/analyze, and each question goes through the same answerer
as POST /chat, including the relevance gate and the citation check. The fourth question
is a follow-up that only makes sense with the conversation before it, and the fifth
should be refused. Answers vary from run to run; nothing here is a test.
"""

from pathlib import Path

from app import pipeline
from app.api.dependencies import get_knowledge_search
from app.chat.answerer import answer_question
from app.config import get_settings
from app.knowledge.embedder import SentenceTransformerEmbedder
from app.knowledge.sources import load_sources
from app.llm.anthropic_provider import AnthropicProvider
from app.logging_setup import configure_logging
from app.privacy.redactor import Redactor
from app.schemas.chat import ChatAnswer, ChatLetter, ChatMessage, ChatRequest, GuidanceCitation
from app.schemas.letter import OutputLanguage

LETTER_FILE = Path(__file__).parent / "fixtures" / "letters" / "vero_payment_reminder.png"

# (question, output language, whether it continues the previous conversation)
QUESTIONS: list[tuple[str, OutputLanguage, bool]] = [
    ("When do I have to pay, and how much?", "en", False),
    ("Can I pay this back tax in several instalments?", "en", False),
    ("Mitä tapahtuu, jos maksan eräpäivän jälkeen?", "fi", False),
    ("And if I cannot pay all of it even then, what can I do?", "en", True),
    ("What is the best recipe for karjalanpiirakka?", "en", False),
]


def print_answer(number: int, question: str, answer: ChatAnswer) -> None:
    """The question, the answer and where each citation points."""
    print(f"\n--- Question {number}: {question}")
    status = f"REFUSED ({answer.refusal_reason})" if answer.refused else "answered"
    print(f"[{status}]\n{answer.answer}")
    for citation in answer.citations:
        if isinstance(citation, GuidanceCitation):
            print(f"  [{citation.id}] {citation.organisation}: {citation.heading_path}")
            print(f"       {citation.url}")
        else:
            print(f"  [{citation.id}] letter line {citation.line_number}: {citation.text}")


def main() -> None:
    """Analyse the letter, then ask the questions one by one."""
    settings = get_settings()
    configure_logging("WARNING")
    redactor = Redactor.with_spacy_names()
    llm = AnthropicProvider.from_settings(settings)
    embedder = SentenceTransformerEmbedder.from_settings(settings)
    search = get_knowledge_search(settings, embedder)
    licences = load_sources().licences_by_name()

    analysed = pipeline.analyze_letter(
        LETTER_FILE.read_bytes(),
        settings=settings,
        redactor=redactor,
        llm=llm,
        output_language="en",
    )
    print(f"Letter: {LETTER_FILE.name} (fictional)")
    print(f"Analysis summary: {analysed.analysis.summary if analysed.analysis else None}")

    letter = ChatLetter(redacted_text=analysed.redacted_text, analysis=analysed.analysis)
    history: list[ChatMessage] = []
    for number, (question, language, follows_up) in enumerate(QUESTIONS, start=1):
        request = ChatRequest(
            letter=letter,
            history=history if follows_up else [],
            question=question,
            output_language=language,
        )
        answer = answer_question(
            request, search=search, llm=llm, redactor=redactor, licences=licences, settings=settings
        )
        print_answer(number, question, answer)
        history = [
            *history,
            ChatMessage(role="user", text=question),
            ChatMessage(role="assistant", text=answer.answer),
        ]


if __name__ == "__main__":
    main()
