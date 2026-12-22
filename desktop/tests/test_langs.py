# SPDX-License-Identifier: MIT
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fling_langs as L
import fling_i18n_packs as P

def test_known_and_resolve():
    assert L.known("de")
    assert not L.known("xx")
    assert L.from_tag("pt-BR") == "pt"
    assert L.from_tag("zh_CN") == "zh"
    assert L.resolve("auto") in L.CODES
    assert L.resolve("fr") == "fr"

def test_packs_translate():
    assert P.translate_en("de", "Language") == "Sprache"
    assert P.translate_en("fr", "Skip")
    assert P.WELCOME.get("de")
