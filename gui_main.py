"""
=============================================================================
Fofoqueiro Profissional — Entrypoint da Interface Gráfica
=============================================================================
Execute este arquivo para abrir a interface desktop:

    python gui_main.py

A interface CLI continua disponível via:

    python main.py --mic
    python main.py ARQUIVO_AUDIO

Autor  : Engenheiro Sênior Python/IA
Versão : 1.0.0
=============================================================================
"""

from __future__ import annotations

import sys
from pathlib import Path

# Garante que o diretório raiz do projeto está no path de importação
_RAIZ = Path(__file__).parent.resolve()
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))


def main() -> None:
    """Inicializa o controlador e abre a janela principal."""

    # Importações tardias — evita erros de importação antes do path estar certo
    from dotenv import load_dotenv
    load_dotenv()

    from controllers.app_controller import AppController
    from ui.main_window import MainWindow

    # A janela é criada primeiro para que possamos usar o seu método after()
    # como mecanismo thread-safe de schedule.
    janela: MainWindow

    def schedule(func):
        """Thread-safe bridge: agenda func no loop principal do Tkinter."""
        janela.after(0, func)

    controlador = AppController(
        schedule_ui_update=schedule,
        on_state_change=lambda estado: janela.after(0, lambda: janela.atualizar_estado(estado)),
        on_log=lambda msg: janela.after(0, lambda m=msg: janela.adicionar_log(m)),
        on_status=lambda txt: janela.after(0, lambda t=txt: janela.atualizar_status(t)),
        on_progress=lambda v: janela.after(0, lambda val=v: janela.atualizar_progresso(val)),
        on_tick=lambda t: janela.after(0, lambda tempo=t: janela.atualizar_timer(tempo)),
    )

    janela = MainWindow(controller=controlador)
    janela.mainloop()


if __name__ == "__main__":
    main()
