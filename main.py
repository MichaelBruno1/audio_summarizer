"""
=============================================================================
Fofoqueiro Profissional
=============================================================================
Sistema de processamento automático de áudio que:
  1. Transcreve arquivos de áudio para texto (Whisper, 100% offline)
  2. Gera um resumo do conteúdo transcrito (LLM local via openai-compat)
  3. Extrai e apresenta os pontos-chave de forma estruturada (LLM local)

Autor  : Engenheiro Sênior Python/IA
Versão : 1.0.0
=============================================================================
"""

from __future__ import annotations

import argparse
import os
import sys
import textwrap
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Dependências de terceiros
# ---------------------------------------------------------------------------
try:
    import whisper
except ImportError:
    print("[ERRO] A biblioteca 'openai-whisper' não está instalada.\n"
          "       Execute: pip install openai-whisper")
    sys.exit(1)

try:
    from openai import OpenAI, APIConnectionError
except ImportError:
    print("[ERRO] A biblioteca 'openai' não está instalada.\n"
          "       Execute: pip install openai")
    sys.exit(1)

try:
    from dotenv import load_dotenv
except ImportError:
    print("[AVISO] 'python-dotenv' não encontrado. Variáveis de ambiente serão lidas"
          " diretamente do sistema operacional.")
    load_dotenv = lambda: None  # noqa: E731

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.rule import Rule
    from rich.text import Text
    from rich import print as rprint
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False
    rprint = print  # fallback


# =============================================================================
# Configuração
# =============================================================================

load_dotenv()

# Lê configurações do .env ou do ambiente, com valores padrão sensatos
LLM_BASE_URL    = os.getenv("LLM_BASE_URL",    "http://localhost:1234/v1")
LLM_API_KEY     = os.getenv("LLM_API_KEY",     "local-model")
LLM_MODEL_NAME  = os.getenv("LLM_MODEL_NAME",  "local-model")
WHISPER_MODEL   = os.getenv("WHISPER_MODEL_SIZE", "medium")
WHISPER_LANG    = os.getenv("WHISPER_LANGUAGE", "pt") or None  # None = detecção automática

# Configurações do modo microfone
MIC_SAMPLE_RATE      = int(os.getenv("MIC_SAMPLE_RATE",       "16000"))
MIC_CHANNELS         = int(os.getenv("MIC_CHANNELS",          "1"))
MIC_SILENCE_SEC      = float(os.getenv("MIC_SILENCE_SEC",     "5"))
MIC_SILENCE_THRESHOLD = float(os.getenv("MIC_SILENCE_THRESHOLD", "0.01"))

# Extensões de áudio/vídeo suportadas pelo ffmpeg/Whisper
EXTENSOES_SUPORTADAS: frozenset[str] = frozenset({
    ".mp3", ".wav", ".m4a", ".ogg", ".oga", ".opus",
    ".flac", ".aac", ".wma", ".aiff", ".aif",
    ".webm", ".mp4", ".mkv", ".mov", ".avi",
})

# Console rico para output formatado
console = Console() if RICH_AVAILABLE else None

# Diretório de prompts (relativo ao main.py)
_RAIZ_PROMPTS: Path = Path(__file__).parent / "prompts"


def _carregar_prompt(nome: str) -> str:
    """
    Lê um arquivo de prompt da pasta ``prompts/``.

    Parâmetros
    ----------
    nome : str
        Nome do arquivo sem extensão (ex: ``"resumo"`` lê ``prompts/resumo.md``).

    Retorna
    -------
    str
        Conteúdo do arquivo, sem espaços extras nas extremidades.

    Exceções
    --------
    FileNotFoundError
        Se o arquivo de prompt não existir em ``prompts/``.
    """
    arquivo = _RAIZ_PROMPTS / f"{nome}.md"
    if not arquivo.exists():
        raise FileNotFoundError(
            f"Prompt não encontrado: {arquivo}\n"
            f"  Certifique-se de que o arquivo 'prompts/{nome}.md' existe."
        )
    return arquivo.read_text(encoding="utf-8").strip()


# =============================================================================
# Utilitários de apresentação
# =============================================================================

def _cabecalho(titulo: str) -> None:
    """Exibe um cabeçalho formatado no terminal."""
    if RICH_AVAILABLE and console:
        console.print(Rule(f"[bold cyan]{titulo}[/]", style="cyan"))
    else:
        sep = "=" * 70
        print(f"\n{sep}\n  {titulo}\n{sep}")


def _painel(titulo: str, conteudo: str, cor: str = "green") -> None:
    """Exibe um bloco de conteúdo destacado."""
    if RICH_AVAILABLE and console:
        console.print(Panel(conteudo, title=f"[bold {cor}]{titulo}[/]",
                            border_style=cor, expand=True))
    else:
        print(f"\n--- {titulo} ---\n{conteudo}\n")


def _info(mensagem: str) -> None:
    if RICH_AVAILABLE and console:
        console.print(f"[dim]ℹ  {mensagem}[/]")
    else:
        print(f"[INFO] {mensagem}")


def _sucesso(mensagem: str) -> None:
    if RICH_AVAILABLE and console:
        console.print(f"[bold green]✔  {mensagem}[/]")
    else:
        print(f"[OK] {mensagem}")


def _erro(mensagem: str) -> None:
    if RICH_AVAILABLE and console:
        console.print(f"[bold red]✘  {mensagem}[/]")
    else:
        print(f"[ERRO] {mensagem}")


