# ♟ Chess960 — Fischer Random Chess Engine

> An AI-powered Chess960 (Fischer Random Chess) game engine built in Python, featuring Minimax search with Alpha-Beta Pruning, post-game analysis, and an interactive GUI.

![Python](https://img.shields.io/badge/Python-3.7+-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)
![AI](https://img.shields.io/badge/AI-Minimax%20%2B%20Alpha--Beta%20Pruning-orange)

---

## 📌 About

Chess960, also known as Fischer Random Chess, is a chess variant invented by World Champion Bobby Fischer. The back rank pieces are randomised across **960 possible starting positions**, eliminating memorised openings and forcing pure chess understanding.

This project implements a complete Chess960 engine with:
- A **graphical interface** built using Tkinter
- An **AI opponent** using Minimax with Alpha-Beta Pruning
- **Stockfish integration** (auto-downloaded on first run)
- A **post-game analysis system** that classifies every move

---

## 🚀 How to Run

### 1. Clone the repository
```bash
git clone https://github.com/firefox-1092/Chess960-Engine.git
cd Chess960-Engine
```

### 2. Install the dependency
```bash
pip install python-chess
```

### 3. Run the game
```bash
python main.py
```

> **Stockfish downloads automatically on first run** (~10 seconds). No manual installation needed.

---

## 🎮 How to Play

| Action | How |
|---|---|
| Select a piece | Click on it |
| Move a piece | Click the highlighted square |
| Drag and drop | Click and drag to destination |
| Undo move | Click **↩ Undo Move** |
| New game | Click **⟳ New Chess960 Game** |
| Flip board | Click **⊞ Flip Board** |
| Resign | Click **🏳 Resign** |
| Analyse game | Click **📊 Analyse Game** after game ends |
| Save game | Click **💾 Save PGN** |

---

## 🧠 AI Techniques Used

| Technique | Description |
|---|---|
| **Minimax Algorithm** | Searches the game tree to a configurable depth, assuming both sides play optimally |
| **Alpha-Beta Pruning** | Eliminates provably suboptimal branches, roughly doubling search depth efficiency |
| **Move Ordering (MVV-LVA)** | Evaluates captures first to maximise pruning effectiveness |
| **Piece-Square Tables** | 64-value positional bonus per piece type to reward good placement |
| **Stockfish UCI** | Industrial-strength engine integrated via python-chess protocol |

---

## 📊 Analysis System

After a game ends, click **📊 Analyse Game** to get:

- **Move-by-move evaluation graph** with turning points highlighted
- **Move quality classification** for every move:

| Symbol | Class | Threshold |
|---|---|---|
| 📖 | Opening | First 5 moves |
| ! 🌟 | Great | < 20cp loss |
| ✓ | Excellent | < 80cp loss |
| (none) | Good | < 200cp loss |
| ?! ⚠ | Inaccuracy | < 400cp loss |
| ? ❌ | Mistake | < 800cp loss |
| ?? 💥 | Blunder | ≥ 800cp loss |

- **Top 3 engine continuation lines** per position
- **Accuracy percentage** for both players
- **Full move statistics** breakdown

---

## 🗂 Project Structure

```
Chess960-Engine/
├── main.py          ← Entry point — launches GUI or CLI
├── engine.py        ← Chess960 board, Minimax AI, Stockfish wrapper
├── ui.py            ← Tkinter GUI, board rendering, analysis panel
├── analysis.py      ← Post-game move classification and PGN export
└── requirements.txt
```

---

## ⚙ System Requirements

| Component | Minimum |
|---|---|
| Processor | Intel Core i3 or equivalent |
| RAM | 2 GB |
| Storage | 50 MB free space |
| Display | 1024×768 or higher |
| Python | 3.7 or higher |
| OS | Windows 7 / Linux / macOS 10.12+ |

---

## 📦 Dependencies

```
python-chess
tkinter (included with Python)
```

Install with:
```bash
pip install python-chess
```

---

## ♟ Chess960 Rules

- The back rank is **randomly arranged** across 960 possible positions
- **Bishops must be on opposite colours**
- **King must be between both rooks** (required for castling)
- All other rules are identical to standard chess
- Standard chess is position **SP-518**

---

## 🖥 Command Line Options

```bash
python main.py                    # Launch GUI (default)
python main.py --cli              # Text-based CLI mode
python main.py --position 518     # Start at standard chess position
python main.py --depth 4          # Set AI search depth (1-5)
```

---

## 👨‍💻 Developer

**P Jayanth Jadav**  
Department of Computer Science and Engineering  
Nitte Meenakshi Institute of Technology  
Course: Artificial Intelligence and Machine Learning (22CS63A)

---

## 📄 License

This project is open source under the MIT License.
