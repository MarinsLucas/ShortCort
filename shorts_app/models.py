"""Pins da timeline e utilitários de tempo."""
from __future__ import annotations

from dataclasses import dataclass, field

IN = "in"
OUT = "out"

FIT = "fit"     # encaixar: vídeo inteiro, menor
FILL = "fill"   # preencher: zoom no centro
MODE_NAMES = {FIT: "Encaixar", FILL: "Preencher"}


Word = tuple[float, float, str]  # início, fim (s), texto


@dataclass
class Transcript:
    """Legenda de um corte. Tempos das palavras em segundos do vídeo original."""
    start: float                  # trecho que foi transcrito
    end: float
    words: list[Word] = field(default_factory=list)
    edited: bool = False

    def covers(self, start: float, end: float) -> bool:
        return self.start <= start + 0.05 and self.end >= end - 0.05

    def words_for(self, start: float, end: float) -> list[Word]:
        """Palavras do trecho [start, end] com tempos relativos ao início do corte."""
        out = []
        for s, e, t in self.words:
            if start - 0.05 <= s < end:
                out.append((max(0.0, s - start), min(e, end) - start, t))
        return out


@dataclass(eq=False)
class Pin:
    time: float  # segundos
    kind: str    # IN ou OUT
    mode: str = FIT  # formato do corte (usado no pin de início)
    transcript: Transcript | None = None  # legenda do corte (usado no pin de início)


def pair_pins(pins: list[Pin]) -> tuple[list[tuple[Pin, Pin]], list[Pin]]:
    """Pareia cada início com o próximo fim.

    Retorna (segmentos, órfãos). Dois inícios seguidos: vale o mais recente.
    Fim sem início antes: órfão. Trechos de duração zero são descartados.
    """
    segments: list[tuple[Pin, Pin]] = []
    orphans: list[Pin] = []
    open_in: Pin | None = None
    for p in sorted(pins, key=lambda p: (p.time, p.kind != IN)):
        if p.kind == IN:
            if open_in is not None:
                orphans.append(open_in)
            open_in = p
        elif open_in is None:
            orphans.append(p)
        else:
            if p.time > open_in.time:
                segments.append((open_in, p))
            else:
                orphans.extend((open_in, p))
            open_in = None
    if open_in is not None:
        orphans.append(open_in)
    return segments, orphans


def format_time(seconds: float, decimals: int = 1) -> str:
    seconds = max(0.0, seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    width = 3 + decimals if decimals else 2
    s_txt = f"{s:0{width}.{decimals}f}"
    if h >= 1:
        return f"{int(h)}:{int(m):02d}:{s_txt}"
    return f"{int(m):02d}:{s_txt}"
