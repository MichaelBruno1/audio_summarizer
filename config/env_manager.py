"""
=============================================================================
Fofoqueiro Profissional — Gerenciador de Variáveis de Ambiente
=============================================================================
Responsabilidades:
  - Ler o arquivo .env preservando todos os comentários e linhas em branco
  - Escrever/atualizar variáveis sem sobrescrever comentários
  - Criar o .env se não existir, usando o .env.example como modelo
  - Retornar um dicionário com as variáveis e seus valores atuais

Autor  : Engenheiro Sênior Python/IA
Versão : 1.0.0
=============================================================================
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# Variáveis expostas na seção de Configurações da GUI
# (subset do .env — as mais relevantes para o usuário final)
VARIAVEIS_GUI: List[Tuple[str, str]] = [
    ("LLM_BASE_URL",        "URL do servidor LLM"),
    ("LLM_API_KEY",         "Chave de API (local-model)"),
    ("LLM_MODEL_NAME",      "Nome do modelo LLM"),
    ("WHISPER_MODEL_SIZE",  "Tamanho do Whisper (tiny…large-v3)"),
    ("WHISPER_LANGUAGE",    "Idioma Whisper (pt, en… ou vazio)"),
    ("MIC_SAMPLE_RATE",     "Taxa de amostragem do mic (Hz)"),
    ("MIC_CHANNELS",        "Canais do mic (1=mono, 2=estéreo)"),
    ("MIC_SILENCE_SEC",     "Segundos de silêncio p/ encerrar"),
    ("MIC_SILENCE_THRESHOLD", "Limiar RMS de silêncio (0.0–1.0)"),
]


class EnvManager:
    """
    Gerencia leitura e escrita do arquivo .env preservando comentários.

    Parâmetros
    ----------
    caminho_env : Path | None
        Caminho explícito para o .env. Se None, usa o diretório do projeto
        (pai de ``config/``).
    """

    def __init__(self, caminho_env: Optional[Path] = None) -> None:
        if caminho_env is None:
            # Resolve automaticamente: config/ fica dentro da raiz do projeto
            self._caminho = Path(__file__).parent.parent / ".env"
        else:
            self._caminho = Path(caminho_env)

        self._exemplo = self._caminho.parent / ".env.example"

    # ------------------------------------------------------------------
    # Interface pública
    # ------------------------------------------------------------------

    @property
    def caminho(self) -> Path:
        """Caminho absoluto do arquivo .env gerenciado."""
        return self._caminho

    def ler(self) -> Dict[str, str]:
        """
        Lê o .env e retorna apenas as variáveis como dicionário.

        Se o arquivo não existir, retorna um dicionário com valores padrão
        extraídos do .env.example (quando disponível).

        Retorna
        -------
        Dict[str, str]
            Mapeamento ``VARIÁVEL → valor`` (strings brutas, sem aspas).
        """
        if not self._caminho.exists():
            return self._valores_padrao()

        variaveis: Dict[str, str] = {}
        for linha in self._caminho.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            # Ignora comentários e linhas em branco
            if not linha or linha.startswith("#"):
                continue
            if "=" in linha:
                chave, _, valor = linha.partition("=")
                chave = chave.strip()
                # Remove comentários inline (ex: MIC_CHANNELS=1  # mono)
                valor = valor.split("#")[0].strip()
                variaveis[chave] = valor
        return variaveis

    def salvar(self, novas_variaveis: Dict[str, str]) -> None:
        """
        Atualiza variáveis no .env preservando todos os comentários.

        Se o .env não existir, cria-o a partir do .env.example (se disponível)
        ou a partir do zero.

        Parâmetros
        ----------
        novas_variaveis : Dict[str, str]
            Dicionário com as variáveis a atualizar. Variáveis não presentes
            no dicionário não são alteradas.

        Exceções
        --------
        OSError
            Se não for possível escrever no arquivo.
        """
        if not self._caminho.exists():
            self._criar_arquivo_inicial(novas_variaveis)
            return

        linhas_originais = self._caminho.read_text(encoding="utf-8").splitlines()
        linhas_novas: List[str] = []
        variaveis_atualizadas: set[str] = set()

        for linha in linhas_originais:
            linha_stripped = linha.strip()

            # Preserva comentários e linhas em branco intactos
            if not linha_stripped or linha_stripped.startswith("#"):
                linhas_novas.append(linha)
                continue

            if "=" in linha_stripped:
                chave = linha_stripped.partition("=")[0].strip()
                if chave in novas_variaveis:
                    # Preserva comentário inline original (se houver)
                    comentario_inline = ""
                    _, _, parte_valor = linha_stripped.partition("=")
                    if "#" in parte_valor:
                        comentario_inline = "  # " + parte_valor.split("#", 1)[1].strip()

                    novo_valor = novas_variaveis[chave]
                    linhas_novas.append(f"{chave}={novo_valor}{comentario_inline}")
                    variaveis_atualizadas.add(chave)
                    continue

            linhas_novas.append(linha)

        # Adiciona variáveis novas que não existiam no arquivo
        variaveis_pendentes = {
            k: v for k, v in novas_variaveis.items()
            if k not in variaveis_atualizadas
        }
        if variaveis_pendentes:
            linhas_novas.append("")
            linhas_novas.append("# Adicionado pela interface gráfica")
            for chave, valor in variaveis_pendentes.items():
                linhas_novas.append(f"{chave}={valor}")

        conteudo_final = "\n".join(linhas_novas)
        if not conteudo_final.endswith("\n"):
            conteudo_final += "\n"

        self._caminho.write_text(conteudo_final, encoding="utf-8")

    def recarregar_dotenv(self) -> None:
        """
        Força o recarregamento das variáveis de ambiente do .env no processo atual.
        Necessário após salvar para que os serviços leiam os novos valores.
        """
        try:
            from dotenv import load_dotenv
            load_dotenv(dotenv_path=self._caminho, override=True)
        except ImportError:
            # Fallback manual: lê e define via os.environ
            for chave, valor in self.ler().items():
                os.environ[chave] = valor

    # ------------------------------------------------------------------
    # Métodos auxiliares
    # ------------------------------------------------------------------

    def _valores_padrao(self) -> Dict[str, str]:
        """Extrai valores padrão do .env.example se disponível."""
        if not self._exemplo.exists():
            return {}
        tmp = EnvManager(self._exemplo)
        return tmp.ler()

    def _criar_arquivo_inicial(self, variaveis: Dict[str, str]) -> None:
        """Cria o .env do zero, copiando .env.example ou gerando minimalista."""
        self._caminho.parent.mkdir(parents=True, exist_ok=True)

        if self._exemplo.exists():
            # Usa o exemplo como base e atualiza com os valores fornecidos
            conteudo = self._exemplo.read_text(encoding="utf-8")
            self._caminho.write_text(conteudo, encoding="utf-8")
            self.salvar(variaveis)
        else:
            # Gera um .env mínimo
            linhas = [
                "# Fofoqueiro Profissional — Configurações",
                "# Gerado automaticamente pela interface gráfica",
                "",
            ]
            for chave, valor in variaveis.items():
                linhas.append(f"{chave}={valor}")
            self._caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")
