# Cortes Verticais

Programa para Linux que transforma trechos de um vídeo horizontal em vídeos
verticais (shorts/reels/tiktok). Você abre um vídeo, marca na timeline onde
cada corte começa e termina, escolhe o enquadramento e renderiza tudo de uma
vez para uma pasta.

## Objetivo

- Interface **limpa e simples**: uma janela com preview, timeline e um painel de saída.
- Marcação rápida pelo teclado, sem menus escondidos.
- Todo o processamento de vídeo é feito pelo **ffmpeg**.

## Fluxo de uso

1. **Abrir** um vídeo (botão, `Ctrl+O` ou arrastar o arquivo para a janela).
2. Assistir e navegar no preview / timeline.
3. Marcar **pins de início** (`I`) e **pins de fim** (`O`) na posição atual.
4. Cada corte tem o seu **formato**:
   - **Encaixar** (azul na timeline): o vídeo inteiro aparece, menor,
     centralizado; o espaço restante é preenchido com preto ou com o próprio
     vídeo desfocado.
   - **Preencher** (laranja na timeline): zoom no centro do vídeo ocupando a
     tela toda (as laterais são cortadas). O preview escurece a área que será
     cortada quando o cursor está num corte desse formato.

   O seletor **Novos cortes** do painel define o formato com que cada novo
   corte nasce. Para trocar um corte já marcado: **botão direito** nele na
   timeline → *Trocar para Preencher/Encaixar*. O formato fica guardado no pin
   de início do corte.
5. Opcional: ligar **Legendas automáticas** e ajustar o estilo em **Estilo…**.
6. Escolher **onde salvar** e o **nome da pasta**.
7. **Renderizar**: cada par início → fim vira um arquivo
   `<nome-da-pasta>/<nome-da-pasta>_01.mp4`, `_02.mp4`, …

## Regras dos pins

- Os pins são ordenados por tempo e cada **início** é pareado com o **próximo fim**.
- Dois inícios seguidos: vale o mais recente; o anterior fica "sem par".
- Um fim sem início antes dele fica "sem par".
- Pins sem par aparecem esmaecidos na timeline e são ignorados na renderização.

## Legendas automáticas

1. Cada trecho é transcrito localmente pelo **Whisper** (`faster-whisper`, na GPU
   NVIDIA quando disponível, senão na CPU), com o tempo de cada palavra. O filtro
   de voz (VAD) fica ligado para evitar que o Whisper "invente" frases em
   trechos sem fala.
2. As palavras são agrupadas em blocos curtos (quebrando em pausas e fim de
   frase) e viram um arquivo de legenda `.ass`.
3. O ffmpeg queima a legenda no vídeo com o filtro `ass` (libass).

A transcrição roda em um processo separado (`transcribe_worker.py`), para a
janela não travar e para isolar o uso da GPU.

### Editar o texto (botão direito no corte → "Editar legenda…")

- Abre uma janela **não modal**: o player, a timeline e os atalhos continuam
  funcionando enquanto ela está aberta.
- Se o corte ainda não foi transcrito, a IA transcreve só aquele trecho na hora.
- O texto aparece em linhas (uma por frase) com o tempo de cada uma. Clicar numa
  linha leva o vídeo até ela; a linha que está tocando fica destacada, e o texto
  dela aparece sobre o preview.
- Ao editar uma linha, ela mantém o início e o fim originais: com o mesmo
  número de palavras, os tempos de cada palavra são mantidos; senão, as palavras
  são distribuídas no intervalo pelo tamanho de cada uma.
- Também dá para adicionar uma linha na posição atual do vídeo (para falas que
  a IA perdeu), remover linhas e transcrever de novo.
- A transcrição (editada ou não) fica guardada no pin de início do corte e é
  reaproveitada na renderização. Se o corte for encurtado, ela continua valendo;
  se for aumentado, o trecho é transcrito de novo (perdendo as edições).

### Estilo (janela "Estilo…")

