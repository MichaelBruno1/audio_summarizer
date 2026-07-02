# 🎙 Fofoqueiro Profissional

Sistema de processamento automático de áudio com **transcrição offline** (Whisper) e **análise por LLM local** — disponível como **interface gráfica desktop** e como **ferramenta de linha de comando**.

---

## ✨ Funcionalidades

- 🎙 **Gravação via microfone** com encerramento automático por silêncio
- 📂 **Processamento de arquivos de áudio** existentes (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.opus`, `.flac`, `.aac`, `.webm`, `.mp4` e mais)
- 📝 **Transcrição 100% offline** via [OpenAI Whisper](https://github.com/openai/whisper)
- 🤖 **Resumo e pontos-chave** gerados por LLM local (LM Studio, Ollama, etc.)
- 🌐 **Tradução automática** para português quando o áudio não estiver em PT
- 💾 **Salvamento automático** em Markdown com nome gerado pelo tema do conteúdo
- 🖥️ **Interface gráfica** moderna (CustomTkinter) com log em tempo real
- ⚙️ **Configurações editáveis** pela própria interface (sem editar `.env` manualmente)

---

## 🏗️ Arquitetura do Projeto

```
fofoqueiro_profissional/
│
├── gui_main.py              # Entrypoint da interface gráfica
├── main.py                  # Entrypoint da linha de comando (CLI)
├── microfone.py             # Captura de áudio em tempo real
│
├── ui/
│   └── main_window.py       # Janela CustomTkinter (apresentação pura)
│
├── controllers/
│   └── app_controller.py    # Máquina de estados + orquestração de serviços
│
├── services/
│   ├── recorder.py          # Wrapper do CapturadorMicrofone com timer
│   ├── transcription.py     # Cache + wrapper do Whisper
│   └── summarizer.py        # Resumo, pontos-chave, salvamento e renomeação
│
├── config/
│   └── env_manager.py       # Leitura/escrita do .env preservando comentários
│
├── prompts/
│   ├── resumo.md            # Prompt de geração de resumo
│   ├── pontos_chave.md      # Prompt de extração de pontos-chave
│   ├── nome_arquivo.md      # Prompt de geração de nome snake_case
│   └── traducao.md          # Prompt de tradução para português
│
├── requirements.txt
├── .env.example             # Modelo de configuração
└── README.md
```

### Estados da aplicação (GUI)

```
IDLE → RECORDING → STOPPING → TRANSCRIBING → GENERATING_SUMMARY → FINISHED
                                                                 ↘ ERROR
```

---

## ⚙️ Pré-requisitos

### 1. Python 3.11+

```powershell
python --version
```

### 2. ffmpeg (obrigatório para o Whisper)

O Whisper depende do `ffmpeg` para decodificar arquivos de áudio.

**Windows (via Chocolatey ou Scoop):**
```powershell
# Chocolatey
choco install ffmpeg

# Scoop
scoop install ffmpeg
```

Após instalar, verifique:
```powershell
ffmpeg -version
```

### 3. PortAudio (modo microfone)

No **Windows**, é instalado automaticamente com o `sounddevice` via pip — nenhuma ação adicional é necessária.

### 4. LM Studio (servidor LLM local)

1. Baixe em **https://lmstudio.ai/**
2. Instale e abra o LM Studio
3. Em **"Search"**, baixe um modelo (ex: `Qwen3 14B`, `Mistral 7B Instruct`, `Llama 3 8B Instruct`)
4. Em **"Local Server"** (ícone `<->` na barra lateral), selecione o modelo e clique em **"Start Server"**
5. O servidor estará disponível em `http://localhost:1234/v1`

> ⚠️ **Atenção**: O LM Studio **deve estar rodando** antes de usar a função de resumo.

---

## 📦 Instalação

```powershell
# 1. Clone ou acesse o diretório do projeto
cd fofoqueiro_profissional

# 2. Crie um ambiente virtual (recomendado)
python -m venv .venv
.venv\Scripts\Activate.ps1   # PowerShell
# ou
.venv\Scripts\activate.bat   # CMD

# 3. Instale as dependências
pip install -r requirements.txt
```

> 💡 O Whisper baixa o modelo automaticamente na primeira execução (ex: ~1.5 GB para `medium`, ~3 GB para `large-v3`).

---

## 🔧 Configuração

Copie o arquivo de exemplo e ajuste conforme necessário:

```powershell
copy .env.example .env
```

Edite o `.env` — ou use a seção **⚙ Configurações** na interface gráfica:

```env
LLM_BASE_URL=http://localhost:1234/v1
LLM_API_KEY=local-model
LLM_MODEL_NAME=qwen/qwen3-14b     # Nome exato do modelo carregado no LM Studio
WHISPER_MODEL_SIZE=large-v3       # tiny | base | small | medium | large | large-v3
WHISPER_LANGUAGE=pt               # pt | en | es | ... | vazio = detecção automática

# Modo microfone
MIC_SAMPLE_RATE=16000
MIC_CHANNELS=1
MIC_SILENCE_SEC=5
MIC_SILENCE_THRESHOLD=0.01
```

### Guia de tamanhos do Whisper

| Tamanho | RAM aprox. | Velocidade | Quando usar |
|---|---|---|---|
| `tiny` | ~400 MB | Muito rápido | Testes rápidos, áudio curto e simples |
| `base` | ~500 MB | Rápido | Áudios simples, máquinas com pouca memória |
| `small` | ~1 GB | Moderado | Uso geral, bom equilíbrio custo/qualidade |
| `medium` | ~3 GB | Moderado | **Recomendado** para a maioria dos casos |
| `large` | ~6 GB | Lento | Áudios longos, técnicos ou com sotaque forte |
| `large-v3` | ~6 GB | Lento | Melhor precisão disponível |

---

## 🚀 Execução

### Interface Gráfica (recomendado)

```powershell
python gui_main.py
```

A interface possui três modos de uso em uma única janela:

| Modo | Como usar |
|---|---|
| **Gravar pelo microfone** | Clique em **▶ Iniciar Gravação**, fale, clique em **⏹ Parar** ou aguarde o silêncio automático. Depois clique em **🤖 Gerar Resumo**. |
| **Processar arquivo de áudio** | Clique em **📂 Selecionar** (ou cole o caminho), depois em **⚙ Transcrever e Resumir Arquivo**. |
| **Abrir resultados** | Clique em **📁 Abrir Pasta de Resumos** para abrir o Explorer na pasta de saída. |

### Linha de Comando (CLI)

```powershell
# Processar um arquivo de áudio
python main.py meu_audio.mp3

# Com opções avançadas
python main.py reuniao.wav --whisper-model large-v3
python main.py podcast.mp3 --idioma en
python main.py entrevista.m4a --llm-url http://localhost:11434/v1

# Modo microfone interativo no terminal
python main.py --mic
python main.py --mic --whisper-model small

# Ver todos os parâmetros
python main.py --help
```

### Formatos de áudio suportados

`mp3` · `wav` · `m4a` · `ogg` · `oga` · `opus` · `flac` · `aac` · `wma` · `aiff` · `webm` · `mp4` · `mkv` · `mov` · `avi`

---

## 📄 Saída

Os resultados são salvos automaticamente em Markdown dentro de `transcricao/`:

```
transcricao/
├── microfone/
│   ├── reuniao_equipe.md          ← gravação via mic (nome gerado pelo tema)
│   └── apresentacao_produto.md
└── meu_audio/
    └── meu_audio_analise.md       ← arquivo processado via CLI
```

Cada arquivo Markdown contém:
1. **Metadados** — arquivo original, data/hora, ferramenta
2. **Transcrição completa**
3. **Resumo** em texto corrido
4. **Pontos-chave** numerados e estruturados

---

## 🔍 Solução de Problemas

| Erro | Causa | Solução |
|---|---|---|
| `Não foi possível conectar ao servidor LLM` | LM Studio não está rodando | Inicie o servidor no LM Studio |
| `FileNotFoundError` para o áudio | Caminho incorreto | Verifique o caminho do arquivo |
| `Formato não suportado` | Extensão inválida | Use um dos formatos listados acima |
| `ffmpeg not found` | ffmpeg não instalado | Instale o ffmpeg (ver pré-requisitos) |
| `CUDA out of memory` | GPU sem memória suficiente | Use um modelo Whisper menor (`small` ou `medium`) |
| `Transcrição vazia` | Áudio sem fala inteligível | Verifique se o arquivo contém voz |
| `sounddevice não instalado` | Dependência do modo microfone ausente | Execute `pip install sounddevice scipy` |
| `Não foi possível iniciar o microfone` | Microfone sem permissão ou desconectado | Verifique permissões e conexão do microfone |
| Transcrição captura ruído de fundo | Limiar de silêncio muito baixo | Aumente `MIC_SILENCE_THRESHOLD` no `.env` (ex: `0.03`) |
| 5s de silêncio encerra rápido demais | Limiar muito alto | Diminua `MIC_SILENCE_THRESHOLD` no `.env` (ex: `0.005`) |
| Interface congela | Operação pesada bloqueando a UI | Não deve ocorrer — relate como bug |
