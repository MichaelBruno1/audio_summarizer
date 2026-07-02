"""
=============================================================================
Fofoqueiro Profissional — Serviço de Sumarização e Salvamento
=============================================================================
Responsabilidades:
  - Criar o cliente LLM (validando conexão)
  - Gerar resumo e pontos-chave via LLM
  - Traduzir transcrições não-portuguesas
  - Salvar resultados em Markdown
  - Renomear arquivos pelo tema principal
  - Emitir callbacks de log para a interface gráfica
  - Reutilizar todas as funções já existentes em main.py

Autor  : Engenheiro Sênior Python/IA
Versão : 1.0.0
=============================================================================
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional, Tuple

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import main as _core  # noqa: E402


class SummarizerService:
    """
    Serviço de análise de conteúdo: resumo, pontos-chave e salvamento.

    Parâmetros
    ----------
    on_log : Callable[[str], None]
        Callback para enviar mensagens de log à interface gráfica.
    raiz_projeto : Path
        Diretório raiz do projeto (onde fica a pasta ``transcricao/``).
    """

    def __init__(
        self,
        on_log: Callable[[str], None],
        raiz_projeto: Optional[Path] = None,
    ) -> None:
        self._on_log = on_log
        self._raiz = (raiz_projeto or Path(__file__).parent.parent).resolve()

    # ------------------------------------------------------------------
    # Interface pública
    # ------------------------------------------------------------------

    def processar_completo(
        self,
        transcricao: str,
        idioma_detectado: str,
        timestamp: str,
    ) -> Path:
        """
        Executa o fluxo completo de análise e salvamento:
          1. Tradução (se não-pt)
          2. Geração de resumo
          3. Extração de pontos-chave
          4. Salvamento em .md
          5. Renomear arquivo pelo tema

        Parâmetros
        ----------
        transcricao : str
            Texto transcrito do áudio.
        idioma_detectado : str
            Código ISO 639-1 do idioma detectado pelo Whisper.
        timestamp : str
            String de data/hora (ex: ``"20260701_190000"``).

        Retorna
        -------
        Path
            Caminho do arquivo Markdown final.
        """
        cliente = self._criar_cliente()

        # --- Etapa opcional: tradução ---
        if not idioma_detectado.lower().startswith("pt"):
            self._on_log(
                f"🌐 Traduzindo de '{idioma_detectado}' para português..."
            )
            transcricao = _core.traduzir_para_portugues(
                cliente, transcricao, idioma_detectado
            )
            self._on_log("✅ Tradução concluída.")

        # --- Resumo ---
        self._on_log("📋 Gerando resumo...")
        resumo = _core.gerar_resumo(cliente, transcricao)
        self._on_log("✅ Resumo gerado.")

        # --- Pontos-chave ---
        self._on_log("🔑 Extraindo pontos-chave...")
        pontos_chave = _core.extrair_pontos_chave(cliente, transcricao)
        self._on_log("✅ Pontos-chave extraídos.")

        # --- Salvar .md ---
        self._on_log("💾 Salvando arquivo Markdown...")
        arquivo_md = _core._salvar_resultado_microfone(
            transcricao=transcricao,
            resumo=resumo,
            pontos_chave=pontos_chave,
            raiz_projeto=self._raiz,
            timestamp=timestamp,
        )
        self._on_log(f"✅ Arquivo salvo: {arquivo_md.name}")

        # --- Renomear pelo tema ---
        self._on_log("✏️  Gerando nome do arquivo com base no tema...")
        arquivo_final = _core.renomear_md_por_tema(arquivo_md, cliente, transcricao)
        self._on_log(f"✅ Arquivo renomeado: {arquivo_final.name}")

        return arquivo_final

    def pasta_resumos(self) -> Path:
        """
        Retorna o caminho da pasta onde os resumos de microfone são salvos.
        Cria a pasta se não existir.

        Retorna
        -------
        Path
            Caminho da pasta ``transcricao/microfone/``.
        """
        pasta = self._raiz / "transcricao" / "microfone"
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta

    # ------------------------------------------------------------------
    # Auxiliares privados
    # ------------------------------------------------------------------

    def _criar_cliente(self):
        """
        Cria e valida o cliente LLM lendo os valores frescos do ambiente.

        Retorna
        -------
        openai.OpenAI
            Cliente configurado e com conexão validada.

        Exceções
        --------
        RuntimeError
            Se o servidor LLM não estiver acessível.
        """
        base_url = os.getenv("LLM_BASE_URL", "http://localhost:1234/v1")
        api_key = os.getenv("LLM_API_KEY", "local-model")

        self._on_log(f"🔌 Conectando ao servidor LLM em {base_url}...")
        try:
            cliente = _core.criar_cliente_llm(base_url=base_url, api_key=api_key)
        except SystemExit as exc:
            # criar_cliente_llm() chama sys.exit() em caso de falha —
            # convertemos para RuntimeError para não matar o processo GUI
            raise RuntimeError(
                f"Não foi possível conectar ao servidor LLM em '{base_url}'. "
                "Verifique se o servidor está rodando."
            ) from exc

        self._on_log("✅ Servidor LLM conectado.")
        return cliente
