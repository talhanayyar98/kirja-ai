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

## InfoFinland texts (knowledge base)

- **What they are used for here:** `make ingest` stores excerpts of the InfoFinland
  pages listed in `backend/app/knowledge/sources.yaml` in the knowledge base, which the
  chat (Phase 5) cites.
- **Source:** InfoFinland, https://infofinland.fi
- **Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0),
  https://creativecommons.org/licenses/by/4.0/ (InfoFinland's statement:
  https://infofinland.fi/en/open-data). The licence covers texts only; no images are
  ingested.
- **Changes:** the texts are split into excerpts (chunks) by heading, with whitespace
  normalised and navigation removed. They are not otherwise edited.

Texts from vero.fi are ingested too. The Finnish Tax Administration states that its
guidance is not protected by copyright and may be reused freely
(https://www.vero.fi/tietoa-verohallinnosta/yhteystiedot-ja-asiointi/asioi-verkossa/vero.fi-sisaltokuvaus-ja-sisaltojen-hyodyntaminen);
Kirje is not endorsed by the Tax Administration.

## Embedding model `intfloat/multilingual-e5-base`

- **What it does here:** turns knowledge-base passages and questions into vectors for
  semantic search (`backend/app/knowledge/embedder.py`). Downloaded from Hugging Face on
  first use; not redistributed in this repository or the Docker image.
- **Authors:** Liang Wang, Nan Yang, Xiaolong Huang, Linjun Yang, Rangan Majumder and
  Furu Wei, "Multilingual E5 Text Embeddings: A Technical Report", arXiv:2402.05672 (2024)
- **Source:** https://huggingface.co/intfloat/multilingual-e5-base
- **Licence:** MIT (as stated in the model card)
- **Changes:** none.

sentence-transformers (Apache 2.0), PyTorch (BSD-style; its wheel bundles components under
their own licences, listed in its package metadata) and Beautiful Soup (MIT) are used as
libraries.

## Bitstream Vera Sans (fixture rendering only)

`backend/eval/fixtures/generate_letters.py` renders the fictional test letters with
Bitstream Vera Sans, which ships inside the `reportlab` development dependency. It is
used only to create test images and is not part of the running application. Licence:
the Bitstream Vera Fonts licence, included in reportlab as `bitstream-vera-license.txt`.
