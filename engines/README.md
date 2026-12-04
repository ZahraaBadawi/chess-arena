# engines/ — optional Stockfish binary

Chess Arena works WITHOUT Stockfish (it falls back to the educational Minimax engine).
To enable Stockfish:

1. Download it from https://stockfishchess.org/download/ (GPL-3.0).
2. Windows: put `stockfish.exe` in this folder. Linux/macOS: put the `stockfish` binary here (chmod +x) or install it (`sudo apt install stockfish`).
3. Or set `STOCKFISH_PATH` in `.env`.

The search order is: STOCKFISH_PATH → this folder → system PATH.
If you distribute the desktop app WITH Stockfish, keep its license file (COPYING) here and a link to its source code.
