"""
=============================================================================
Fofoqueiro Profissional — Módulo de Captura de Áudio via Microfone
=============================================================================
Responsabilidades:
  - Capturar áudio em tempo real a partir do microfone padrão do dispositivo
  - Detectar silêncio usando RMS (Root Mean Square) por frame
  - Sinalizar automaticamente o fim da gravação após N segundos de silêncio
  - Salvar o áudio capturado em arquivo .wav

Autor  : Engenheiro Sênior Python/IA
Versão : 1.0.0
=============================================================================
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import List, Optional

import numpy as np

try:
    import sounddevice as sd
except ImportError:
    sd = None  # type: ignore

try:
    from scipy.io import wavfile as scipy_wavfile
except ImportError:
    scipy_wavfile = None  # type: ignore


# =============================================================================
# Constantes (sobrescritas pelo .env via main.py)
# =============================================================================

MIC_SAMPLE_RATE: int = int(os.getenv("MIC_SAMPLE_RATE", "16000"))
MIC_CHANNELS: int = int(os.getenv("MIC_CHANNELS", "1"))
MIC_SILENCE_SEC: float = float(os.getenv("MIC_SILENCE_SEC", "5"))
MIC_SILENCE_THRESHOLD: float = float(os.getenv("MIC_SILENCE_THRESHOLD", "0.01"))

# Duração de cada chunk de áudio capturado (em milissegundos)
_CHUNK_MS: int = 100


def verificar_dependencias_microfone() -> None:
    """
    Verifica se as dependências do modo microfone estão instaladas.

    Exceções
    --------
    ImportError
        Se sounddevice ou scipy não estiverem disponíveis.
    """
    if sd is None:
        raise ImportError(
            "A biblioteca 'sounddevice' não está instalada.\n"
            "  Execute: pip install sounddevice"
        )
    if scipy_wavfile is None:
        raise ImportError(
            "A biblioteca 'scipy' não está instalada.\n"
            "  Execute: pip install scipy"
        )


# =============================================================================
# Classe Principal
# =============================================================================

class CapturadorMicrofone:
    """
    Captura áudio do microfone em tempo real e detecta silêncio por RMS.

    Parâmetros
    ----------
    taxa_amostragem : int
        Taxa de amostragem em Hz. Whisper usa 16000 Hz internamente.
    canais : int
        Número de canais de áudio. 1 = mono, 2 = estéreo.
    silencio_max_seg : float
        Segundos de silêncio contínuo para encerrar automaticamente a gravação.
    limiar_rms : float
        Amplitude mínima (RMS, 0.0–1.0) abaixo da qual um frame é considerado silêncio.

    Atributos
    ---------
    frames : List[np.ndarray]
        Lista de frames de áudio capturados.
    silencio_atual_seg : float
        Duração atual do silêncio detectado, em segundos.
    encerrado : threading.Event
        Sinalizado quando a gravação é encerrada (por silêncio ou interrupção).
    """

    def __init__(
        self,
        taxa_amostragem: int = MIC_SAMPLE_RATE,
        canais: int = MIC_CHANNELS,
        silencio_max_seg: float = MIC_SILENCE_SEC,
        limiar_rms: float = MIC_SILENCE_THRESHOLD,
    ) -> None:
        self.taxa_amostragem = taxa_amostragem
        self.canais = canais
        self.silencio_max_seg = silencio_max_seg
        self.limiar_rms = limiar_rms

        self.frames: List[np.ndarray] = []
        self.silencio_atual_seg: float = 0.0
        self.encerrado = threading.Event()

        self._stream: Optional[sd.InputStream] = None
        self._lock = threading.Lock()

        # Tamanho do bloco de amostras por callback
        self._blocksize = int(taxa_amostragem * _CHUNK_MS / 1000)

    # ------------------------------------------------------------------
    # Interface pública
    # ------------------------------------------------------------------

    def iniciar(self) -> None:
        """
        Inicia o stream de captura de áudio em background.

        Exceções
        --------
        RuntimeError
            Se não for possível acessar o microfone.
        """
        verificar_dependencias_microfone()

        try:
            self._stream = sd.InputStream(
                samplerate=self.taxa_amostragem,
                channels=self.canais,
                dtype="float32",
                blocksize=self._blocksize,
                callback=self._callback,
            )
            self._stream.start()
        except Exception as exc:
            raise RuntimeError(
                f"Não foi possível iniciar o microfone: {exc}\n"
                "  Verifique se há um microfone conectado e com permissão de acesso."
            ) from exc

    def parar(self) -> None:
        """Para o stream de captura graciosamente."""
        self.encerrado.set()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def esperar_conclusao(self) -> None:
        """
        Bloqueia até que a gravação seja encerrada.

        O encerramento ocorre quando:
        - O silêncio detectado ultrapassa ``silencio_max_seg``
        - ``parar()`` é chamado externamente (ex: Ctrl+C)
        """
        self.encerrado.wait()

    def salvar_wav(self, caminho: str | Path) -> Path:
        """
        Salva o áudio gravado em um arquivo .wav.

        Parâmetros
        ----------
        caminho : str | Path
            Caminho completo (incluindo nome do arquivo) onde o .wav será salvo.

        Retorna
        -------
        Path
            Caminho do arquivo salvo.

        Exceções
        --------
        ValueError
            Se nenhum frame de áudio foi capturado.
        RuntimeError
            Se falhar ao salvar o arquivo.
        """
        if not self.frames:
            raise ValueError("Nenhum áudio foi capturado para salvar.")

        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)

        # Concatena todos os frames em um único array
        audio_completo = np.concatenate(self.frames, axis=0)

        # Para mono, garante forma 1D; para estéreo mantém 2D
        if self.canais == 1:
            audio_completo = audio_completo.flatten()

        # Converte float32 [-1.0, 1.0] para int16 para compatibilidade máxima
        audio_int16 = np.clip(audio_completo, -1.0, 1.0)
        audio_int16 = (audio_int16 * 32767).astype(np.int16)

        try:
            scipy_wavfile.write(str(caminho), self.taxa_amostragem, audio_int16)
        except Exception as exc:
            raise RuntimeError(f"Falha ao salvar arquivo .wav: {exc}") from exc

        return caminho

    @property
    def duracao_total_seg(self) -> float:
        """Duração total do áudio capturado em segundos."""
        if not self.frames:
            return 0.0
        total_amostras = sum(len(f) for f in self.frames)
        return total_amostras / self.taxa_amostragem

    @property
    def tem_audio(self) -> bool:
        """True se pelo menos um frame de áudio foi capturado."""
        return len(self.frames) > 0

    # ------------------------------------------------------------------
    # Callback interno
    # ------------------------------------------------------------------

    def _callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: object,
        status: sd.CallbackFlags,
    ) -> None:
        """
        Callback chamado pelo sounddevice a cada chunk de áudio capturado.

        Acumula frames e aplica detecção de silêncio por RMS.

        Parâmetros
        ----------
        indata : np.ndarray
            Array de amostras do chunk atual (shape: [frames, canais]).
        frames : int
            Número de amostras no chunk.
        time_info : object
            Informações de temporização (fornecido pelo sounddevice).
        status : sd.CallbackFlags
            Flags de status do stream.
        """
        # Calcula o RMS do frame atual para detecção de atividade de voz
        rms = float(np.sqrt(np.mean(indata ** 2)))

        chunk_seg = frames / self.taxa_amostragem

        with self._lock:
            # Acumula o frame independentemente (sempre grava tudo)
            self.frames.append(indata.copy())

            if rms < self.limiar_rms:
                # Frame silencioso: incrementa contador
                self.silencio_atual_seg += chunk_seg
                if self.silencio_atual_seg >= self.silencio_max_seg:
                    # Silêncio máximo atingido: encerra a gravação
                    if not self.encerrado.is_set():
                        self.encerrado.set()
            else:
                # Frame com voz: zera o contador de silêncio
                self.silencio_atual_seg = 0.0


# =============================================================================
# Utilitários
# =============================================================================

def listar_microfones() -> str:
    """
    Retorna uma string descritiva com os dispositivos de áudio disponíveis.

    Retorna
    -------
    str
        Descrição dos dispositivos de entrada disponíveis,
        ou mensagem de erro caso sounddevice não esteja instalado.
    """
    if sd is None:
        return "(sounddevice não instalado — não foi possível listar microfones)"

    try:
        dispositivos = sd.query_devices()
        default_input = sd.default.device[0]
        linhas = []
        for idx, dev in enumerate(dispositivos):
            if dev["max_input_channels"] > 0:
                marcador = "★ " if idx == default_input else "  "
                linhas.append(
                    f"{marcador}[{idx:2d}] {dev['name']} "
                    f"(entradas: {dev['max_input_channels']})"
                )
        return "\n".join(linhas) if linhas else "(nenhum microfone encontrado)"
    except Exception as exc:
        return f"(erro ao listar microfones: {exc})"


def nome_microfone_padrao() -> str:
    """
    Retorna o nome do microfone padrão do sistema.

    Retorna
    -------
    str
        Nome do dispositivo padrão de entrada.
    """
    if sd is None:
        return "desconhecido"

    try:
        default_idx = sd.default.device[0]
        if default_idx is None or default_idx < 0:
            return "padrão do sistema"
        device = sd.query_devices(default_idx)
        return device["name"]
    except Exception:
        return "padrão do sistema"
