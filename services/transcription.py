"""
=============================================================================
Fofoqueiro Profissional — Serviço de Transcrição (Whisper)
=============================================================================
Responsabilidades:
  - Carregar e armazenar em cache o modelo Whisper (uma única carga por sessão)
  - Transcrever arquivos .wav para texto
  - Emitir callbacks de log para a interface gráfica
  - Reutilizar as funções já existentes em main.py sem duplicar código

Autor  : Engenheiro Sênior Python/IA
Versão : 1.0.0
=============================================================================
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional, Tuple

# Importa funções já implementadas em main.py — zero duplicação de lógica
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import main as _core  # noqa: E402 — necessário após sys.path


class TranscriptionService:
    """
    Serviço de transcrição que encapsula o Whisper com cache de modelo.

    O modelo é carregado na primeira chamada a ``transcrever()`` e
    reutilizado em chamadas subsequentes, evitando a penalidade de
    carregamento (5–30 s dependendo do modelo).

    Parâmetros
    ----------
    on_log : Callable[[str], None]
        Callback para enviar mensagens de log à interface gráfica.
    """

    def __init__(self, on_log: Callable[[str], None]) -> None:
        self._on_log = on_log
        self._modelo: Optional[object] = None  # whisper.Whisper
        self._tamanho_atual: str = ""

    # ------------------------------------------------------------------
    # Interface pública
    # ------------------------------------------------------------------

    def transcrever(self, caminho_wav: Path) -> Tuple[str, str]:
        """
        Transcreve o arquivo WAV fornecido para texto.

        Carrega o modelo Whisper automaticamente se ainda não estiver
        em cache, ou se o tamanho configurado tiver mudado.

        Parâmetros
        ----------
        caminho_wav : Path
            Caminho para o arquivo .wav a transcrever.

        Retorna
        -------
        Tuple[str, str]
            (texto_transcrito, idioma_detectado)

        Exceções
        --------
        RuntimeError
            Se a transcrição falhar.
        FileNotFoundError
            Se o arquivo não existir.
        """
        tamanho_configurado = os.getenv("WHISPER_MODEL_SIZE", "medium")
        idioma_configurado: Optional[str] = os.getenv("WHISPER_LANGUAGE") or None

        # Carrega (ou recarrega) o modelo quando necessário
        if self._modelo is None or self._tamanho_atual != tamanho_configurado:
            self._on_log(
                f"⏳ Carregando modelo Whisper '{tamanho_configurado}'..."
                " (pode demorar na 1ª vez)"
            )
            self._modelo = _core.carregar_modelo_whisper(tamanho_configurado)
            self._tamanho_atual = tamanho_configurado
            self._on_log(f"✅ Modelo Whisper '{tamanho_configurado}' pronto.")

        self._on_log(f"🔄 Transcrevendo: {caminho_wav.name} ...")
        texto, idioma = _core.transcrever_audio(
            caminho_wav, self._modelo, idioma_configurado
        )
        self._on_log(
            f"✅ Transcrição concluída — {len(texto.split())} palavras"
            f" (idioma: {idioma})"
        )
        return texto, idioma

    def liberar_modelo(self) -> None:
        """
        Libera o modelo Whisper da memória.
        Útil para liberar VRAM/RAM quando o usuário fechar a janela.
        """
        self._modelo = None
        self._tamanho_atual = ""