Com **prévia real**, renderizada pelo próprio ffmpeg/libass sobre o quadro atual
do vídeo, então o que aparece na prévia é o que sai no vídeo.

- **Estilo**: *Palavra destacada* (padrão, estilo shorts: a palavra falada
  muda de cor e aumenta) ou *Frase simples*.
- Fonte, tamanho, negrito, MAIÚSCULAS.
- Cor do texto, cor e aumento do destaque, cor e espessura do contorno, sombra.
- Palavras por vez e posição vertical.
- Transcrição: idioma (ou detecção automática) e modelo
  (`large-v3-turbo` recomendado; `large-v3`, `medium`, `small`).

O estilo fica salvo entre sessões. Os tamanhos são definidos para 1920 px de
altura e escalam com a resolução escolhida.

## Interface

```
┌──────────────────────────────────────────────────────────────┐
│ [Abrir vídeo]  nome_do_arquivo.mp4                            │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│                        PREVIEW                               │
│                                                              │
├──────────────────────────────────────────────────────────────┤
│ ▶  01:23.4 / 12:00.0       [Início I] [Fim O] [Remover]  3 cortes │
│ ┌──────────────────────────────────────────────────────────┐ │
│ │ 0:00    0:10    0:20    0:30   (régua)                    │ │
│ │   ▶████████◀       ▶██████◀        (pins e trechos)       │ │
│ └──────────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────────┤
│ Novos cortes [Encaixar|Preencher] Fundo [Desfocado] [1080×1920]│
│ [✓] Legendas automáticas [Estilo…]                           │
│ Salvar em [~/Vídeos      ][…]  Nome da pasta [meu_video_cortes]│
│                                         [Renderizar 3 cortes] │
└──────────────────────────────────────────────────────────────┘
```

### Atalhos

| Tecla              | Ação                                  |
|--------------------|---------------------------------------|
| `Espaço`           | Play / pausa                          |
| `I`                | Pin de início na posição atual        |
| `O`                | Pin de fim na posição atual           |
| `Delete`           | Remove o pin selecionado              |
| `Backspace`        | Remove o último pin criado            |
| `←` / `→`          | Volta / avança 1 s                    |
| `Shift + ←/→`      | Volta / avança 5 s                    |
| `,` / `.`          | Volta / avança 1 quadro               |
| `Ctrl+O`           | Abrir vídeo                           |

### Timeline (mouse)

- Clique ou arraste no fundo: move o cursor de reprodução.
- Arrastar um pin: muda o tempo dele (o preview acompanha).
- Botão direito num corte: menu com *Trocar para Preencher/Encaixar*,
  *Editar legenda…* e *Remover pin* (se o clique for em cima de um pin).
- Roda do mouse: zoom em volta do ponteiro. `Shift` + roda: desloca.
- Barra de rolagem abaixo da timeline (ou arrastar com o botão do meio): desloca
  a timeline quando há zoom.
- A forma de onda do áudio aparece ao fundo da timeline (extraída pelo ffmpeg em
  segundo plano ao abrir o vídeo).

## Tecnologia

- **Python 3** + **PySide6** (Qt 6): interface e player de preview
  (`QMediaPlayer`, que no Qt 6 usa ffmpeg internamente).
- **numpy**: cálculo dos picos da forma de onda.
- **faster-whisper** (+ `nvidia-cublas-cu12`, `nvidia-cudnn-cu12` para a GPU):
  transcrição. O modelo é baixado no primeiro uso para `~/.cache/huggingface`.
- **ffmpeg / ffprobe** do sistema: leitura das informações do vídeo e renderização.
- Renderização em processo separado (`QProcess`), com barra de progresso lida de
  `ffmpeg -progress` e botão de cancelar.

### Comandos do ffmpeg (exemplo 1080×1920)

Corte: `-ss <início> -i entrada -t <duração>` (com recodificação, o corte é
preciso no quadro).

- Preencher:
  `scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920`