# =============================================================================
# 1. TRANSCRIÇÃO DE ÁUDIO (Whisper - 100% offline)
# =============================================================================

def carregar_modelo_whisper(tamanho: str = "medium") -> whisper.Whisper:
    """
    Carrega o modelo Whisper na memória.

    Parâmetros
    ----------
    tamanho : str
        Tamanho do modelo. Opções: tiny, base, small, medium, large, large-v2, large-v3

    Retorna
    -------
    whisper.Whisper
        Modelo Whisper pronto para uso.

    Exceções
    --------
    RuntimeError
        Caso o modelo não possa ser carregado.
    """
    _info(f"Carregando modelo Whisper '{tamanho}' (pode baixar na 1ª execução)...")
    try:
        modelo = whisper.load_model(tamanho)
        _sucesso(f"Modelo Whisper '{tamanho}' carregado com sucesso.")
        return modelo
    except Exception as exc:
        raise RuntimeError(f"Falha ao carregar o modelo Whisper: {exc}") from exc


def transcrever_audio(
    caminho_audio: str | Path,
    modelo: whisper.Whisper,
    idioma: Optional[str] = None,
) -> tuple[str, str]:
    """
    Transcreve um arquivo de áudio para texto usando o Whisper.

    Parâmetros
    ----------
    caminho_audio : str | Path
        Caminho para o arquivo de áudio. Formatos suportados:
        .mp3, .wav, .m4a, .ogg, .oga, .opus, .flac, .aac, .wma,
        .aiff, .aif, .webm, .mp4, .mkv, .mov, .avi
    modelo : whisper.Whisper
        Instância do modelo Whisper já carregado.
    idioma : str | None
        Código ISO 639-1 do idioma (ex: "pt", "en"). None = detecção automática.

    Retorna
    -------
    tuple[str, str]
        (texto_transcrito, idioma_detectado) — o idioma é o código ISO 639-1
        identificado pelo Whisper (ex: "pt", "en", "es").

    Exceções
    --------
    FileNotFoundError
        Se o arquivo de áudio não existir.
    ValueError
        Se a extensão do arquivo não for suportada.
    RuntimeError
        Se a transcrição falhar.
    """
    caminho_audio = Path(caminho_audio)

    if not caminho_audio.exists():
        raise FileNotFoundError(f"Arquivo de áudio não encontrado: {caminho_audio}")
    if not caminho_audio.is_file():
        raise ValueError(f"O caminho fornecido não é um arquivo: {caminho_audio}")

    extensao = caminho_audio.suffix.lower()
    if extensao not in EXTENSOES_SUPORTADAS:
        formatos = ", ".join(sorted(EXTENSOES_SUPORTADAS))
        raise ValueError(
            f"Formato '{extensao}' não suportado.\n"
            f"  Extensões aceitas: {formatos}"
        )

    _info(f"Iniciando transcrição de: [bold]{caminho_audio.name}[/]")
    _info("Este processo pode demorar dependendo do tamanho do áudio e do modelo escolhido.")

    try:
        opcoes = {"fp16": False}   # fp16=False garante compatibilidade com CPU
        if idioma:
            opcoes["language"] = idioma

        resultado = modelo.transcribe(str(caminho_audio), **opcoes)
        texto = resultado.get("text", "").strip()
        idioma_detectado: str = resultado.get("language") or idioma or "desconhecido"

        if not texto:
            raise RuntimeError("A transcrição retornou um texto vazio. "
                               "Verifique se o áudio contém fala inteligível.")

        _sucesso(
            f"Transcrição concluída. {len(texto.split())} palavras extraídas "
            f"(idioma detectado: {idioma_detectado})."
        )
        return texto, idioma_detectado

    except Exception as exc:
        raise RuntimeError(f"Erro durante a transcrição: {exc}") from exc


# =============================================================================
# 2. CLIENTE LLM LOCAL
# =============================================================================

def criar_cliente_llm(base_url: str = LLM_BASE_URL, api_key: str = LLM_API_KEY) -> OpenAI:
    """
    Cria e valida o cliente OpenAI apontando para o servidor LLM local.

    Parâmetros
    ----------
    base_url : str
        URL base do servidor local (ex: "http://localhost:1234/v1").
    api_key : str
        Chave de API fictícia (exigida pela lib, mas ignorada pelo servidor local).

    Retorna
    -------
    OpenAI
        Cliente configurado e com conexão validada.

    Exceções
    --------
    SystemExit
        Se o servidor local não estiver acessível.
    """
    _info(f"Conectando ao servidor LLM em: {base_url}")
    cliente = OpenAI(base_url=base_url, api_key=api_key)

    # Verifica se o servidor está respondendo antes de prosseguir
    try:
        modelos_disponiveis = cliente.models.list()
        nomes = [m.id for m in modelos_disponiveis.data]
        _sucesso(f"Servidor LLM online. Modelos disponíveis: {nomes or ['(nenhum listado)']}")
    except APIConnectionError:
        _erro(
            f"Não foi possível conectar ao servidor LLM em '{base_url}'.\n"
            "  Verifique se o LM Studio (ou servidor equivalente) está em execução\n"
            "  e com um modelo carregado na porta correta."
        )
        sys.exit(1)
    except Exception as exc:
        _erro(f"Erro inesperado ao verificar o servidor LLM: {exc}")
        sys.exit(1)

    return cliente


