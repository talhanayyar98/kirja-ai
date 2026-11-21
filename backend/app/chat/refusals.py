"""The message shown when the chat refuses to answer, in every output language.

A refusal's text is written here, not by the LLM: whether to refuse is decided in code
(ADR-030), and the message must say the same honest thing every time, whatever the
model would have written. It says that no answer could be found in the sources and
whom to ask instead: the sender named in the letter's analysis, or "the sender of the
letter" when the analysis names none. It never gives contact details, because none come
from a verified source here.

Only the English text is the original. None of the translations has been checked by a
native speaker yet, which must happen before the app is published.
"""

from dataclasses import dataclass

from app.schemas.letter import OutputLanguage


@dataclass(frozen=True)
class RefusalText:
    """A language's refusal, with and without the sender's name."""

    # Contains "{sender}", replaced with the sender's name as the letter states it.
    naming_the_sender: str
    without_sender: str


REFUSAL_TEXTS: dict[OutputLanguage, RefusalText] = {
    "en": RefusalText(
        naming_the_sender=(
            "I can't answer this from your letter or from the official guidance I have, "
            "and I won't guess. Please ask the sender directly: {sender}."
        ),
        without_sender=(
            "I can't answer this from your letter or from the official guidance I have, "
            "and I won't guess. Please ask the sender of the letter directly."
        ),
    ),
    "fi": RefusalText(
        naming_the_sender=(
            "En löydä vastausta kirjeestäsi enkä käytössäni olevista viranomaisohjeista, "
            "enkä halua arvata. Kysy asiaa suoraan lähettäjältä: {sender}."
        ),
        without_sender=(
            "En löydä vastausta kirjeestäsi enkä käytössäni olevista viranomaisohjeista, "
            "enkä halua arvata. Kysy asiaa suoraan kirjeen lähettäjältä."
        ),
    ),
    "sv": RefusalText(
        naming_the_sender=(
            "Jag hittar inget svar i ditt brev eller i de myndighetsanvisningar jag har, "
            "och jag vill inte gissa. Fråga avsändaren direkt: {sender}."
        ),
        without_sender=(
            "Jag hittar inget svar i ditt brev eller i de myndighetsanvisningar jag har, "
            "och jag vill inte gissa. Fråga brevets avsändare direkt."
        ),
    ),
    "uk": RefusalText(
        naming_the_sender=(
            "Я не знаходжу відповіді ні у вашому листі, ні в офіційних роз'ясненнях, які "
            "я маю, і не хочу вгадувати. Зверніться безпосередньо до відправника: {sender}."
        ),
        without_sender=(
            "Я не знаходжу відповіді ні у вашому листі, ні в офіційних роз'ясненнях, які "
            "я маю, і не хочу вгадувати. Зверніться безпосередньо до відправника листа."
        ),
    ),
    "ru": RefusalText(
        naming_the_sender=(
            "Я не нахожу ответа ни в вашем письме, ни в официальных разъяснениях, которые "
            "у меня есть, и не хочу гадать. Обратитесь напрямую к отправителю: {sender}."
        ),
        without_sender=(
            "Я не нахожу ответа ни в вашем письме, ни в официальных разъяснениях, которые "
            "у меня есть, и не хочу гадать. Обратитесь напрямую к отправителю письма."
        ),
    ),
    "et": RefusalText(
        naming_the_sender=(
            "Ma ei leia vastust sinu kirjast ega minu käsutuses olevatest ametlikest "
            "juhistest ega taha oletada. Küsi otse saatjalt: {sender}."
        ),
        without_sender=(
            "Ma ei leia vastust sinu kirjast ega minu käsutuses olevatest ametlikest "
            "juhistest ega taha oletada. Küsi otse kirja saatjalt."
        ),
    ),
    "ar": RefusalText(
        naming_the_sender=(
            "لا أجد إجابة في رسالتك ولا في الإرشادات الرسمية المتوفرة لديّ، ولن أخمّن. "
            "يُرجى السؤال مباشرةً لدى الجهة المرسِلة: {sender}."
        ),
        without_sender=(
            "لا أجد إجابة في رسالتك ولا في الإرشادات الرسمية المتوفرة لديّ، ولن أخمّن. "
            "يُرجى السؤال مباشرةً لدى الجهة التي أرسلت الرسالة."
        ),
    ),
}


def refusal_message(language: OutputLanguage, sender: str | None) -> str:
    """The refusal in `language`, naming `sender` if the letter's analysis has one."""
    texts = REFUSAL_TEXTS[language]
    if sender is None or not sender.strip():
        return texts.without_sender
    return texts.naming_the_sender.format(sender=sender.strip())
