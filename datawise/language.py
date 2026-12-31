"""Common English and Hinglish analytics phrasing for the local planner."""

import re

from .analysis import normalized_name


PHRASES = {
    "data samjhao": "explain the dataset", "dataset samjhao": "explain the dataset",
    "data ko samjhao": "explain the dataset", "business mein": "business",
    "sabse zyada": "highest", "sabse kam": "lowest", "sabse acha": "best",
    "sabse achha": "best", "sabse accha": "best", "kaun sa": "which",
    "kaunsa": "which", "kaunsi": "which", "kaunse": "which", "kis product": "which product",
    "kis category": "which category", "kis region": "which region",
    "kyun": "why", "kyu": "why", "kyon": "why", "kitna": "total",
    "kitni": "total", "kitne": "total", "badha": "increased", "badhi": "increased",
    "ghata": "decreased", "ghati": "decreased", "giri": "decreased",
    "gir gaya": "decreased", "gir gayi": "decreased", "badh gaya": "increased",
    "samjhao": "explain", "samjhaao": "explain", "salah": "recommendations",
    "sujhav": "recommendations", "dikkat": "issues", "preshani": "issues",
    "ka karan": "why", "ke karan": "why", "batao": "", "bataiye": "",
    "hai": "", "hain": "", "ka": "", "ki": "", "ke": "", "mein": "in", "kya": "",
    "कितना": "total", "कितनी": "total", "कितने": "total", "क्यों": "why",
    "सबसे ज्यादा": "highest", "सबसे ज़्यादा": "highest", "सबसे कम": "lowest",
    "कौन सा": "which", "बताओ": "", "समझाओ": "explain", "है": "", "में": "in",
}


def normalize_question(question: str) -> str:
    text = question
    pattern = r"(?<!\w)(?:" + "|".join(re.escape(p) for p in sorted(PHRASES, key=len, reverse=True)) + r")(?!\w)"
    return normalized_name(re.sub(pattern, lambda m: PHRASES[m.group().lower()], text, flags=re.IGNORECASE))


def simple_answer(question: str, answer: str) -> str:
    """Render common calculated sentences in Hinglish when the question uses it."""
    if not re.search(r"\b(?:kitna|kitni|kitne|sabse|kaunsa|kaunsi|kaunse|kis|samjhao|kyu|kyun|batao)\b|[\u0900-\u097f]",
                     question, re.IGNORECASE):
        return answer
    total = re.fullmatch(r"(.+?) sum is (.+)\.", answer)
    if total:
        return f"{total[1]} ka total {total[2]} hai."
    ranking = re.fullmatch(r"(.+?) has the (highest|lowest) observed (sum|mean|median|min|max) of (.+?) at (.+)\.", answer)
    if ranking:
        direction = "sabse upar" if ranking[2] == "highest" else "sabse neeche"
        return f"{ranking[4]} ke hisaab se {ranking[1]} {direction} hai. {ranking[3]} {ranking[5]} hai."
    return answer
