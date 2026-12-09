# Cortes Verticais

Programa para Linux que corta trechos de um vídeo horizontal e os transforma em
vídeos verticais (shorts/reels), com legendas automáticas opcionais.

Marque pins de início e fim na timeline, escolha o enquadramento de cada corte
(encaixar ou preencher; botão direito no corte para trocar) e renderize todos os
cortes de uma vez. As legendas automáticas podem ser revisadas e editadas por
corte (botão direito → *Editar legenda…*). Detalhes em
[PROJETO.md](PROJETO.md).

## Windows (pronto para usar)

Baixe o `CortesVerticais-windows.zip` (gerado automaticamente pelo GitHub
Actions: aba **Actions → Build Windows → Artifacts**), extraia e abra
`CortesVerticais.exe`. Não precisa instalar Python nem ffmpeg.

- No Windows as legendas são transcritas **na CPU** (mais lento que na GPU).
  Para acelerar, escolha um modelo menor em *Estilo… → Modelo* (`small` ou
  `medium`).
- Na primeira execução o Windows pode mostrar "O Windows protegeu o
  computador" (o executável não é assinado): clique em *Mais informações →
  Executar assim mesmo*.

## Linux (a partir do código)

### Requisitos

- Linux com Python 3.10+
- `ffmpeg` e `ffprobe` (`sudo apt install ffmpeg`)
- Opcional: placa NVIDIA, para a transcrição das legendas rodar na GPU

### Instalação

```bash
git clone <url-do-repositório> cortes-verticais
cd cortes-verticais
python3 -m venv .venv          # sem o pacote python3-venv: python3 -m venv --without-pip .venv
.venv/bin/pip install -r requirements.txt
                               # sem pip no venv: pip --python .venv/bin/python install -r requirements.txt
```

O modelo de transcrição (~1,6 GB) é baixado automaticamente no primeiro uso das
legendas.

### Gerar o pacote do Windows

O workflow `.github/workflows/windows.yml` roda num Windows do GitHub a cada push
na branch `windows` (ou manualmente em *Actions → Build Windows → Run workflow*):
instala as dependências, baixa o ffmpeg, empacota com PyInstaller
(`cortes.spec`), roda o autoteste do executável e publica o `.zip`.

Para rodar do código no Windows: `python -m venv .venv`,
`.venv\Scripts\pip install -r requirements.txt`, ffmpeg no PATH (ou em `bin\`) e
`run.bat`.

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
