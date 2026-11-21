"""The notice that marks a reply draft as an AI draft to review, in every output language.

It is written here, not by the LLM, for the same reason as the chat's refusals
(chat/refusals.py): the warning must say the same thing every time, whatever the model
writes. The UI shows it with the draft. It refers to the parentheses because the draft
marks what the user must fill in, such as their name, in parentheses.

Only the English text is the original. None of the translations has been checked by a
native speaker yet, which must happen before the app is published.
"""

from app.schemas.letter import OutputLanguage

REVIEW_NOTICES: dict[OutputLanguage, str] = {
    "en": (
        "This is a draft written by AI from your letter. Check every detail against the "
        "letter and fill in the parts in parentheses before you send it or act on it. "
        "It is not legal advice."
    ),
    "fi": (
        "Tämä on tekoälyn kirjeesi perusteella kirjoittama luonnos. Tarkista jokainen "
        "kohta kirjeestä ja täydennä sulkeissa olevat kohdat ennen kuin lähetät sen tai "
        "toimit sen mukaan. Tämä ei ole oikeudellista neuvontaa."
    ),
    "sv": (
        "Det här är ett utkast som AI har skrivit utifrån ditt brev. Kontrollera varje "
        "uppgift mot brevet och fyll i delarna inom parentes innan du skickar det eller "
        "agerar utifrån det. Det är inte juridisk rådgivning."
    ),
    "uk": (
        "Це чернетка, яку штучний інтелект написав на основі вашого листа. Перевірте "
        "кожну деталь за листом і заповніть частини в дужках, перш ніж надсилати її або "
        "діяти за нею. Це не юридична консультація."
    ),
    "ru": (
        "Это черновик, который искусственный интеллект написал на основе вашего письма. "
        "Проверьте каждую деталь по письму и заполните части в скобках, прежде чем "
        "отправлять его или действовать по нему. Это не юридическая консультация."
    ),
    "et": (
        "See on mustand, mille tehisintellekt kirjutas sinu kirja põhjal. Kontrolli iga "
        "üksikasja kirjast ja täida sulgudes olevad kohad enne, kui selle saadad või "
        "selle järgi tegutsed. See ei ole õigusabi."
    ),
    "ar": (
        "هذه مسودة كتبها الذكاء الاصطناعي بناءً على رسالتك. تحقّق من كل تفصيل مقارنةً "
        "بالرسالة واملأ الأجزاء الواردة بين قوسين قبل إرسالها أو التصرّف بناءً عليها. "
        "هذه ليست استشارة قانونية."
    ),
}
