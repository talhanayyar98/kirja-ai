# Third-party notices

Software and data used by Kirje whose licence asks for attribution beyond the
dependency lists in `backend/pyproject.toml` and `frontend/package.json`.

## spaCy Finnish pipeline `fi_core_news_lg` 3.8.0

- **What it does here:** detects person names, so they can be redacted before any
  text is sent to an LLM (`backend/app/privacy/detectors.py`).
- **Author:** Explosion (https://explosion.ai)
- **Source:** https://github.com/explosion/spacy-models/releases/tag/fi_core_news_lg-3.8.0
- **Licence:** Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0),
  https://creativecommons.org/licenses/by-sa/4.0/
- **Changes:** none. The model is installed and used as published; the backend loads
  only its `tok2vec` and `ner` components.
- **Trained on** (as listed in the model's `meta.json`):
  - UD Finnish TDT v2.8, by Filip Ginter, Jenna Kanerva, Veronika Laippala, Niko Miekka,
    Anna Missilä, Stina Ojala and Sampo Pyysalo (CC BY-SA 4.0),
    https://github.com/UniversalDependencies/UD_Finnish-TDT
  - TurkuONE (ffe2040e), by Jouni Luoma, Li-Hsin Chang, Filip Ginter and Sampo Pyysalo
    (CC BY-SA 4.0), https://github.com/TurkuNLP/turku-one
  - Explosion Vectors (OSCAR 2109, Wikipedia, OpenSubtitles, WMT News Crawl), by
    Explosion (CC0), https://github.com/explosion/spacy-vectors-builder

The spaCy library itself is MIT-licensed.

## Bitstream Vera Sans (fixture rendering only)

`backend/eval/fixtures/generate_letters.py` renders the fictional test letters with
Bitstream Vera Sans, which ships inside the `reportlab` development dependency. It is
used only to create test images and is not part of the running application. Licence:
the Bitstream Vera Fonts licence, included in reportlab as `bitstream-vera-license.txt`.