def _chamar_llm(
    cliente: OpenAI,
    system_prompt: str,
    user_prompt: str,
    modelo: str = LLM_MODEL_NAME,
    temperatura: float = 0.4,
    max_tokens: int = 2048,
) -> str:
    """
    Realiza uma chamada à API do LLM local e retorna o texto da resposta.

    Parâmetros
    ----------
    cliente : OpenAI
        Cliente OpenAI já configurado.
    system_prompt : str
        Instrução de sistema para o LLM.
    user_prompt : str
        Mensagem do usuário (conteúdo a processar).
    modelo : str
        Identificador do modelo no servidor local.
    temperatura : float
        Criatividade da resposta (0.0 = determinístico, 1.0 = criativo).
    max_tokens : int
        Limite de tokens na resposta.

    Retorna
    -------
    str
        Texto da resposta do LLM.

    Exceções
    --------
    RuntimeError
        Se a chamada ao LLM falhar.
    """
    try:
        resposta = cliente.chat.completions.create(
            model=modelo,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            temperature=temperatura,
            max_tokens=max_tokens,
        )
        conteudo = resposta.choices[0].message.content
        if not conteudo:
            raise RuntimeError("O LLM retornou uma resposta vazia.")
        return conteudo.strip()

    except APIConnectionError as exc:
        raise RuntimeError(
            "Conexão com o servidor LLM perdida durante a chamada. "
            "Verifique se o servidor continua ativo."
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"Erro na chamada ao LLM: {exc}") from exc


# =============================================================================
# 3. ANÁLISE DE TEXTO (Resumo + Pontos-chave + Tradução)
# =============================================================================


def traduzir_para_portugues(
    cliente: OpenAI,
    texto: str,
    idioma_origem: str,
) -> str:
    """
    Traduz um texto para o português do Brasil usando o LLM local.

    Se o idioma de origem já for português ("pt"), retorna o texto original
    sem realizar chamada ao LLM.

    Parâmetros
    ----------
    cliente : OpenAI
        Cliente LLM configurado.
    texto : str
        Texto a ser traduzido.
    idioma_origem : str
        Código ISO 639-1 do idioma detectado (ex: "en", "es", "fr").

    Retorna
    -------
    str
        Texto traduzido para o português do Brasil.
    """
    if idioma_origem.lower().startswith("pt"):
        return texto  # já está em português

    _info(f"Traduzindo de '{idioma_origem}' para português do Brasil...")

    system_prompt = _carregar_prompt("traducao")
    user_prompt = (
        f"Idioma de origem: {idioma_origem}\n\n"
        f"Texto a traduzir:\n{texto}"
    )

    traducao = _chamar_llm(
        cliente=cliente,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperatura=0.1,   # baixa temperatura = tradução mais fiel
        max_tokens=4096,
    )

    _sucesso("Tradução concluída.")
    return traducao


def gerar_resumo(cliente: OpenAI, transcricao: str) -> str:
    """
    Gera um resumo em linguagem natural do texto transcrito.

    Parâmetros
    ----------
    cliente : OpenAI
        Cliente LLM configurado.
    transcricao : str
        Texto completo transcrito do áudio.

    Retorna
    -------
    str
        Resumo gerado pelo LLM.
    """
    _info("Gerando resumo do conteúdo...")

    prompt_usuario = (
        "A seguir está a transcrição completa de um áudio. "
        "Gere um resumo detalhado e bem estruturado do conteúdo:\n\n"
        f"---TRANSCRIÇÃO---\n{transcricao}\n---FIM DA TRANSCRIÇÃO---"
    )

    resumo = _chamar_llm(
        cliente=cliente,
        system_prompt=_carregar_prompt("resumo"),
        user_prompt=prompt_usuario,
        temperatura=0.35,
        max_tokens=1024,
    )

    _sucesso("Resumo gerado com sucesso.")
    return resumo


def extrair_pontos_chave(cliente: OpenAI, transcricao: str) -> str:
    """
    Extrai os pontos mais importantes da transcrição de forma estruturada.

    Parâmetros
    ----------
    cliente : OpenAI
        Cliente LLM configurado.
    transcricao : str
        Texto completo transcrito do áudio.

    Retorna
    -------
    str
        Lista numerada de pontos-chave gerada pelo LLM.
    """
    _info("Extraindo pontos-chave do conteúdo...")

    prompt_usuario = (
        "A seguir está a transcrição completa de um áudio. "
        "Identifique e apresente os pontos mais importantes de forma detalhada e estruturada:\n\n"
        f"---TRANSCRIÇÃO---\n{transcricao}\n---FIM DA TRANSCRIÇÃO---"
    )

    pontos = _chamar_llm(
        cliente=cliente,
        system_prompt=_carregar_prompt("pontos_chave"),
        user_prompt=prompt_usuario,
        temperatura=0.3,
        max_tokens=2048,
    )

    _sucesso("Pontos-chave extraídos com sucesso.")
    return pontos


# =============================================================================
# 4. SALVAMENTO DE RESULTADOS
# =============================================================================

