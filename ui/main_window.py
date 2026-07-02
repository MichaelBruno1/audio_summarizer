"""
=============================================================================
Fofoqueiro Profissional — Janela Principal (CustomTkinter)
=============================================================================
Responsabilidades:
  - Construir e posicionar todos os widgets
  - Conectar eventos de botão ao AppController
  - Receber callbacks do controller e atualizar a UI de forma thread-safe
  - NÃO conter nenhuma regra de negócio

Layout (4 áreas):
  ┌─────────────────────────────────────────┐
  │  SUPERIOR: título + status              │
  ├─────────────────────────────────────────┤
  │  CENTRAL:  botões mic + arquivo áudio   │
  ├─────────────────────────────────────────┤
  │  INFERIOR: progress bar + log + timer   │
  ├─────────────────────────────────────────┤
  │  CONFIG:   campos .env (compacto)       │
  └─────────────────────────────────────────┘

Autor  : Engenheiro Sênior Python/IA
Versão : 1.1.0
=============================================================================
"""

from __future__ import annotations

import tkinter.filedialog as filedialog
from pathlib import Path
from typing import Dict

import customtkinter as ctk

from config.env_manager import VARIAVEIS_GUI
from controllers.app_controller import AppController, AppState


# =============================================================================
# Configuração de aparência global do CustomTkinter
# =============================================================================

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


# =============================================================================
# Constantes de estilo
# =============================================================================

FONT_TITLE   = ("Segoe UI", 22, "bold")
FONT_STATUS  = ("Segoe UI", 13)
FONT_BUTTON  = ("Segoe UI", 13, "bold")
FONT_LABEL   = ("Segoe UI", 12)
FONT_SMALL   = ("Segoe UI", 10)
FONT_ENTRY   = ("Segoe UI", 10)
FONT_MONO    = ("Consolas", 11)
FONT_TIMER   = ("Consolas", 28, "bold")

PAD          = 12   # padding padrão
PAD_SM       = 6    # padding pequeno
PAD_XS       = 3    # padding mínimo
CORNER       = 10   # corner radius padrão
BTN_H        = 48   # altura padrão dos botões
BTN_H_SM     = 36   # altura dos botões menores

COLOR_ACCENT  = "#3B82F6"   # azul principal
COLOR_START   = "#16A34A"   # verde — iniciar gravação
COLOR_STOP    = "#DC2626"   # vermelho — parar
COLOR_NEUTRAL = "#374151"   # cinza — botões neutros
COLOR_WARN    = "#D97706"   # laranja — gerar resumo
COLOR_FILE    = "#6D28D9"   # roxo — processar arquivo


# =============================================================================
# Janela Principal
# =============================================================================

