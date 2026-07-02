"""
=============================================================================
Fofoqueiro Profissional — Serviço de Gravação de Áudio
=============================================================================
Responsabilidades:
  - Encapsular o CapturadorMicrofone do microfone.py
  - Expor callbacks de progresso para a interface gráfica
  - Fornecer timer de duração atualizado em tempo real
  - Gerenciar o ciclo de vida da gravação (iniciar / parar / salvar)

Autor  : Engenheiro Sênior Python/IA
Versão : 1.0.0
=============================================================================
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable, Optional

# Importa a classe de captura já existente (sem duplicar lógica)
from microfone import CapturadorMicrofone, verificar_dependencias_microfone


class RecorderService:
    """
    Serviço de gravação que encapsula o CapturadorMicrofone e expõe
    callbacks de progresso para atualização da interface gráfica.

    Parâmetros
    ----------
    on_tick : Callable[[str], None]
        Chamado a cada segundo com o tempo formatado "MM:SS".
    on_log : Callable[[str], None]
        Chamado para adicionar uma linha ao log da UI.
    taxa_amostragem : int
        Taxa de amostragem em Hz (padrão: variável de ambiente).
    canais : int
        Número de canais (1=mono, 2=estéreo).
    silencio_max_seg : float
        Segundos de silêncio para encerrar automaticamente.
    limiar_rms : float
        Limiar de amplitude RMS para detectar silêncio.
    """

    def __init__(
        self,
        on_tick: Callable[[str], None],
        on_log: Callable[[str], None],
        taxa_amostragem: int = 16000,
        canais: int = 1,
        silencio_max_seg: float = 5.0,
        limiar_rms: float = 0.01,
    ) -> None:
        self._on_tick = on_tick
        self._on_log = on_log
        self._taxa_amostragem = taxa_amostragem
        self._canais = canais
        self._silencio_max_seg = silencio_max_seg
        self._limiar_rms = limiar_rms

        self._captador: Optional[CapturadorMicrofone] = None
        self._thread_timer: Optional[threading.Thread] = None
        self._stop_timer = threading.Event()
        self._inicio: float = 0.0

    # ------------------------------------------------------------------
    # Interface pública
    # ------------------------------------------------------------------

    def iniciar(self) -> None:
        """
        Inicia a captura de áudio em background.

        Exceções
        --------
        ImportError
            Se sounddevice ou scipy não estiverem instalados.
        RuntimeError
            Se não for possível acessar o microfone.
        """
        verificar_dependencias_microfone()

        # Lê valores frescos do ambiente (podem ter sido alterados via GUI)
        import os
        taxa = int(os.getenv("MIC_SAMPLE_RATE", str(self._taxa_amostragem)))
        canais = int(os.getenv("MIC_CHANNELS", str(self._canais)))
        silencio = float(os.getenv("MIC_SILENCE_SEC", str(self._silencio_max_seg)))
        limiar = float(os.getenv("MIC_SILENCE_THRESHOLD", str(self._limiar_rms)))

        self._captador = CapturadorMicrofone(
            taxa_amostragem=taxa,
            canais=canais,
            silencio_max_seg=silencio,
            limiar_rms=limiar,
        )
        self._captador.iniciar()

        self._inicio = time.monotonic()
        self._stop_timer.clear()
        self._thread_timer = threading.Thread(
            target=self._loop_timer, daemon=True
        )
        self._thread_timer.start()

        self._on_log("🔴 Gravação iniciada.")

    def parar(self) -> None:
        """Para a gravação e o timer de duração."""
        self._stop_timer.set()
        if self._captador is not None:
            self._captador.parar()
        if self._thread_timer is not None:
            self._thread_timer.join(timeout=2.0)
        self._on_log("⏹  Gravação encerrada.")

    def aguardar_conclusao_automatica(self, callback: Callable[[], None]) -> None:
        """
        Aguarda o encerramento automático por silêncio em uma thread separada.
        Quando encerrado, chama ``callback`` (deve ser thread-safe).

        Parâmetros
        ----------
        callback : Callable[[], None]
            Função a chamar quando a gravação encerrar por silêncio.
        """
        def _aguardar() -> None:
            if self._captador is not None:
                self._captador.esperar_conclusao()
                callback()

        threading.Thread(target=_aguardar, daemon=True).start()

    def salvar_wav(self, caminho: Path) -> Path:
        """
        Salva o áudio gravado em arquivo .wav.

        Parâmetros
        ----------
        caminho : Path
            Caminho completo do arquivo .wav a criar.

        Retorna
        -------
        Path
            Caminho do arquivo salvo.

        Exceções
        --------
        ValueError
            Se nenhum áudio foi capturado.
        RuntimeError
            Se falhar ao salvar.
        """
        if self._captador is None:
            raise ValueError("Nenhuma gravação foi iniciada.")
        return self._captador.salvar_wav(caminho)

    @property
    def tem_audio(self) -> bool:
        """True se pelo menos um frame de áudio foi capturado."""
        return self._captador is not None and self._captador.tem_audio

    @property
    def duracao_seg(self) -> float:
        """Duração total do áudio capturado em segundos."""
        if self._captador is None:
            return 0.0
        return self._captador.duracao_total_seg

    # ------------------------------------------------------------------
    # Loop interno de timer
    # ------------------------------------------------------------------

    def _loop_timer(self) -> None:
        """
        Loop de background que emite o tempo decorrido a cada segundo
        e registra ticks no log.
        """
        segundo_anterior = -1

        while not self._stop_timer.is_set():
            decorrido = int(time.monotonic() - self._inicio)
            if decorrido != segundo_anterior:
                segundo_anterior = decorrido
                mm = decorrido // 60
                ss = decorrido % 60
                tempo_fmt = f"{mm:02d}:{ss:02d}"
                # Atualiza o ticker de tempo na UI
                self._on_tick(tempo_fmt)
                # Adiciona linha de segundo ao log
                self._on_log(tempo_fmt)
            time.sleep(0.1)