def salvar_resultados(
    caminho_audio: Path,
    transcricao: str,
    resumo: str,
    pontos_chave: str,
    raiz_projeto: Path | None = None,
) -> Path:
    """
    Salva os resultados em Markdown dentro de transcricao/<nome_do_audio>/.

    Estrutura gerada:
        <raiz_projeto>/
        └── transcricao/
            └── <nome_do_audio>/
                └── <nome_do_audio>_analise.md

    Parâmetros
    ----------
    caminho_audio : Path
        Caminho do arquivo de áudio original.
    transcricao : str
        Texto transcrito.
    resumo : str
        Resumo gerado.
    pontos_chave : str
        Pontos-chave estruturados.
    raiz_projeto : Path | None
        Diretório raiz do projeto. Se None, usa o diretório de trabalho atual.

    Retorna
    -------
    Path
        Caminho do arquivo Markdown criado.
    """
    raiz = (raiz_projeto or Path.cwd()).resolve()
    nome_audio = caminho_audio.stem  # ex: "reuniao" para "reuniao.mp3"

    # Cria transcricao/<nome_do_audio>/ se não existir
    pasta_saida = raiz / "transcricao" / nome_audio
    pasta_saida.mkdir(parents=True, exist_ok=True)

    arquivo_saida = pasta_saida / f"{nome_audio}_analise.md"

    from datetime import datetime
    data_hora = datetime.now().strftime("%d/%m/%Y %H:%M")

    conteudo = (
        f"# Análise de Áudio — {nome_audio}\n\n"
        f"> **Arquivo original:** `{caminho_audio.name}`  \n"
        f"> **Gerado em:** {data_hora}  \n"
        f"> **Ferramenta:** Fofoqueiro Profissional\n\n"
        f"---\n\n"
        f"## 📝 Transcrição Completa\n\n"
        f"{transcricao}\n\n"
        f"---\n\n"
        f"## 📋 Resumo\n\n"
        f"{resumo}\n\n"
        f"---\n\n"
        f"## 🔑 Pontos-Chave\n\n"
        f"{pontos_chave}\n"
    )

    arquivo_saida.write_text(conteudo, encoding="utf-8")
    _sucesso(f"Resultados salvos em: {arquivo_saida}")
    return arquivo_saida


# =============================================================================
# 5. MODO MICROFONE — TRANSCRIÇÃO EM TEMPO REAL
# =============================================================================

def _salvar_resultado_microfone(
    transcricao: str,
    resumo: Optional[str],
    pontos_chave: Optional[str],
    raiz_projeto: Path,
    timestamp: str,
) -> Path:
    """
    Salva o resultado da transcrição via microfone em arquivo Markdown.

    A estrutura gerada é:
        <raiz_projeto>/
        └── transcricao/
            └── microfone/
                └── <timestamp>_microfone.md

    Parâmetros
    ----------
    transcricao : str
        Texto transcrito do áudio capturado.
    resumo : str | None
        Resumo gerado pelo LLM, ou None se não solicitado.
    pontos_chave : str | None
        Pontos-chave gerados pelo LLM, ou None se não solicitados.
    raiz_projeto : Path
        Diretório raiz do projeto.
    timestamp : str
        String de data/hora usada no nome do arquivo (ex: "20260701_175900").

    Retorna
    -------
    Path
        Caminho do arquivo Markdown criado.
    """
    pasta_saida = raiz_projeto / "transcricao" / "microfone"
    pasta_saida.mkdir(parents=True, exist_ok=True)

    arquivo_saida = pasta_saida / f"{timestamp}_microfone.md"
    data_hora_fmt = datetime.now().strftime("%d/%m/%Y %H:%M")

    secoes = [
        f"# Transcrição via Microfone — {timestamp}\n",
        f"> **Modo:** Microfone em tempo real  \n"
        f"> **Gerado em:** {data_hora_fmt}  \n"
        f"> **Ferramenta:** Fofoqueiro Profissional\n",
        "---\n",
        f"## 📝 Transcrição Completa\n\n{transcricao}\n",
    ]

    if resumo:
        secoes += [
            "---\n",
            f"## 📋 Resumo\n\n{resumo}\n",
        ]

    if pontos_chave:
        secoes += [
            "---\n",
            f"## 🔑 Pontos-Chave\n\n{pontos_chave}\n",
        ]

    conteudo = "\n".join(secoes)
    arquivo_saida.write_text(conteudo, encoding="utf-8")
    _sucesso(f"Resultado salvo em: {arquivo_saida}")
    return arquivo_saida


def _pergunta_sim_nao(mensagem: str, padrao: bool = True) -> bool:
    """
    Exibe uma pergunta de sim/não no terminal e retorna a resposta.

    Parâmetros
    ----------
    mensagem : str
        Texto da pergunta.
    padrao : bool
        Resposta padrão quando o usuário pressiona Enter sem digitar.
        True = Sim (padrão), False = Não (padrão).

    Retorna
    -------
    bool
        True se o usuário respondeu sim, False caso contrário.
    """
    sufixo = "[S/n]" if padrao else "[s/N]"
    if RICH_AVAILABLE and console:
        console.print(f"\n  [bold yellow]❓[/] [bold]{mensagem}[/] {sufixo}: ", end="")
    else:
        print(f"\n  {mensagem} {sufixo}: ", end="")

    try:
        resposta = input().strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False

    if not resposta:
        return padrao
    return resposta in ("s", "sim", "y", "yes")


def _sanitizar_nome_snake_case(nome_bruto: str) -> str:
    """
    Limpa a saída do LLM e garante um nome de arquivo válido em snake_case.

    - Remove caracteres especiais, acentos e espaços
    - Converte para minúsculas
    - Limita a 4 palavras (tokens separados por underscore)
    - Garante que o resultado não seja vazio (fallback: "transcricao")
    """
    import re
    import unicodedata

    # Normaliza unicode (remove acentos)
    nome = unicodedata.normalize("NFD", nome_bruto)
    nome = "".join(c for c in nome if unicodedata.category(c) != "Mn")

    # Converte para minúsculas e substitui separadores por underscore
    nome = nome.lower()
    nome = re.sub(r"[\s\-]+", "_", nome)          # espaços e hífens -> _
    nome = re.sub(r"[^a-z0-9_]", "", nome)       # remove tudo mais
    nome = re.sub(r"_+", "_", nome).strip("_")   # colapsa underscores duplos

    # Limita a 4 palavras (tokens)
    partes = [p for p in nome.split("_") if p]
    nome = "_".join(partes[:4])

    return nome if nome else "transcricao"


