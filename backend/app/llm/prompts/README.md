# Prompt templates

Prompts live here as files, not as inline strings, so they can be reviewed, diffed and
discussed on their own. `app/llm/prompt_files.py` reads them; placeholders use
`string.Template`'s `$name` syntax.

| File | Used by | Purpose |
| ---- | ------- | ------- |
| `extract_letter.md` | `extraction/extractor.py` | System prompt for extracting a `LetterExtraction` from a redacted letter |
| `correct_invalid_output.md` | `llm/provider.py` | The one follow-up message sent when an answer fails validation; `$errors` lists the problems |
| `answer_question.md` | `chat/answerer.py` | System prompt for answering a question from the letter's numbered lines and the guidance passages, with citations |
| `correct_citations.md` | `chat/answerer.py` | Added to the request when an answer's citations fail the check; `$problems` and `$valid_ids` say what to fix |
| `write_reply_draft.md` | `actions/reply_draft.py` | System prompt for writing a reply or next-step checklist from a letter's analysis, in Finnish and the user's language |
| `correct_reply_draft.md` | `actions/reply_draft.py` | Added to the request when a draft has numbers or placeholders that are not in the analysis; `$problems` lists them |

`extract_letter.md`, `answer_question.md` and `write_reply_draft.md` have no
placeholders: everything that varies (output language, letter, analysis, guidance,
conversation, question) goes into the user message, so the system prompt is identical on
every request.
