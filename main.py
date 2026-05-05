"""
main.py
Chess960 (Fischer Random Chess) Engine — Entry Point.

Usage:
    python main.py                     # Launch GUI
    python main.py --cli               # Text-based CLI mode
    python main.py --position 518      # Start with specific Chess960 position
    python main.py --depth 4           # Set AI depth (minimax fallback)
    python main.py --no-stockfish      # Disable Stockfish, use built-in minimax only
"""

import sys
import argparse


def launch_gui(position_id=None, depth=3, use_stockfish=True):
    """Launch the Tkinter GUI application."""
    try:
        import tkinter as tk
    except ImportError:
        print("ERROR: Tkinter is not available. Install it with:")
        print("  Ubuntu/Debian: sudo apt-get install python3-tk")
        print("  macOS:         brew install python-tk")
        sys.exit(1)

    from ui import Chess960App

    root = tk.Tk()
    root.configure(bg="#1E1E2E")

    app = Chess960App(root)

    # Apply CLI overrides after init
    if position_id is not None:
        from engine import new_chess960_board
        app.board, app.position_id = new_chess960_board(position_id)
        app.board_history = [app.board.copy()]
        app._draw_board()
        app.pos_label.config(text=f"Position SP-{app.position_id}  ({app.position_id}/960)")

    if depth != 3:
        app.ai_depth_var.set(depth)

    if not use_stockfish:
        app.use_stockfish_var.set(False)

    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


