"""
=============================================================================
Fofoqueiro Profissional — Controlador da Aplicação
=============================================================================
Responsabilidades:
  - Gerenciar a máquina de estados da aplicação (IDLE → RECORDING → ...)
  - Orquestrar os serviços (RecorderService, TranscriptionService, SummarizerService)
  - Executar operações pesadas em threads para não bloquear a UI
  - Chamar callbacks da UI de forma thread-safe via schedule_ui_update()
  - Nunca conter lógica de widgets ou apresentação

Estados possíveis:
  IDLE → RECORDING → STOPPING → TRANSCRIBING → GENERATING_SUMMARY → FINISHED
                                                                   ↘ ERROR

Autor  : Engenheiro Sênior Python/IA
Versão : 1.0.0
=============================================================================
"""

from __future__ import annotations

import subprocess
import threading
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Callable, Dict, Optional

from config.env_manager import EnvManager, VARIAVEIS_GUI
from services.recorder import RecorderService
from services.summarizer import SummarizerService
from services.transcription import TranscriptionService


# =============================================================================
# Estados da Aplicação
# =============================================================================

class AppState(Enum):
    """Estados possíveis da aplicação — controlam a habilitação dos botões."""
    IDLE              = auto()
    RECORDING         = auto()
    STOPPING          = auto()
    TRANSCRIBING      = auto()
    GENERATING_SUMMARY = auto()
    FINISHED          = auto()
    ERROR             = auto()


# =============================================================================
# Controlador Principal
# =============================================================================

