# Prompt templates

Prompts live here as files, not as inline strings, so they can be reviewed, diffed and
discussed on their own. `app/llm/prompt_files.py` reads them; placeholders use
`string.Template`'s `$name` syntax.

| File | Used by | Purpose |
| ---- | ------- | ------- |
| `extract_letter.md` | `extraction/extractor.py` | System prompt for extracting a `LetterExtraction` from a redacted letter |
| `correct_invalid_output.md` | `llm/provider.py` | The one follow-up message sent when an answer fails validation; `$errors` lists the problems |

`extract_letter.md` has no placeholders: the output language and the letter go into the
user message, so the system prompt is identical on every request.
