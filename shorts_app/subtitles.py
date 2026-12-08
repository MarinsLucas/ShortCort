"""Estilo das legendas e geração do arquivo .ass queimado no vídeo."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields

KARAOKE = "karaoke"   # palavra falada destacada (estilo shorts)
PHRASE = "phrase"     # frase simples

BASE_H = 1920  # tamanhos do estilo são definidos para um vídeo de 1920 px de altura

from .models import Word


@dataclass
class SubtitleStyle:
    mode: str = KARAOKE
    font: str = "Roboto"
    size: int = 100
    bold: bool = True
    uppercase: bool = True
    text_color: str = "#FFFFFF"
    highlight_color: str = "#FFE135"
    outline_color: str = "#000000"
    outline: int = 7
    shadow: int = 3
    highlight_scale: int = 112     # % de aumento da palavra destacada
    words_per_line: int = 3
    position: int = 68             # posição vertical, % a partir do topo
    language: str = "pt"           # "" = detectar
    model: str = "large-v3-turbo"

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, text: str | None) -> "SubtitleStyle":
        try:
            data = json.loads(text or "{}")
        except (TypeError, ValueError):
            data = {}
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in names})


# ---------------------------------------------------------------- utilidades
def _ass_color(hex_color: str, alpha: int = 0) -> str:
    h = hex_color.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _ass_time(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _clean(text: str, style: SubtitleStyle) -> str:
    text = text.replace("{", "(").replace("}", ")").replace("\\", "/")
    return text.upper() if style.uppercase else text


# ------------------------------------------------------------------ blocos
def chunk_words(words: list[Word], per_line: int, max_gap: float = 0.7) -> list[list[Word]]:
    """Agrupa palavras em blocos curtos, quebrando em pausas e fim de frase."""
    chunks: list[list[Word]] = []
    cur: list[Word] = []
    for w in words:
        if cur:
            prev = cur[-1]
            if (len(cur) >= per_line or w[0] - prev[1] > max_gap
                    or prev[2].rstrip()[-1:] in ".?!…"):
                chunks.append(cur)
                cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks


def retime(words: list[Word], text: str, start: float, end: float) -> list[Word]:
    """Palavras para um texto editado dentro do intervalo [start, end].

    Com o mesmo número de palavras, mantém os tempos originais; senão distribui o
    intervalo proporcionalmente ao tamanho de cada palavra.
    """
    tokens = text.split()
    if not tokens:
        return []
    if len(tokens) == len(words):
        return [(s, e, t) for (s, e, _old), t in zip(words, tokens)]
    span = max(end - start, 0.05 * len(tokens))
    weights = [len(t) + 1 for t in tokens]
    total = sum(weights)
    out, t0 = [], start
    for tok, wgt in zip(tokens, weights):
        t1 = t0 + span * wgt / total
        out.append((round(t0, 3), round(t1, 3), tok))
        t0 = t1
    return out


def _normalize(words: list[Word], duration: float | None) -> list[Word]:
    """Garante tempos crescentes e dentro do trecho."""
    out: list[Word] = []
    last = 0.0
    for s, e, t in words:
        s = max(s, last)
        e = max(e, s + 0.05)
        if duration is not None:
            s, e = min(s, duration), min(e, duration)
        out.append((s, e, t))
        last = s
    return out


def build_events(words: list[Word], style: SubtitleStyle,
                 duration: float | None = None) -> list[tuple[float, float, list[str], int]]:
    """Eventos (início, fim, palavras do bloco, índice destacado ou -1)."""
    words = _normalize(words, duration)
    chunks = chunk_words(words, max(1, style.words_per_line))
    events = []
    for ci, chunk in enumerate(chunks):
        next_start = chunks[ci + 1][0][0] if ci + 1 < len(chunks) else None
        end = chunk[-1][1] + 0.25
        if next_start is not None:
            end = min(end, next_start)
        if duration is not None:
            end = min(end, duration)
        end = max(end, chunk[-1][0] + 0.15)
        texts = [_clean(w[2], style) for w in chunk]
        if style.mode == KARAOKE:
            for j, w in enumerate(chunk):
                s = chunk[0][0] if j == 0 else w[0]
                e = chunk[j + 1][0] if j + 1 < len(chunk) else end
                if e > s:
                    events.append((s, e, texts, j))
        else:
            events.append((chunk[0][0], end, texts, -1))
    return events


def _line(texts: list[str], hi: int, style: SubtitleStyle) -> str:
    if hi < 0:
        return " ".join(texts)
    sc = style.highlight_scale
    parts = []
    for j, t in enumerate(texts):
        if j == hi:
            parts.append(f"{{\\c{_ass_color(style.highlight_color)}\\fscx{sc}\\fscy{sc}}}{t}{{\\r}}")
        else:
            parts.append(t)
    return " ".join(parts)


def build_ass(events, style: SubtitleStyle, width: int, height: int) -> str:
    k = height / BASE_H
    size = max(8, round(style.size * k))
    outline = round(style.outline * k, 1)
    shadow = round(style.shadow * k, 1)
    x, y = width // 2, round(height * style.position / 100)
    margin = round(width * 0.06)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style.font},{size},{_ass_color(style.text_color)},{_ass_color(style.highlight_color)},{_ass_color(style.outline_color)},{_ass_color(style.outline_color, 0x60)},{-1 if style.bold else 0},0,0,0,100,100,0,0,1,{outline},{shadow},5,{margin},{margin},0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [
        f"Dialogue: 0,{_ass_time(s)},{_ass_time(e)},Default,,0,0,0,,{{\\an5\\pos({x},{y})}}{_line(t, hi, style)}"
        for s, e, t, hi in events
    ]
    return header + "\n".join(lines) + "\n"


SAMPLE_WORDS: list[Word] = [
    (0.0, 0.4, "Isso"), (0.4, 0.8, "é"), (0.8, 1.2, "um"), (1.2, 1.6, "exemplo"),
    (1.6, 2.0, "de"), (2.0, 2.4, "legenda"), (2.4, 2.8, "automática"), (2.8, 3.2, "aqui"),
]


def preview_ass(style: SubtitleStyle, width: int, height: int) -> str:
    """Um único quadro de exemplo (2ª palavra destacada), visível por 10 s."""
    events = build_events(SAMPLE_WORDS, style)
    first = [ev for ev in events if ev[2] == events[0][2]]
    pick = first[min(1, len(first) - 1)]
    return build_ass([(0.0, 10.0, pick[2], pick[3])], style, width, height)
