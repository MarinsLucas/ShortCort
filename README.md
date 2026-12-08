# Cortes Verticais

Programa para Linux que corta trechos de um vídeo horizontal e os transforma em
vídeos verticais (shorts/reels), com legendas automáticas opcionais.

Marque pins de início e fim na timeline, escolha o enquadramento de cada corte
(encaixar ou preencher; botão direito no corte para trocar) e renderize todos os
cortes de uma vez. As legendas automáticas podem ser revisadas e editadas por
corte (botão direito → *Editar legenda…*). Detalhes em
[PROJETO.md](PROJETO.md).

## Requisitos

- Linux com Python 3.10+
- `ffmpeg` e `ffprobe` (`sudo apt install ffmpeg`)
- Opcional: placa NVIDIA, para a transcrição das legendas rodar na GPU

## Instalação

```bash
git clone <url-do-repositório> cortes-verticais
cd cortes-verticais
python3 -m venv .venv          # sem o pacote python3-venv: python3 -m venv --without-pip .venv
.venv/bin/pip install -r requirements.txt
                               # sem pip no venv: pip --python .venv/bin/python install -r requirements.txt
```

O modelo de transcrição (~1,6 GB) é baixado automaticamente no primeiro uso das
legendas.

## Uso

```bash
./run.sh                 # ou: ./run.sh video.mp4
```

| Tecla         | Ação                         |
|---------------|------------------------------|
| `Espaço`      | Play / pausa                 |
| `I` / `O`     | Pin de início / fim          |
| `Delete`      | Remove o pin selecionado     |
| `Backspace`   | Remove o último pin criado   |
| `←` / `→`     | ±1 s (`Shift`: ±5 s)         |
| `,` / `.`     | ±1 quadro                    |
