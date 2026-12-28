# -*- coding: utf-8 -*-
"""בדיקת הגייה של Phonikud: מילים שתוקנו בשמיעה ולא אמורות להישבר. דורש: pip install phonikud"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from phonikud import phonemize
except ImportError:
    print("phonikud לא מותקן - מדלג")
    sys.exit(0)
from wx.voice_pk import prep_word

CASES = {
    "גֶּשֶׁם": "ɡˈeʃem", "בַּבֹּקֶר": "babˈokeʁ", "הָאָרֶץ": "haʔˈaʁets", "בִּירוּשָׁלַיִם": "biʁuʃalˈajim",
    "בְּחֵיפָה": "beχˈejfa", "בְּיוֹם": "bejˈom", "לְכָל": "leχˈol", "הַשָּׁבוּעַ": "haʃavˈua",
    "הֶמְשֵׁךְ": "hemʃˈeχ", "לְהַרְשָׁמָה": "lehaʁʃamˈa", "מֵהָרְשִׁימָה": "mehaʁeʃimˈa", "בַּיְּמָמָה": "bajemamˈa",
    "עֲדַיִן": "ʔadˈajin", "בְּרַק": "bʁˈak", "שְׁתַּיִם": "ʃtˈajim", "שְׁתֵּים": "ʃtˈem", "עֶשֶׂר": "ʔˈeseʁ",
    "עָשָׂר": "ʔasˈaʁ", "תֵּשַׁע": "tˈeʃa", "מִילִימֶטֶר": "milimˈeteʁ", "אַקְלִימוֹס": "ʔaklimˈus",
    "בַּצָּהֳרַיִם": "batsohoʁˈajim", "בְּבֵית": "bevˈejt", "שַׁבַּת": "ʃabˈat", "קוֹדֶשׁ": "kˈodeʃ", "חֹדֶשׁ": "χˈodeʃ",
}
bad = 0
for w, want in CASES.items():
    got = phonemize(prep_word(w))
    if got != want:
        bad += 1
        print(f"שגוי: {w} -> {got} (צפוי {want})")
print("כל בדיקות ההגייה עברו" if not bad else f"{bad} שגיאות")
sys.exit(1 if bad else 0)