def gerar_nome_arquivo(cliente: OpenAI, transcricao: str) -> str:
    """
    Pede ao LLM um nome de arquivo snake_case que represente o tema principal
    da transcrição, com no máximo 4 palavras.

    Parâmetros
    ----------
    cliente : OpenAI
        Cliente LLM configurado.
    transcricao : str
        Texto transcrito (ou resumo) do áudio.

    Retorna
    -------
    str
        Nome de arquivo sanitizado em snake_case (sem extensão).
    """
    _info("Gerando nome do arquivo com base no tema principal...")

    system_prompt = _carregar_prompt("nome_arquivo")
    # /no_think desativa o bloco <think> em modelos como Qwen3,
    # evitando que o limite de tokens seja esgotado antes da resposta real.
    user_prompt = (
        "/no_think\n"
        "Analise o texto abaixo e retorne APENAS o nome do arquivo, sem mais nada:\n\n"
        f"---TEXTO---\n{transcricao[:3000]}\n---FIM---"
    )

    try:
        nome_bruto = _chamar_llm(
            cliente=cliente,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperatura=0.1,
            max_tokens=512,   # amplo o suficiente para absorver bloco <think>
        )
        nome = _sanitizar_nome_snake_case(nome_bruto)
    except RuntimeError as exc:
        _erro(f"Não foi possível gerar o nome via LLM: {exc}")
        nome = "transcricao"   # fallback seguro

    _sucesso(f"Nome gerado: '{nome}'")
    return nome


def renomear_md_por_tema(
    arquivo_md: Path,
    cliente: OpenAI,
    transcricao: str,
) -> Path:
    """
    Renomeia um arquivo .md com base no tema principal da transcrição.

    O novo nome é gerado pelo LLM em snake_case com no máximo 4 palavras.
    Se já existir um arquivo com o mesmo nome no mesmo diretório, um sufixo
    numérico incremental é adicionado (ex: reuniao_equipe_2.md).

    Parâmetros
    ----------
    arquivo_md : Path
        Caminho do arquivo Markdown a ser renomeado.
    cliente : OpenAI
        Cliente LLM para gerar o nome.
    transcricao : str
        Texto transcrito usado como base para o nome.

    Retorna
    -------
    Path
        Caminho do arquivo após a renomeação.
    """
    nome_base = gerar_nome_arquivo(cliente, transcricao)
    pasta = arquivo_md.parent

    # Resolve conflito de nomes
    destino = pasta / f"{nome_base}.md"
    contador = 2
    while destino.exists() and destino != arquivo_md:
        destino = pasta / f"{nome_base}_{contador}.md"
        contador += 1

    try:
        arquivo_md.rename(destino)
        _sucesso(f"Arquivo renomeado para: {destino}")
    except Exception as exc:
        _erro(f"Não foi possível renomear o arquivo: {exc}")
        return arquivo_md

    return destino



def _adicionar_analise_ao_md(
    arquivo_md: Path,
    resumo: str,
    pontos_chave: str,
) -> None:
    """
    Lê um arquivo .md já existente e acrescenta as seções de Resumo e Pontos-chave.

    Parâmetros
    ----------
    arquivo_md : Path
        Caminho do arquivo Markdown a ser atualizado.
    resumo : str
        Texto do resumo gerado pelo LLM.
    pontos_chave : str
        Texto dos pontos-chave gerados pelo LLM.
    """
    try:
        conteudo_atual = arquivo_md.read_text(encoding="utf-8")
        apendice = (
            "\n---\n\n"
            f"## 📋 Resumo\n\n{resumo}\n\n"
            "---\n\n"
            f"## 🔑 Pontos-Chave\n\n{pontos_chave}\n"
        )
        arquivo_md.write_text(conteudo_atual + apendice, encoding="utf-8")
        _sucesso(f"Análise adicionada ao arquivo: {arquivo_md}")
    except Exception as exc:
        _erro(f"Erro ao atualizar o arquivo .md: {exc}")


