# 🎙 Fofoqueiro Profissional

Sistema de processamento automático de áudio com **transcrição offline** e **análise por LLM local**.

---

## 🏗️ Arquitetura do Projeto

```
fofoqueiro_profissional/
├── main.py            # Script principal com toda a lógica
├── microfone.py       # Módulo de captura de áudio em tempo real
├── requirements.txt   # Dependências do projeto
├── .env.example       # Modelo de configuração de ambiente
└── README.md          # Esta documentação
```

### Responsabilidades por Função

| Função / Classe | Responsabilidade |
|---|---|
| `carregar_modelo_whisper()` | Carrega o modelo Whisper na memória |
| `transcrever_audio()` | Converte áudio em texto via Whisper (offline) |
| `criar_cliente_llm()` | Cria e valida a conexão com o servidor LLM local |
| `gerar_resumo()` | Solicita ao LLM um resumo em prosa do conteúdo |
| `extrair_pontos_chave()` | Solicita ao LLM os pontos mais importantes em tópicos |
| `salvar_resultados()` | Persiste todos os resultados em arquivo `.md` |
| `processar_audio()` | **Orquestrador** — executa o fluxo completo na ordem certa |
| `transcrever_microfone()` | **Orquestrador** — modo microfone em tempo real |
| `CapturadorMicrofone` *(microfone.py)* | Captura áudio do mic e detecta silêncio por RMS |

---

## ⚙️ Pré-requisitos

### 1. Python 3.9+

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

### 3. PortAudio (obrigatório para o modo microfone)

A biblioteca `sounddevice` depende do PortAudio. No **Windows**, ele é instalado automaticamente junto com o `sounddevice` via pip, sem ação adicional.

### 4. LM Studio (servidor LLM local)

1. Baixe em: **https://lmstudio.ai/**
2. Instale e abra o LM Studio
3. Vá em **"Search"** e baixe um modelo (ex: `Mistral 7B Instruct`, `Llama 3 8B Instruct`)
4. Vá em **"Local Server"** (ícone `<->` na barra lateral)
5. Selecione o modelo baixado e clique em **"Start Server"**
6. O servidor estará disponível em `http://localhost:1234/v1`

> ⚠️ **Atenção**: O LM Studio **deve estar rodando** antes de executar o script.

---

## 📦 Instalação das Dependências

```powershell
# 1. Clone ou navegue até o diretório do projeto
cd fofoqueiro_profissional

# 2. (Recomendado) Crie um ambiente virtual
python -m venv .venv
.venv\Scripts\Activate.ps1   # PowerShell
# ou
.venv\Scripts\activate.bat   # CMD

# 3. Instale as dependências
pip install -r requirements.txt
```

> 💡 **Dica**: O Whisper baixará automaticamente o modelo escolhido na primeira execução (ex: ~1.5 GB para `medium`).

---

## 🔧 Configuração

Copie o arquivo de exemplo e ajuste conforme necessário:

```powershell
copy .env.example .env
```

Edite o `.env`:

```env
LLM_BASE_URL=http://localhost:1234/v1
LLM_API_KEY=local-model
LLM_MODEL_NAME=local-model      # Coloque o nome exato do modelo carregado no LM Studio
WHISPER_MODEL_SIZE=medium       # tiny | base | small | medium | large | large-v3
WHISPER_LANGUAGE=pt             # pt | en | es | ... | deixe vazio para auto-detecção
```

#### Guia de tamanhos do Whisper

| Tamanho | RAM aprox. | Velocidade | Quando usar |
|---|---|---|---|
| `tiny` | ~400 MB | Muito rápido | Testes rápidos, áudio curto e simples |
| `base` | ~500 MB | Rápido | Áudios simples, máquinas com pouca memória |
| `small` | ~1 GB | Moderado | Uso geral, bom equilíbrio custo/qualidade |
| `medium` | ~3 GB | Moderado | **Recomendado** — alta qualidade para a maioria dos casos |
| `large` | ~6 GB | Lento | Áudios longos, técnicos ou com sotaque forte |
| `large-v3` | ~6 GB | Lento | Melhor precisão disponível, ideal para transcrições críticas |

---

## 🚀 Execução

### Uso Básico

```powershell
python main.py meu_audio.mp3
```

### Com Opções Avançadas

```powershell
# Usar modelo Whisper maior para melhor precisão
python main.py reuniao.wav --whisper-model large-v3

# Forçar idioma inglês
python main.py podcast.mp3 --idioma en

# Usar servidor LLM em porta diferente
python main.py entrevista.m4a --llm-url http://localhost:11434/v1

# Ver todos os parâmetros disponíveis
python main.py --help
```

### 🎙 Modo Microfone — Transcrição em Tempo Real

```powershell
# Gravar pelo microfone com configurações padrão
python main.py --mic

# Gravar com modelo Whisper mais leve (mais rápido)
python main.py --mic --whisper-model small

# Forçar idioma
python main.py --mic --idioma pt
```

**Fluxo do modo microfone:**
1. O script detecta o microfone padrão e inicia a gravação
2. Um indicador animado mostra o status em tempo real
3. **5 segundos de silêncio** encerram automaticamente a gravação
4. O áudio é transcrito com Whisper (offline)
5. O script pergunta se deseja gerar **Resumo e Pontos-chave** com o LLM
6. O resultado é salvo em `transcricao/microfone/<timestamp>_microfone.md`
7. O script pergunta se deseja **transcrever um novo áudio**

### Formatos de Áudio Suportados

`mp3`, `wav`, `m4a`, `ogg`, `flac`, `webm`, `mkv`, `mp4` (extrai o áudio)

---

## 📄 Saída

O script exibe os resultados no terminal e salva automaticamente um arquivo Markdown
dentro de `transcricao/<nome_do_audio>/` na raiz do projeto:

```
fofoqueiro_profissional/
├── main.py
├── meu_audio.ogg            ← entrada (pode estar em qualquer lugar)
└── transcricao/
    ├── meu_audio/
    │   └── meu_audio_analise.md      ← modo arquivo
    └── microfone/
        ├── 20260701_175900.wav       ← áudio gravado pelo microfone
        └── 20260701_175900_microfone.md  ← resultado do modo microfone
```

O arquivo Markdown contém:
1. **Metadados** (nome do arquivo, data/hora de geração)
2. **Transcrição completa**
3. **Resumo** em texto corrido
4. **Pontos-chave** numerados e estruturados

---

## 🔍 Solução de Problemas

| Erro | Causa | Solução |
|---|---|---|
| `Não foi possível conectar ao servidor LLM` | LM Studio não está rodando | Inicie o servidor no LM Studio |
| `FileNotFoundError` para o áudio | Caminho incorreto | Verifique o caminho do arquivo |
| `ffmpeg not found` | ffmpeg não instalado | Instale o ffmpeg (ver pré-requisitos) |
| `CUDA out of memory` | GPU sem memória suficiente | Use um modelo Whisper menor (ex: `small`) |
| `Transcrição vazia` | Áudio sem fala | Verifique se o arquivo contém voz |
| `sounddevice não instalado` | Dep. do modo mic ausente | Execute `pip install sounddevice scipy` |
| `Não foi possível iniciar o microfone` | Microfone sem permissão ou desconectado | Verifique permissões de microfone e conexão |
| Transcrição captura ruído de fundo | Limiar muito baixo | Aumente `MIC_SILENCE_THRESHOLD` no `.env` (ex: `0.03`) |
| 5s de silêncio encerra rápido demais | Limiar muito alto | Diminua `MIC_SILENCE_THRESHOLD` no `.env` (ex: `0.005`) |