class AppController:
    """
    Controlador central da aplicação. Mantém o estado e coordena os serviços.

    Parâmetros
    ----------
    schedule_ui_update : Callable[[Callable], None]
        Função para agendar chamadas no thread principal da UI.
        Normalmente é ``widget.after(0, func)``.
    on_state_change : Callable[[AppState], None]
        Chamado quando o estado da aplicação muda.
    on_log : Callable[[str], None]
        Chamado para adicionar uma mensagem ao log da UI.
    on_status : Callable[[str], None]
        Chamado para atualizar o label de status da UI.
    on_progress : Callable[[float], None]
        Chamado para atualizar a barra de progresso (0.0 a 1.0).
    on_tick : Callable[[str], None]
        Chamado com o tempo de gravação formatado "MM:SS".
    """

    def __init__(
        self,
        schedule_ui_update: Callable[[Callable], None],
        on_state_change: Callable[[AppState], None],
        on_log: Callable[[str], None],
        on_status: Callable[[str], None],
        on_progress: Callable[[float], None],
        on_tick: Callable[[str], None],
    ) -> None:
        self._schedule = schedule_ui_update
        self._on_state_change = on_state_change
        self._on_log_raw = on_log
        self._on_status = on_status
        self._on_progress = on_progress
        self._on_tick_raw = on_tick

        self._estado = AppState.IDLE
        self._raiz = Path(__file__).parent.parent.resolve()
        self._env_manager = EnvManager()

        # Serviços (inicializados sob demanda)
        self._recorder: Optional[RecorderService] = None
        self._transcription_svc = TranscriptionService(on_log=self._log)
        self._summarizer_svc = SummarizerService(
            on_log=self._log, raiz_projeto=self._raiz
        )

        # Armazena o WAV/transcrição entre etapas
        self._caminho_wav: Optional[Path] = None
        self._ultima_transcricao: Optional[str] = None
        self._ultimo_idioma: Optional[str] = None
        self._timestamp_sessao: str = ""
        self._gravacao_concluida: bool = False

    # ------------------------------------------------------------------
    # Accessors de estado
    # ------------------------------------------------------------------

    @property
    def estado(self) -> AppState:
        return self._estado

    @property
    def gravacao_concluida(self) -> bool:
        """True se existe uma gravação encerrada pronta para processar."""
        return self._gravacao_concluida

    # ------------------------------------------------------------------
    # Ações públicas (chamadas pela UI)
    # ------------------------------------------------------------------

    def iniciar_gravacao(self) -> None:
        """Inicia a captura de áudio em background."""
        if self._estado != AppState.IDLE:
            return

        self._gravacao_concluida = False
        self._ultima_transcricao = None
        self._ultimo_idioma = None
        self._timestamp_sessao = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Chamado na UI thread — usa versões diretas
        self._definir_estado_direto(AppState.RECORDING)
        self._on_status("Gravando...")
        self._on_progress(0.1)
        self._on_log_raw("─" * 40)
        self._on_log_raw("Iniciando nova gravação...")

        def _tarefa() -> None:
            try:
                self._recorder = RecorderService(
                    on_tick=self._tick,
                    on_log=self._log,
                )
                self._recorder.iniciar()
                # Aguarda encerramento automático por silêncio
                self._recorder.aguardar_conclusao_automatica(
                    callback=self._ao_encerrar_por_silencio
                )
            except Exception as exc:
                msg = str(exc)
                self._schedule(lambda: self._tratar_erro_direto(
                    f"Falha ao iniciar gravação: {msg}"
                ))

        threading.Thread(target=_tarefa, daemon=True).start()

    def parar_gravacao(self) -> None:
        """Para a gravação manualmente."""
        if self._estado != AppState.RECORDING:
            return

        self._definir_estado_direto(AppState.STOPPING)
        self._on_status("Encerrando gravação...")

        def _tarefa() -> None:
            try:
                if self._recorder:
                    self._recorder.parar()
                self._schedule(self._finalizar_gravacao)
            except Exception as exc:
                msg = str(exc)
                self._schedule(lambda: self._tratar_erro_direto(f"Erro ao parar gravação: {msg}"))

        threading.Thread(target=_tarefa, daemon=True).start()


    def gerar_resumo(self) -> None:
        """Transcreve o áudio gravado e gera resumo + pontos-chave via LLM."""
        if not self._gravacao_concluida:
            return
        if self._estado not in (AppState.IDLE, AppState.FINISHED):
            return

        self._definir_estado_direto(AppState.TRANSCRIBING)
        self._on_status("Transcrevendo...")
        self._on_progress(0.3)
        self._on_log_raw("─" * 40)
        self._on_log_raw("Iniciando transcrição...")

        threading.Thread(target=self._tarefa_transcricao, daemon=True).start()

    def processar_arquivo_audio(self, caminho_audio: str) -> None:
        """
        Processa um arquivo de áudio existente: transcreve, resume e extrai
        pontos-chave, salvando o resultado em Markdown.

        Pode ser chamado da UI thread diretamente — a operação pesada roda
        em background.

        Parâmetros
        ----------
        caminho_audio : str
            Caminho completo para o arquivo de áudio (.mp3, .wav, .m4a, ...).
        """
        if self._estado not in (AppState.IDLE, AppState.FINISHED, AppState.ERROR):
            self._on_log_raw("Aguarde o término da operação atual antes de processar um arquivo.")
            return

        caminho = Path(caminho_audio)
        if not caminho.exists() or not caminho.is_file():
            self._tratar_erro_direto(f"Arquivo não encontrado: {caminho_audio}")
            return

        # Extensões suportadas (espelha main.py)
        _EXTENSOES = frozenset({
            ".mp3", ".wav", ".m4a", ".ogg", ".oga", ".opus",
            ".flac", ".aac", ".wma", ".aiff", ".aif",
            ".webm", ".mp4", ".mkv", ".mov", ".avi",
        })
        if caminho.suffix.lower() not in _EXTENSOES:
            self._tratar_erro_direto(
                f"Formato '{caminho.suffix}' não suportado. "
                f"Use: {', '.join(sorted(_EXTENSOES))}"
            )
            return

        self._timestamp_sessao = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._caminho_wav = caminho          # usa o arquivo diretamente (não é temp)
        self._gravacao_concluida = False     # não veio de gravação via mic

        self._definir_estado_direto(AppState.TRANSCRIBING)
        self._on_status(f"Transcrevendo: {caminho.name}")
        self._on_progress(0.2)
        self._on_log_raw("─" * 40)
        self._on_log_raw(f"Processando arquivo: {caminho.name}")

        threading.Thread(
            target=self._tarefa_arquivo_audio,
            args=(caminho,),
            daemon=True,
        ).start()

    def _tarefa_arquivo_audio(self, caminho: Path) -> None:
        """
        Executa em background: transcrição + sumarização de um arquivo de áudio.
        Não remove o arquivo original (diferente do fluxo de microfone).
        """
        try:
            # --- Transcrição ---
            texto, idioma = self._transcription_svc.transcrever(caminho)

            def _ui_apos_transcricao() -> None:
                self._definir_estado_direto(AppState.GENERATING_SUMMARY)
                self._on_status("Gerando resumo com LLM...")
                self._on_progress(0.6)
                self._on_log_raw("─" * 40)

            self._schedule(_ui_apos_transcricao)

            # --- Sumarização ---
            arquivo_final = self._summarizer_svc.processar_completo(
                transcricao=texto,
                idioma_detectado=idioma,
                timestamp=self._timestamp_sessao,
            )

            nome_final = arquivo_final.name

            def _ui_concluido() -> None:
                self._definir_estado_direto(AppState.FINISHED)
                self._on_status("Concluido!")
                self._on_progress(1.0)
                self._on_log_raw("─" * 40)
                self._on_log_raw(f"Processo concluido! Arquivo: {nome_final}")

            self._schedule(_ui_concluido)

        except Exception as exc:
            msg = str(exc)
            self._schedule(lambda: self._tratar_erro_direto(msg))

    def abrir_pasta_resumos(self) -> None:
        """Abre o Explorer na pasta de resumos (cria se não existir)."""
        pasta = self._summarizer_svc.pasta_resumos()
        self._on_log_raw(f"Abrindo pasta: {pasta}")
        try:
            subprocess.Popen(["explorer.exe", str(pasta)])
        except Exception as exc:
            self._on_log_raw(f"Nao foi possivel abrir o Explorer: {exc}")

    def salvar_configuracoes(self, dados: Dict[str, str]) -> None:
        """
        Salva as configurações no .env e recarrega as variáveis de ambiente.

        Parâmetros
        ----------
        dados : Dict[str, str]
            Dicionário {VARIAVEL: valor} com os novos valores.
        """
        self._on_log_raw("Salvando configurações...")
        try:
            self._env_manager.salvar(dados)
            self._env_manager.recarregar_dotenv()
            self._on_log_raw("Configurações salvas com sucesso.")
            self._on_status("Configurações salvas.")
        except Exception as exc:
            self._on_log_raw(f"Erro ao salvar configurações: {exc}")
            self._on_status("Erro ao salvar configurações.")

    def carregar_configuracoes(self) -> Dict[str, str]:
        """
        Retorna as variáveis do .env como dicionário.

        Retorna
        -------
        Dict[str, str]
            Mapeamento VARIAVEL → valor atual.
        """
        return self._env_manager.ler()

    def liberar_recursos(self) -> None:
        """Libera o modelo Whisper da memória ao fechar a aplicação."""
        self._transcription_svc.liberar_modelo()

    # ------------------------------------------------------------------
    # Lógica interna de fluxo
    # ------------------------------------------------------------------

    def _ao_encerrar_por_silencio(self) -> None:
        """Callback chamado quando a gravação encerra por silêncio (background thread)."""
        self._schedule(self._finalizar_gravacao)

    def _finalizar_gravacao(self) -> None:
        """Salva o WAV temporário e transiciona para IDLE com gravação pronta. Executa na UI thread."""
        if not self._recorder or not self._recorder.tem_audio:
            self._tratar_erro_direto("Nenhum áudio foi capturado.")
            return

        # Salva o WAV temporário
        pasta_mic = self._raiz / "transcricao" / "microfone"
        pasta_mic.mkdir(parents=True, exist_ok=True)
        self._caminho_wav = pasta_mic / f"{self._timestamp_sessao}_temp.wav"

        def _salvar_e_finalizar() -> None:
            nome_wav = self._caminho_wav.name
            try:
                self._recorder.salvar_wav(self._caminho_wav)
                self._schedule(lambda n=nome_wav: self._on_log_raw(
                    f"Audio salvo: {n}"
                ))
            except Exception as exc:
                msg = str(exc)
                self._schedule(lambda: self._tratar_erro_direto(f"Erro ao salvar audio: {msg}"))
                return

            self._gravacao_concluida = True
            self._schedule(self._ui_gravacao_pronta)

        threading.Thread(target=_salvar_e_finalizar, daemon=True).start()

    def _ui_gravacao_pronta(self) -> None:
        """Atualiza UI após gravação salva com sucesso. Executa na UI thread."""
        self._definir_estado_direto(AppState.IDLE)
        self._on_status("Gravacao concluida. Pronto para gerar resumo.")
        self._on_progress(0.0)
        self._on_tick_raw("00:00")

    def _tarefa_transcricao(self) -> None:
        """Executa transcrição + sumarização em background."""
        try:
            # --- Transcrição ---
            texto, idioma = self._transcription_svc.transcrever(self._caminho_wav)
            self._ultima_transcricao = texto
            self._ultimo_idioma = idioma

            # Transiciona para GENERATING_SUMMARY na UI thread
            def _ui_apos_transcricao() -> None:
                self._definir_estado_direto(AppState.GENERATING_SUMMARY)
                self._on_status("🤖 Gerando resumo com LLM...")
                self._on_progress(0.6)
                self._on_log_raw("─" * 40)

            self._schedule(_ui_apos_transcricao)

            # --- Sumarização ---
            arquivo_final = self._summarizer_svc.processar_completo(
                transcricao=texto,
                idioma_detectado=idioma,
                timestamp=self._timestamp_sessao,
            )

            # Remove o WAV temporário
            if self._caminho_wav and self._caminho_wav.exists():
                self._caminho_wav.unlink(missing_ok=True)
                self._caminho_wav = None

            # Captura nome do arquivo para a closure
            nome_final = arquivo_final.name

            def _ui_concluido() -> None:
                self._definir_estado_direto(AppState.FINISHED)
                self._on_status("Concluido!")
                self._on_progress(1.0)
                self._on_log_raw("─" * 40)
                self._on_log_raw(f"Processo concluido! Arquivo: {nome_final}")

            self._schedule(_ui_concluido)

        except Exception as exc:
            msg = str(exc)
            self._schedule(lambda: self._tratar_erro_direto(msg))

    # ------------------------------------------------------------------
    # Gestão de estado e callbacks thread-safe
    # ------------------------------------------------------------------

    # --- Versões para uso de background threads (fazem schedule) ---

    def _definir_estado(self, novo_estado: AppState) -> None:
        """Agenda atualização de estado na UI thread (para background threads)."""
        self._schedule(lambda: self._definir_estado_direto(novo_estado))

    def _log(self, mensagem: str) -> None:
        """Agenda adição de log na UI thread (para background threads)."""
        self._schedule(lambda m=mensagem: self._on_log_raw(m))

    def _status(self, mensagem: str) -> None:
        """Agenda atualização de status na UI thread (para background threads)."""
        self._schedule(lambda m=mensagem: self._on_status(m))

    def _progresso(self, valor: float) -> None:
        """Agenda atualização de progresso na UI thread (para background threads)."""
        self._schedule(lambda v=valor: self._on_progress(v))

    def _tick(self, tempo: str) -> None:
        """Agenda atualização de timer na UI thread (para background threads)."""
        self._schedule(lambda t=tempo: self._on_tick_raw(t))

    # --- Versões diretas (já na UI thread — sem schedule duplo) ---

    def _definir_estado_direto(self, novo_estado: AppState) -> None:
        """Atualiza o estado e notifica a UI — chamar apenas da UI thread."""
        self._estado = novo_estado
        self._on_state_change(novo_estado)

    def _tratar_erro_direto(self, mensagem: str) -> None:
        """Trata erro — chamar apenas da UI thread (via schedule)."""
        self._on_log_raw(f"Erro: {mensagem}")
        self._definir_estado_direto(AppState.ERROR)
        trecho = mensagem[:80]
        self._on_status(f"Erro: {trecho}")
        self._on_progress(0.0)