def transcrever_microfone() -> None:
    """
    Orquestra o modo de transcrição em tempo real via microfone.

    Fluxo por sessão:
      1. Inicia captura pelo microfone com feedback visual em tempo real
      2. [Enter] interrompe manualmente; silêncio de 5s encerra automaticamente
      3. Transcreve o áudio capturado com Whisper (offline)
      4. Exibe transcrição completa e salva automaticamente em .md
      5. Apaga o arquivo .wav temporário após a transcrição
      6. Pergunta se deseja Resumo + Pontos-chave (LLM); se sim, edita o .md
      7. Pergunta se deseja transcrever um novo áudio (loop)
    """
    from microfone import (
        CapturadorMicrofone,
        nome_microfone_padrao,
        verificar_dependencias_microfone,
    )

    raiz_projeto = Path(__file__).parent.resolve()

    # Verifica dependências antes de iniciar
    try:
        verificar_dependencias_microfone()
    except ImportError as exc:
        _erro(str(exc))
        sys.exit(1)

    # Carrega o modelo Whisper uma única vez (reutilizado entre sessões)
    _cabecalho("🎙  FOFOQUEIRO PROFISSIONAL — MODO MICROFONE  🎙")
    modelo_whisper = carregar_modelo_whisper(WHISPER_MODEL)

    continuar = True
    while continuar:
        print()
        _cabecalho("🔴  GRAVAÇÃO EM TEMPO REAL")

        mic_nome = nome_microfone_padrao()
        _info(f"Microfone : {mic_nome}")
        _info(f"Taxa      : {MIC_SAMPLE_RATE} Hz | Silêncio máximo: {MIC_SILENCE_SEC:.0f}s")
        print()

        if RICH_AVAILABLE and console:
            console.print(
                "  [bold green]Fale ao microfone.[/] "
                f"[dim]({MIC_SILENCE_SEC:.0f}s de silêncio encerra a gravação | "
                "pressione [bold]Enter[/bold] para encerrar manualmente)[/]\n"
            )
        else:
            print(
                f"  Fale ao microfone. ({MIC_SILENCE_SEC:.0f}s de silêncio ou Enter encerra)\n"
            )

        # ---------------------------------------------------------------
        # Captura de áudio
        # ---------------------------------------------------------------
        captador = CapturadorMicrofone(
            taxa_amostragem=MIC_SAMPLE_RATE,
            canais=MIC_CHANNELS,
            silencio_max_seg=MIC_SILENCE_SEC,
            limiar_rms=MIC_SILENCE_THRESHOLD,
        )

        try:
            captador.iniciar()
        except RuntimeError as exc:
            _erro(str(exc))
            sys.exit(1)

        # ---------------------------------------------------------------
        # Thread de feedback visual (spinner + contador de silêncio)
        # ---------------------------------------------------------------
        stop_display = threading.Event()

        def _exibir_feedback() -> None:
            """Atualiza o indicador de gravação em tempo real."""
            spinner_chars = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
            idx = 0
            while not stop_display.is_set():
                silencio = captador.silencio_atual_seg
                spinner = spinner_chars[idx % len(spinner_chars)]
                idx += 1
                barra = (
                    f"⏳ Silêncio: {silencio:.1f}s / {MIC_SILENCE_SEC:.0f}s"
                    if silencio > 0
                    else "🎤 Captando voz..."
                )
                print(f"\r  {spinner} 🔴 Gravando... | {barra:<55}", end="", flush=True)
                time.sleep(0.1)
            print()  # quebra de linha ao terminar

        thread_ui = threading.Thread(target=_exibir_feedback, daemon=True)
        thread_ui.start()

        # ---------------------------------------------------------------
        # Thread de listener de teclado — [Enter] interrompe a gravação
        # ---------------------------------------------------------------
        def _ouvir_teclado() -> None:
            """
            Monitora o teclado e para a gravação ao pressionar qualquer tecla.
            Usa msvcrt no Windows (não bloqueia o terminal);
            fallback via stdin.readline() em outros sistemas.
            """
            try:
                import msvcrt  # disponível apenas no Windows
                while not captador.encerrado.is_set():
                    if msvcrt.kbhit():
                        msvcrt.getch()  # consome a tecla sem exibir
                        captador.parar()
                        break
                    time.sleep(0.05)
            except ImportError:
                # Fallback para Linux/macOS: aguarda Enter via stdin
                try:
                    sys.stdin.readline()
                    captador.parar()
                except Exception:
                    pass

        thread_teclado = threading.Thread(target=_ouvir_teclado, daemon=True)
        thread_teclado.start()

        # Bloqueia até o fim da gravação (silêncio, tecla ou Ctrl+C)
        try:
            captador.esperar_conclusao()
        except KeyboardInterrupt:
            captador.parar()

        stop_display.set()
        thread_ui.join(timeout=1.0)
        captador.parar()

        if not captador.tem_audio:
            _erro("Nenhum áudio foi capturado. Encerrando.")
            break

        duracao = captador.duracao_total_seg
        _sucesso(f"Gravação concluída. Duração: {duracao:.1f}s")

        # ---------------------------------------------------------------
        # Salva .wav temporário para o Whisper processar
        # ---------------------------------------------------------------
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        pasta_mic = raiz_projeto / "transcricao" / "microfone"
        caminho_wav = pasta_mic / f"{timestamp}.wav"

        try:
            captador.salvar_wav(caminho_wav)
        except (ValueError, RuntimeError) as exc:
            _erro(f"Erro ao salvar áudio temporário: {exc}")
            continuar = _pergunta_sim_nao("Deseja transcrever um novo áudio?")
            continue

        # ---------------------------------------------------------------
        # Transcrição com Whisper
        # ---------------------------------------------------------------
        print()
        _cabecalho("⚙  TRANSCREVENDO...")

        try:
            transcricao, idioma_detectado = transcrever_audio(
                caminho_wav, modelo_whisper, WHISPER_LANG
            )
        except RuntimeError as exc:
            _erro(f"Falha na transcrição: {exc}")
            caminho_wav.unlink(missing_ok=True)
            continuar = _pergunta_sim_nao("Deseja transcrever um novo áudio?")
            continue
        finally:
            # Apaga o .wav independentemente do resultado
            caminho_wav.unlink(missing_ok=True)

        # ---------------------------------------------------------------
        # Tradução automática para português (quando necessário)
        # ---------------------------------------------------------------
        if not idioma_detectado.lower().startswith("pt"):
            _cabecalho(f"🇫🇷  TRADUZINDO DE '{idioma_detectado.upper()}' PARA PORTUGUÊS")
            try:
                cliente_traducao = criar_cliente_llm()
                transcricao = traduzir_para_portugues(
                    cliente_traducao, transcricao, idioma_detectado
                )
                print()
                _painel("🇵🇹 TRANSCRIÇÃO TRADUZIDA", transcricao, cor="cyan")
            except SystemExit:
                _erro(
                    "Não foi possível conectar ao LLM para tradução.\n"
                    "  O texto original será usado."
                )

        # ---------------------------------------------------------------
        # Exibe transcrição completa
        # ---------------------------------------------------------------
        print()
        _painel("📝 TRANSCRIÇÃO COMPLETA", transcricao, cor="blue")

        # ---------------------------------------------------------------
        # Salva .md automaticamente (sem solicitar ao usuário)
        # ---------------------------------------------------------------
        print()
        _cabecalho("SALVANDO RESULTADO")
        arquivo_md = _salvar_resultado_microfone(
            transcricao=transcricao,
            resumo=None,
            pontos_chave=None,
            raiz_projeto=raiz_projeto,
            timestamp=timestamp,
        )

        # ---------------------------------------------------------------
        # Pergunta sobre análise com LLM; se sim, edita o .md existente
        # ---------------------------------------------------------------
        if _pergunta_sim_nao("Deseja gerar Resumo e Pontos-chave com o LLM?"):
            print()
            _cabecalho("CONECTANDO AO SERVIDOR LLM")
            try:
                cliente_llm = criar_cliente_llm()

                _cabecalho("GERAÇÃO DE RESUMO")
                resumo = gerar_resumo(cliente_llm, transcricao)
                print()
                _painel("📋 RESUMO", resumo, cor="green")

                _cabecalho("EXTRAÇÃO DE PONTOS-CHAVE")
                pontos_chave = extrair_pontos_chave(cliente_llm, transcricao)
                print()
                _painel("🔑 PONTOS-CHAVE", pontos_chave, cor="yellow")

                # Acrescenta as seções ao .md já salvo
                print()
                _cabecalho("ATUALIZANDO ARQUIVO")
                _adicionar_analise_ao_md(arquivo_md, resumo, pontos_chave)

                # Renomeia o arquivo pelo tema principal
                _cabecalho("RENOMEANDO ARQUIVO")
                arquivo_md = renomear_md_por_tema(arquivo_md, cliente_llm, transcricao)

            except SystemExit:
                _erro(
                    "Não foi possível conectar ao servidor LLM. "
                    "O arquivo .md foi mantido apenas com a transcrição."
                )

        # ---------------------------------------------------------------
        # Pergunta se deseja nova transcrição
        # ---------------------------------------------------------------
        continuar = _pergunta_sim_nao("Deseja transcrever um novo áudio?", padrao=True)

    print()
    _cabecalho("✅  SESSÃO ENCERRADA — Fofoqueiro Profissional")