- Encaixar, fundo preto:
  `scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black`
- Encaixar, fundo desfocado: o vídeo é dividido em dois; uma cópia é ampliada,
  cortada e desfocada como fundo, e a outra é reduzida e sobreposta no centro.

Codificação: H.264 (`libx264`, CRF 20, `yuv420p`), áudio AAC 192k,
`+faststart`.

## Estrutura

```
shorts/
├── PROJETO.md          este documento
├── run.sh / run.bat    inicia o programa a partir do código (Linux / Windows)
├── requirements.txt    dependências (CUDA só no Linux, via marcadores de sistema)
├── cortes.py           ponto de entrada do executável (interface, worker, autoteste)
├── cortes.spec         empacotamento com PyInstaller
├── THIRD_PARTY_NOTICES.md  licenças de terceiros (ffmpeg, Qt, Roboto…)
├── .github/workflows/windows.yml  build automático do pacote do Windows
└── shorts_app/
    ├── __main__.py     inicia a interface
    ├── sysdeps.py      diferenças Linux/Windows e código/empacotado
    ├── selftest.py     autoteste (usado no build do Windows)
    ├── assets/         fonte Roboto (incluída para as legendas) e licença
    ├── main_window.py  janela principal, atalhos, ligação entre as partes
    ├── video_view.py   preview do vídeo + máscara do modo Preencher
    ├── timeline.py     widget da timeline (régua, onda, pins, trechos, zoom)
    ├── waveform.py     extração da forma de onda do áudio (ffmpeg + numpy)
    ├── subtitles.py    estilo das legendas, blocos de palavras, geração do .ass
    ├── subtitle_dialog.py  janela de estilo com prévia real
    ├── subtitle_editor.py  janela de edição do texto da legenda de um corte
    ├── transcriber.py  roda o worker de transcrição e repassa o progresso
    ├── transcribe_worker.py  processo separado com o faster-whisper
    ├── models.py       pins, pareamento, formatação de tempo
    ├── render.py       ffprobe, montagem dos comandos e fila de renderização
    └── style.py        tema escuro
```

## Instalação

```bash
sudo apt install ffmpeg            # se ainda não tiver
python3 -m venv --without-pip .venv
pip --python .venv/bin/python install -r requirements.txt
./run.sh
```

## Windows

A branch `windows` deixa o programa funcionando também no Windows, **somente
com CPU** (a GPU continua só no Linux):

- `sysdeps.py` concentra as diferenças: ffmpeg/ffprobe da pasta `bin/` do
  pacote (senão do PATH), sem janelas de console piscando
  (`CREATE_NO_WINDOW`), CUDA/`LD_LIBRARY_PATH` só no Linux, e o worker de
  transcrição como o próprio executável (`--transcribe-worker`) quando
  empacotado.
- A fonte Roboto vai junto do programa e é passada ao libass (`fontsdir`), para
  as legendas saírem iguais em qualquer sistema.
- Pasta padrão de saída: a pasta de vídeos do sistema (`Vídeos`/`Videos`).
- `CORTES_FORCE_CPU=1` força a CPU também no Linux (para testes).
- Empacotamento: PyInstaller (`cortes.spec`) gera uma pasta com
  `CortesVerticais.exe`, ffmpeg e dependências. O build roda no GitHub
  Actions (`windows.yml`), que também executa
  `CortesVerticais.exe --self-test LOG --with-model`: renderiza um vídeo com
  legenda, abre a janela e transcreve com o modelo `tiny` na CPU.

## Próximos passos (ideias)

- Salvar e carregar os pins de um projeto (JSON ao lado do vídeo).
- Deslocar o enquadramento no modo Preencher (quando o foco não está no centro).
- Preview do resultado vertical antes de renderizar.
- Escolha de qualidade (CRF/preset) e de outras resoluções.
- Desfazer (`Ctrl+Z`) para operações nos pins.
- Mais estilos de legenda: caixa de fundo atrás da palavra, animação de entrada.