def launch_cli(position_id=None, depth=3, use_stockfish=True):
    """
    Text-based CLI mode: Human (White) vs AI (Black).
    Human enters moves in UCI format (e.g. e2e4) or SAN (e.g. e4).
    """
    import chess
    from engine import AIPlayer, new_chess960_board
    from analysis import analyze_game, print_analysis, save_pgn

    print("\n" + "=" * 60)
    print("  CHESS960 — FISCHER RANDOM CHESS ENGINE  (CLI MODE)")
    print("=" * 60)

    board, pos_id = new_chess960_board(position_id)
    print(f"\n  Starting Position: SP-{pos_id}")
    print(f"  FEN: {board.fen()}\n")

    ai = AIPlayer(depth=depth, stockfish_depth=10, use_stockfish=use_stockfish)
    print(f"  AI Engine: {ai.get_engine_name()}")
    print("  You play as: White")
    print("  Enter moves in UCI (e2e4) or SAN (e4) format. Type 'quit' to exit.\n")

    board_history = [board.copy()]
    move_list = []
    move_sans = []

    PIECE_STR = {
        chess.PAWN: "P", chess.KNIGHT: "N", chess.BISHOP: "B",
        chess.ROOK: "R", chess.QUEEN: "Q", chess.KING: "K",
    }

    def print_board(b):
        print()
        print("    a b c d e f g h")
        print("  +" + "-" * 17 + "+")
        for rank in range(7, -1, -1):
            row = f"{rank + 1} | "
            for file_ in range(8):
                sq = chess.square(file_, rank)
                p = b.piece_at(sq)
                if p is None:
                    row += ". "
                else:
                    sym = PIECE_STR.get(p.piece_type, "?")
                    row += (sym if p.color == chess.WHITE else sym.lower()) + " "
            row += f"| {rank + 1}"
            print(row)
        print("  +" + "-" * 17 + "+")
        print("    a b c d e f g h")
        print()

    def parse_move(board, text):
        text = text.strip()
        # Try UCI
        try:
            m = chess.Move.from_uci(text)
            if m in board.legal_moves:
                return m
        except (ValueError, AssertionError):
            pass
        # Try SAN
        try:
            m = board.parse_san(text)
            if m in board.legal_moves:
                return m
        except (ValueError, chess.InvalidMoveError, chess.IllegalMoveError,
                chess.AmbiguousMoveError):
            pass
        return None

    move_num = 1
    while not board.is_game_over():
        print_board(board)

        if board.is_check():
            print(f"  *** {'White' if board.turn == chess.WHITE else 'Black'} IS IN CHECK! ***\n")

        if board.turn == chess.WHITE:
            # Human move
            while True:
                try:
                    raw = input(f"  Move {move_num} (White): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\n  Game interrupted.")
                    break
                if raw.lower() in ("quit", "exit", "q"):
                    print("  Goodbye!")
                    ai.quit()
                    return
                if raw.lower() == "moves":
                    legal = [board.san(m) for m in board.legal_moves]
                    print(f"  Legal moves: {', '.join(sorted(legal))}")
                    continue
                move = parse_move(board, raw)
                if move:
                    san = board.san(move)
                    board_history.append(board.copy())
                    board.push(move)
                    move_list.append(move)
                    move_sans.append(san)
                    print(f"  → {san}")
                    break
                else:
                    print(f"  Invalid move '{raw}'. Try again (or type 'moves' to see legal moves).")
        else:
            # AI move
            print(f"  Move {move_num} (Black — AI thinking...)", end="", flush=True)
            ai_move = ai.get_best_move(board)
            if ai_move is None:
                print("\n  AI has no moves.")
                break
            san = board.san(ai_move)
            board_history.append(board.copy())
            board.push(ai_move)
            move_list.append(ai_move)
            move_sans.append(san)
            print(f"\r  Move {move_num} (Black): {san}          ")
            move_num += 1

        if board.turn == chess.BLACK:
            move_num += 1

    # Game over
    print_board(board)
    outcome = board.outcome()
    print("\n" + "=" * 60)
    if outcome:
        if outcome.winner == chess.WHITE:
            print("  RESULT: White wins!")
        elif outcome.winner == chess.BLACK:
            print("  RESULT: Black wins!")
        else:
            print(f"  RESULT: Draw ({outcome.termination.name})")
    else:
        print(f"  RESULT: {board.result()}")
    print("=" * 60)

    # Move summary
    print("\n  Move History:")
    for i in range(0, len(move_sans), 2):
        w = move_sans[i]
        b = move_sans[i + 1] if i + 1 < len(move_sans) else ""
        print(f"  {i//2+1:>3}. {w:<10} {b}")

    # Post-game analysis
    do_analysis = input("\n  Run post-game analysis? (y/N): ").strip().lower()
    if do_analysis == "y":
        print("\n  Analysing game...")
        sf = ai.stockfish if ai else None
        result = analyze_game(
            board_history=board_history[:-1],
            moves=move_list,
            move_sans=move_sans,
            stockfish=sf if (sf and sf.engine) else None,
            on_progress=lambda c, t: print(f"  Analysing move {c}/{t}...", end="\r"),
        )
        print("\n")
        print_analysis(result)

    # Save PGN
    do_pgn = input("  Save game as PGN? (y/N): ").strip().lower()
    if do_pgn == "y":
        fname = f"chess960_SP{pos_id}.pgn"
        save_pgn(board=board, moves=move_list, move_sans=move_sans,
                 position_id=pos_id, filename=fname)

    ai.quit()


def main():
    parser = argparse.ArgumentParser(
        description="Chess960 (Fischer Random Chess) Engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                    Launch GUI (default)
  python main.py --cli              Text CLI mode
  python main.py --position 518     Start at standard Chess position (SP-518)
  python main.py --depth 4          Set AI depth (minimax fallback)
  python main.py --no-stockfish     Use built-in minimax only
        """
    )
    parser.add_argument("--cli",          action="store_true",  help="Use text CLI instead of GUI")
    parser.add_argument("--position",     type=int, default=None, metavar="N",
                        help="Chess960 position number 0–959")
    parser.add_argument("--depth",        type=int, default=3,  help="Minimax search depth (default: 3)")
    parser.add_argument("--no-stockfish", action="store_true",  help="Disable Stockfish integration")

    args = parser.parse_args()

    # Dependency check
    try:
        import chess
    except ImportError:
        print("ERROR: python-chess is not installed.")
        print("  Install it with: pip install python-chess")
        sys.exit(1)

    use_sf = not args.no_stockfish

    if args.cli:
        launch_cli(position_id=args.position, depth=args.depth, use_stockfish=use_sf)
    else:
        launch_gui(position_id=args.position, depth=args.depth, use_stockfish=use_sf)


if __name__ == "__main__":
    main()