# =============================================================================
# 6. PONTO DE ENTRADA PRINCIPAL (arquivo de áudio)
# =============================================================================

def processar_audio(caminho_audio: str | Path) -> None:
    """
    Orquestra o fluxo completo de processamento de um arquivo de áudio:
      1. Transcrição (Whisper)
      2. Resumo (LLM local)
      3. Extração de pontos-chave (LLM local)
      4. Exibição e salvamento dos resultados em Markdown

    Parâmetros
    ----------
    caminho_audio : str | Path
        Caminho para o arquivo de áudio a processar.
    """
    caminho_audio = Path(caminho_audio).resolve()
    # Raiz do projeto = diretório onde main.py está localizado
    raiz_projeto = Path(__file__).parent.resolve()

    # ------------------------------------------------------------------
    # Cabeçalho
    # ------------------------------------------------------------------
    _cabecalho("🎙  FOFOQUEIRO PROFISSIONAL  🎙")
    _info(f"Arquivo de entrada : {caminho_audio}")
    _info(f"Modelo Whisper     : {WHISPER_MODEL}")
    _info(f"Servidor LLM       : {LLM_BASE_URL}")
    _info(f"Modelo LLM         : {LLM_MODEL_NAME}")
    print()

    # ------------------------------------------------------------------
    # Etapa 1 — Transcrição
    # ------------------------------------------------------------------
    _cabecalho("ETAPA 1 — TRANSCRIÇÃO DE ÁUDIO")
    modelo_whisper = carregar_modelo_whisper(WHISPER_MODEL)
    transcricao, idioma_detectado = transcrever_audio(
        caminho_audio, modelo_whisper, WHISPER_LANG
    )
    print()
    _painel("📝 TRANSCRIÇÃO COMPLETA", transcricao, cor="blue")

    # ------------------------------------------------------------------
    # Etapa 2 — Conexão com LLM
    # ------------------------------------------------------------------
    _cabecalho("ETAPA 2 — CONEXÃO COM SERVIDOR LLM LOCAL")
    cliente_llm = criar_cliente_llm()
    print()

    # ------------------------------------------------------------------
    # Etapa 2.5 — Tradução (quando o áudio não estiver em português)
    # ------------------------------------------------------------------
    if not idioma_detectado.lower().startswith("pt"):
        _cabecalho(f"ETAPA 2.5 — TRADUZINDO DE '{idioma_detectado.upper()}' PARA PORTUGUÊS")
        transcricao = traduzir_para_portugues(cliente_llm, transcricao, idioma_detectado)
        print()
        _painel("🇵🇹 TRANSCRIÇÃO TRADUZIDA", transcricao, cor="cyan")

    # ------------------------------------------------------------------
    # Etapa 3 — Resumo
    # ------------------------------------------------------------------
    _cabecalho("ETAPA 3 — GERAÇÃO DE RESUMO")
    resumo = gerar_resumo(cliente_llm, transcricao)
    print()
    _painel("📋 RESUMO", resumo, cor="green")

    # ------------------------------------------------------------------
    # Etapa 4 — Pontos-chave
    # ------------------------------------------------------------------
    _cabecalho("ETAPA 4 — EXTRAÇÃO DE PONTOS-CHAVE")
    pontos_chave = extrair_pontos_chave(cliente_llm, transcricao)
    print()
    _painel("🔑 PONTOS-CHAVE", pontos_chave, cor="yellow")

    # ------------------------------------------------------------------
    # Etapa 5 — Salvamento
    # ------------------------------------------------------------------
    _cabecalho("ETAPA 5 — SALVANDO RESULTADOS")
    arquivo_md = salvar_resultados(
        caminho_audio, transcricao, resumo, pontos_chave, raiz_projeto
    )

    # ------------------------------------------------------------------
    # Etapa 6 — Renomear arquivo pelo tema principal
    # ------------------------------------------------------------------
    _cabecalho("ETAPA 6 — RENOMEANDO ARQUIVO")
    renomear_md_por_tema(arquivo_md, cliente_llm, transcricao)
    print()
    _cabecalho("✅  PROCESSAMENTO CONCLUÍDO COM SUCESSO")