class MainWindow(ctk.CTk):
    """
    Janela principal da aplicação Fofoqueiro Profissional.

    Parâmetros
    ----------
    controller : AppController
        Controlador de negócios já instanciado.
    """

    def __init__(self, controller: AppController) -> None:
        super().__init__()

        self._ctrl = controller
        self._variaveis_config: Dict[str, ctk.CTkEntry] = {}
        self._caminho_arquivo: str = ""   # caminho selecionado pelo file picker

        # ------------------------------------------------------------------
        # Configuração da janela
        # ------------------------------------------------------------------
        self.title("Fofoqueiro Profissional")
        self.geometry("800x940")
        self.minsize(700, 750)
        self.resizable(True, True)

        # Grid principal: 1 coluna, 4 linhas
        # Pesos: log (row=2) recebe toda a expansão vertical
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0)   # superior  — fixo
        self.grid_rowconfigure(1, weight=0)   # central   — fixo
        self.grid_rowconfigure(2, weight=1)   # inferior  — EXPANDE
        self.grid_rowconfigure(3, weight=0)   # config    — fixo/compacto

        # ------------------------------------------------------------------
        # Construção das áreas
        # ------------------------------------------------------------------
        self._construir_area_superior()
        self._construir_area_central()
        self._construir_area_inferior()
        self._construir_area_configuracoes()

        # ------------------------------------------------------------------
        # Estado inicial dos botões
        # ------------------------------------------------------------------
        self._atualizar_botoes(AppState.IDLE)

        # ------------------------------------------------------------------
        # Carrega configurações no formulário
        # ------------------------------------------------------------------
        self._carregar_configuracoes()

        # ------------------------------------------------------------------
        # Hook de fechamento
        # ------------------------------------------------------------------
        self.protocol("WM_DELETE_WINDOW", self._ao_fechar)

    # ======================================================================
    # Construção da UI
    # ======================================================================

    # ------------------------------------------------------------------
    # Área Superior
    # ------------------------------------------------------------------

    def _construir_area_superior(self) -> None:
        """Cria o cabeçalho com título e label de status."""
        frame = ctk.CTkFrame(self, corner_radius=CORNER, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, PAD_SM))
        frame.grid_columnconfigure(0, weight=1)

        # Título
        ctk.CTkLabel(
            frame,
            text="🎙  Fofoqueiro Profissional",
            font=FONT_TITLE,
            anchor="center",
        ).grid(row=0, column=0, pady=(PAD, PAD_SM))

        # Separador visual
        ctk.CTkFrame(frame, height=2, fg_color=COLOR_ACCENT).grid(
            row=1, column=0, sticky="ew", padx=PAD * 2, pady=PAD_SM
        )

        # Label de status
        status_container = ctk.CTkFrame(frame, corner_radius=CORNER)
        status_container.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(PAD_SM, PAD))
        status_container.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            status_container,
            text="Status:",
            font=FONT_LABEL,
            anchor="w",
            width=60,
        ).grid(row=0, column=0, padx=(PAD, PAD_SM), pady=PAD_SM, sticky="w")

        self._label_status = ctk.CTkLabel(
            status_container,
            text="⏳ Aguardando...",
            font=FONT_STATUS,
            anchor="w",
            text_color=("gray70", "gray80"),
        )
        self._label_status.grid(row=0, column=1, padx=PAD_SM, pady=PAD_SM, sticky="ew")

    # ------------------------------------------------------------------
    # Área Central (botões mic + arquivo de áudio)
    # ------------------------------------------------------------------

    def _construir_area_central(self) -> None:
        """
        Cria os controles principais em dois grupos:
          - Grupo Microfone: Iniciar / Parar / Gerar Resumo / Abrir Pasta
          - Grupo Arquivo:   Seletor de arquivo + botão Processar
        """
        frame = ctk.CTkFrame(self, corner_radius=CORNER)
        frame.grid(row=1, column=0, sticky="ew", padx=PAD, pady=PAD_SM)
        frame.grid_columnconfigure((0, 1), weight=1)

        # ================================================================
        # Linha 0 — Divisor: Gravação via Microfone
        # ================================================================
        ctk.CTkLabel(
            frame,
            text="🎙  Gravação via Microfone",
            font=("Segoe UI", 11, "bold"),
            anchor="w",
            text_color=("gray60", "gray70"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=PAD, pady=(PAD, PAD_XS))

        # ---- Linha 1: Iniciar / Parar ----
        self._btn_iniciar = ctk.CTkButton(
            frame,
            text="▶  Iniciar Gravação",
            font=FONT_BUTTON,
            height=BTN_H,
            corner_radius=CORNER,
            fg_color=COLOR_START,
            hover_color="#15803D",
            command=self._ao_clicar_iniciar,
        )
        self._btn_iniciar.grid(row=1, column=0, padx=PAD, pady=(PAD_XS, PAD_SM), sticky="ew")

        self._btn_parar = ctk.CTkButton(
            frame,
            text="⏹  Parar Gravação",
            font=FONT_BUTTON,
            height=BTN_H,
            corner_radius=CORNER,
            fg_color=COLOR_STOP,
            hover_color="#B91C1C",
            command=self._ao_clicar_parar,
        )
        self._btn_parar.grid(row=1, column=1, padx=PAD, pady=(PAD_XS, PAD_SM), sticky="ew")

        # ---- Linha 2: Gerar Resumo / Abrir Pasta ----
        self._btn_resumo = ctk.CTkButton(
            frame,
            text="🤖  Gerar Resumo",
            font=FONT_BUTTON,
            height=BTN_H,
            corner_radius=CORNER,
            fg_color=COLOR_WARN,
            hover_color="#B45309",
            command=self._ao_clicar_resumo,
        )
        self._btn_resumo.grid(row=2, column=0, padx=PAD, pady=(0, PAD_SM), sticky="ew")

        self._btn_pasta = ctk.CTkButton(
            frame,
            text="📁  Abrir Pasta de Resumos",
            font=FONT_BUTTON,
            height=BTN_H,
            corner_radius=CORNER,
            fg_color=COLOR_NEUTRAL,
            hover_color="#4B5563",
            command=self._ao_clicar_pasta,
        )
        self._btn_pasta.grid(row=2, column=1, padx=PAD, pady=(0, PAD_SM), sticky="ew")

        # ================================================================
        # Separador horizontal
        # ================================================================
        ctk.CTkFrame(frame, height=1, fg_color=("gray75", "gray35")).grid(
            row=3, column=0, columnspan=2, sticky="ew", padx=PAD, pady=PAD_SM
        )

        # ================================================================
        # Linha 4 — Divisor: Processar Arquivo de Áudio
        # ================================================================
        ctk.CTkLabel(
            frame,
            text="📂  Processar Arquivo de Áudio",
            font=("Segoe UI", 11, "bold"),
            anchor="w",
            text_color=("gray60", "gray70"),
        ).grid(row=4, column=0, columnspan=2, sticky="w", padx=PAD, pady=(PAD_SM, PAD_XS))

        # ---- Linha 5: campo de caminho + botão selecionar ----
        row_arquivo = ctk.CTkFrame(frame, fg_color="transparent")
        row_arquivo.grid(row=5, column=0, columnspan=2, sticky="ew", padx=PAD, pady=(PAD_XS, PAD_SM))
        row_arquivo.grid_columnconfigure(0, weight=1)

        self._entry_arquivo = ctk.CTkEntry(
            row_arquivo,
            font=FONT_ENTRY,
            height=36,
            corner_radius=CORNER,
            placeholder_text="Selecione um arquivo de áudio (.mp3, .wav, .m4a, ...)",
        )
        self._entry_arquivo.grid(row=0, column=0, sticky="ew", padx=(0, PAD_SM))

        self._btn_selecionar = ctk.CTkButton(
            row_arquivo,
            text="📂  Selecionar",
            font=FONT_BUTTON,
            height=36,
            width=130,
            corner_radius=CORNER,
            fg_color=COLOR_NEUTRAL,
            hover_color="#4B5563",
            command=self._ao_selecionar_arquivo,
        )
        self._btn_selecionar.grid(row=0, column=1, sticky="e")

        # ---- Linha 6: botão Processar Arquivo ----
        self._btn_processar_arquivo = ctk.CTkButton(
            frame,
            text="⚙  Transcrever e Resumir Arquivo",
            font=FONT_BUTTON,
            height=BTN_H,
            corner_radius=CORNER,
            fg_color=COLOR_FILE,
            hover_color="#5B21B6",
            command=self._ao_clicar_processar_arquivo,
        )
        self._btn_processar_arquivo.grid(
            row=6, column=0, columnspan=2, padx=PAD, pady=(0, PAD), sticky="ew"
        )

    # ------------------------------------------------------------------
    # Área Inferior (progresso + log + timer)
    # ------------------------------------------------------------------

    def _construir_area_inferior(self) -> None:
        """Cria a barra de progresso, log em tempo real e timer de gravação."""
        frame = ctk.CTkFrame(self, corner_radius=CORNER)
        frame.grid(row=2, column=0, sticky="nsew", padx=PAD, pady=PAD_SM)
        frame.grid_columnconfigure(0, weight=1)
        # Log (row=3) recebe toda a expansão vertical dentro do frame
        frame.grid_rowconfigure(3, weight=1)

        # ---- Timer de gravação ----
        timer_row = ctk.CTkFrame(frame, fg_color="transparent")
        timer_row.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 0))
        timer_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            timer_row,
            text="⏱  Tempo de Gravação",
            font=FONT_LABEL,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        self._label_timer = ctk.CTkLabel(
            timer_row,
            text="00:00",
            font=FONT_TIMER,
            text_color=COLOR_ACCENT,
            anchor="e",
        )
        self._label_timer.grid(row=0, column=1, sticky="e")

        # ---- Barra de progresso ----
        self._progress_bar = ctk.CTkProgressBar(
            frame,
            height=10,
            corner_radius=5,
            progress_color=COLOR_ACCENT,
        )
        self._progress_bar.set(0)
        self._progress_bar.grid(
            row=1, column=0, sticky="ew", padx=PAD, pady=(PAD_SM, PAD)
        )

        # ---- Cabeçalho do log ----
        ctk.CTkLabel(
            frame,
            text="📋  Log",
            font=FONT_LABEL,
            anchor="w",
        ).grid(row=2, column=0, sticky="w", padx=PAD, pady=(0, PAD_SM))

        # ---- Log em tempo real (área expandida) ----
        self._log_textbox = ctk.CTkTextbox(
            frame,
            font=FONT_MONO,
            wrap="word",
            state="disabled",
            corner_radius=CORNER,
            activate_scrollbars=True,
        )
        self._log_textbox.grid(
            row=3, column=0, sticky="nsew", padx=PAD, pady=(0, PAD)
        )

    # ------------------------------------------------------------------
    # Área de Configurações (compacta — 3 colunas, padding reduzido)
    # ------------------------------------------------------------------

    def _construir_area_configuracoes(self) -> None:
        """Cria o formulário compacto de edição do .env."""
        frame_outer = ctk.CTkFrame(self, corner_radius=CORNER)
        frame_outer.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(PAD_SM, PAD))
        frame_outer.grid_columnconfigure(0, weight=1)

        # ---- Cabeçalho ----
        header = ctk.CTkFrame(frame_outer, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD_SM, PAD_XS))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="⚙  Configurações",
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        # Botão salvar inline no cabeçalho (economiza espaço vertical)
        self._btn_salvar_config = ctk.CTkButton(
            header,
            text="💾  Salvar",
            font=("Segoe UI", 11, "bold"),
            height=28,
            width=110,
            corner_radius=CORNER,
            fg_color=COLOR_ACCENT,
            hover_color="#2563EB",
            command=self._ao_salvar_configuracoes,
        )
        self._btn_salvar_config.grid(row=0, column=1, sticky="e")

        ctk.CTkFrame(frame_outer, height=1, fg_color=("gray75", "gray35")).grid(
            row=1, column=0, sticky="ew", padx=PAD
        )

        # ---- Grid de campos: 3 colunas de variáveis lado a lado ----
        frame_campos = ctk.CTkFrame(frame_outer, fg_color="transparent")
        frame_campos.grid(row=2, column=0, sticky="ew", padx=PAD_SM, pady=PAD_XS)

        num_colunas = 3
        # Colunas de entrada expandem igualmente
        frame_campos.grid_columnconfigure((0, 1, 2), weight=1)

        for idx, (chave, descricao) in enumerate(VARIAVEIS_GUI):
            col = idx % num_colunas
            linha_grid = idx // num_colunas

            container = ctk.CTkFrame(frame_campos, fg_color="transparent")
            container.grid(
                row=linha_grid, column=col,
                sticky="ew", padx=PAD_SM, pady=PAD_XS
            )
            container.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                container,
                text=descricao,
                font=FONT_SMALL,
                anchor="w",
            ).grid(row=0, column=0, sticky="w")

            entry = ctk.CTkEntry(
                container,
                font=FONT_SMALL,
                height=26,
                corner_radius=6,
                placeholder_text=chave,
            )
            entry.grid(row=1, column=0, sticky="ew", pady=(PAD_XS, 0))
            self._variaveis_config[chave] = entry

    # ======================================================================
    # Callbacks dos botões
    # ======================================================================

    def _ao_clicar_iniciar(self) -> None:
        self._ctrl.iniciar_gravacao()

    def _ao_clicar_parar(self) -> None:
        self._ctrl.parar_gravacao()

    def _ao_clicar_resumo(self) -> None:
        self._ctrl.gerar_resumo()

    def _ao_clicar_pasta(self) -> None:
        self._ctrl.abrir_pasta_resumos()

    def _ao_selecionar_arquivo(self) -> None:
        """Abre o diálogo de seleção de arquivo de áudio."""
        tipos = [
            ("Arquivos de áudio/vídeo",
             "*.mp3 *.wav *.m4a *.ogg *.oga *.opus *.flac *.aac *.wma *.aiff *.aif "
             "*.webm *.mp4 *.mkv *.mov *.avi"),
            ("Todos os arquivos", "*.*"),
        ]
        caminho = filedialog.askopenfilename(
            title="Selecionar arquivo de áudio",
            filetypes=tipos,
        )
        if caminho:
            self._caminho_arquivo = caminho
            self._entry_arquivo.delete(0, "end")
            self._entry_arquivo.insert(0, caminho)

    def _ao_clicar_processar_arquivo(self) -> None:
        """Lê o caminho do entry e dispara o processamento via controller."""
        caminho = self._entry_arquivo.get().strip()
        if not caminho:
            self._ctrl._on_log_raw(
                "Nenhum arquivo selecionado. "
                "Clique em 'Selecionar' ou cole o caminho no campo."
            )
            return
        self._ctrl.processar_arquivo_audio(caminho)

    def _ao_salvar_configuracoes(self) -> None:
        dados: Dict[str, str] = {}
        for chave, entry in self._variaveis_config.items():
            dados[chave] = entry.get().strip()
        self._ctrl.salvar_configuracoes(dados)

    def _ao_fechar(self) -> None:
        """Libera recursos e fecha a janela."""
        self._ctrl.liberar_recursos()
        self.destroy()

    # ======================================================================
    # Callbacks recebidos do AppController
    # ======================================================================

    def atualizar_estado(self, estado: AppState) -> None:
        """
        Atualiza o estado visual dos botões conforme o estado da aplicação.
        Thread-safe: deve ser chamado via after().
        """
        self._atualizar_botoes(estado)

    def adicionar_log(self, mensagem: str) -> None:
        """
        Adiciona uma linha ao log com autoscroll.
        Thread-safe: deve ser chamado via after().
        """
        self._log_textbox.configure(state="normal")
        self._log_textbox.insert("end", mensagem + "\n")
        self._log_textbox.configure(state="disabled")
        self._log_textbox.see("end")  # autoscroll

    def atualizar_status(self, texto: str) -> None:
        """Atualiza o label de status. Thread-safe via after()."""
        self._label_status.configure(text=texto)

    def atualizar_progresso(self, valor: float) -> None:
        """Atualiza a barra de progresso (0.0 a 1.0). Thread-safe via after()."""
        self._progress_bar.set(max(0.0, min(1.0, valor)))

    def atualizar_timer(self, tempo: str) -> None:
        """Atualiza o contador de gravação (ex: '01:23'). Thread-safe via after()."""
        self._label_timer.configure(text=tempo)

    # ======================================================================
    # Lógica interna de controle de botões
    # ======================================================================

    def _atualizar_botoes(self, estado: AppState) -> None:
        """
        Habilita/desabilita botões conforme o estado atual.

        Estado            | Iniciar | Parar | Resumo | Pasta | Arquivo | Processar
        ------------------|---------|-------|--------|-------|---------|----------
        IDLE              |   ✅    |  ❌   |  (*)   |  ✅   |   ✅    |   ✅
        RECORDING         |   ❌    |  ✅   |  ❌    |  ❌   |   ❌    |   ❌
        STOPPING          |   ❌    |  ❌   |  ❌    |  ❌   |   ❌    |   ❌
        TRANSCRIBING      |   ❌    |  ❌   |  ❌    |  ❌   |   ❌    |   ❌
        GENERATING_SUMMARY|   ❌    |  ❌   |  ❌    |  ❌   |   ❌    |   ❌
        FINISHED          |   ✅    |  ❌   |  ❌    |  ✅   |   ✅    |   ✅
        ERROR             |   ✅    |  ❌   |  (*)   |  ✅   |   ✅    |   ✅

        (*) Resumo: habilitado apenas se houver gravação de mic concluída.
        """
        gravacao_pronta = self._ctrl.gravacao_concluida
        livre = estado in (AppState.IDLE, AppState.FINISHED, AppState.ERROR)
        em_gravacao = estado == AppState.RECORDING

        configs = {
            "iniciar":   livre and estado != AppState.ERROR or estado == AppState.IDLE or estado == AppState.FINISHED,
            "parar":     em_gravacao,
            "resumo":    gravacao_pronta and livre,
            "pasta":     livre,
            "selecionar": livre,
            "processar": livre,
        }

        # Simplificação: qualquer estado livre habilita iniciar
        configs["iniciar"] = livre

        self._set_btn(self._btn_iniciar,           configs["iniciar"])
        self._set_btn(self._btn_parar,             configs["parar"])
        self._set_btn(self._btn_resumo,            configs["resumo"])
        self._set_btn(self._btn_pasta,             configs["pasta"])
        self._set_btn(self._btn_selecionar,        configs["selecionar"])
        self._set_btn(self._btn_processar_arquivo, configs["processar"])

    @staticmethod
    def _set_btn(btn: ctk.CTkButton, habilitado: bool) -> None:
        """Habilita ou desabilita um botão ajustando aparência."""
        btn.configure(state="normal" if habilitado else "disabled")

    # ======================================================================
    # Inicialização do formulário de configurações
    # ======================================================================

    def _carregar_configuracoes(self) -> None:
        """Preenche os campos de configuração com os valores do .env."""
        valores = self._ctrl.carregar_configuracoes()
        for chave, entry in self._variaveis_config.items():
            valor = valores.get(chave, "")
            entry.delete(0, "end")
            entry.insert(0, valor)