def _configurar_argumentos() -> argparse.Namespace:
    """Configura e interpreta os argumentos de linha de comando."""
    parser = argparse.ArgumentParser(
        prog="fofoqueiro_profissional",
        description=(
            "Fofoqueiro Profissional — Transcrição e análise inteligente de áudios.\n"
            "Transcreve o áudio com Whisper (offline) e analisa com LLM local."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""
            Exemplos de uso:
              python main.py reuniao.mp3
              python main.py entrevista.wav --whisper-model large-v3
              python main.py podcast.m4a --idioma en
              python main.py gravacao.ogg
              python main.py mensagem.opus --idioma pt
              python main.py --mic               (transcrição em tempo real via microfone)
              python main.py --mic --whisper-model small

            Formatos suportados:
              .mp3  .wav  .m4a  .ogg  .oga  .opus  .flac  .aac
              .wma  .aiff .webm .mp4  .mkv  .mov   .avi
        """)
    )

    parser.add_argument(
        "audio",
        metavar="ARQUIVO_AUDIO",
        nargs="?",          # torna opcional quando --mic for usado
        default=None,
        help="Caminho para o arquivo de áudio a ser processado (.mp3, .wav, .m4a, .ogg, .oga, .opus, .flac, .aac, .wma, .aiff, .webm, .mp4, .mkv, .mov, .avi)",
    )
    parser.add_argument(
        "--mic",
        action="store_true",
        default=False,
        help="Ativa o modo de transcrição em tempo real via microfone.",
    )
    parser.add_argument(
        "--whisper-model",
        metavar="TAMANHO",
        default=None,
        choices=["tiny", "base", "small", "medium", "large", "large-v2", "large-v3"],
        help=(
            "Tamanho do modelo Whisper a usar. "
            "Padrão: valor de WHISPER_MODEL_SIZE no .env ou 'medium'."
        ),
    )
    parser.add_argument(
        "--idioma",
        metavar="CODIGO",
        default=None,
        help=(
            "Código do idioma para forçar na transcrição (ex: pt, en, es). "
            "Padrão: detecção automática ou WHISPER_LANGUAGE no .env."
        ),
    )
    parser.add_argument(
        "--llm-url",
        metavar="URL",
        default=None,
        help=f"URL do servidor LLM local. Padrão: {LLM_BASE_URL}",
    )
    parser.add_argument(
        "--llm-model",
        metavar="MODELO",
        default=None,
        help=f"Nome/ID do modelo no servidor LLM. Padrão: {LLM_MODEL_NAME}",
    )

    return parser.parse_args()


if __name__ == "__main__":
    args = _configurar_argumentos()

    # Sobrescreve globais se passados via CLI (CLI tem prioridade sobre .env)
    if args.whisper_model:
        WHISPER_MODEL = args.whisper_model
    if args.idioma:
        WHISPER_LANG = args.idioma
    if args.llm_url:
        LLM_BASE_URL = args.llm_url
    if args.llm_model:
        LLM_MODEL_NAME = args.llm_model

    # ------------------------------------------------------------------
    # Modo microfone (--mic) — transcrição em tempo real
    # ------------------------------------------------------------------
    if args.mic:
        try:
            transcrever_microfone()
        except KeyboardInterrupt:
            print("\n")
            _erro("Sessão interrompida pelo usuário.")
            sys.exit(130)
        sys.exit(0)

    # ------------------------------------------------------------------
    # Modo arquivo de áudio (padrão)
    # ------------------------------------------------------------------
    if not args.audio:
        _erro(
            "Nenhum arquivo de áudio fornecido.\n"
            "  Use: python main.py ARQUIVO_AUDIO\n"
            "  Ou:  python main.py --mic   (para gravar pelo microfone)"
        )
        sys.exit(1)

    try:
        processar_audio(args.audio)
    except FileNotFoundError as e:
        _erro(str(e))
        sys.exit(1)
    except ValueError as e:
        _erro(str(e))
        sys.exit(1)
    except RuntimeError as e:
        _erro(str(e))
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n")
        _erro("Execução interrompida pelo usuário.")
        sys.exit(130)
