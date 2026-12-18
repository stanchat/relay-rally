# Relay Rally

**Two players. Three calls. 24 seconds.** Relay Rally is a browser arcade game for an esports booth. It turns a team skill—making and acknowledging a short callout—into a round fans can play while waiting in line.

## Play at the booth

1. Open the game in desktop Chrome or Edge. Use **Open coach screen** to open the second window. Put it on another display or angle it away from the pilot. Keep both windows in the same browser profile on one computer.
2. Choose **Start two-player run**. The coach reads the two-word clue aloud; the pilot picks the gate with that label. The coach presses **Confirm gate** for a match or **Send correction** for a miss. Both clear the gate, but the run report records them separately. Try to clear all three with zero corrections before time runs out.
3. Choose **Reset for next team**. The coach window stays open and clears its last clue. If it closes during play, the pilot can reopen it with the current call and proposal intact.

**Playing alone?** Choose **Start shared-clue run**. The clue appears on the pilot screen and a gate scores immediately. Use mouse, touch, or Tab and Enter; each gate has a text label and a shape. Two-player mode uses a spoken clue, while shared-clue mode can be played quietly. No player data or scores are saved.

## Run on your computer

From the repository root, use Python 3's built-in static server:

```sh
python -m http.server 8765 --bind 127.0.0.1 --directory game
```

Visit `http://127.0.0.1:8765/` and stop the server with Ctrl+C. The game works over HTTPS or on loopback, with no build step, package install, third-party requests, or Wi-Fi required for the loopback setup.

## Method and tooling

The pilot window owns the 24-second clock and score. A lobby-specific `BroadcastChannel` sends the clue to the coach window and returns the reply. Each proposal has a separate ID, so a late response cannot resolve the next call. Shared-clue mode uses the same gates, clock and deck generation with direct scoring.

The two-way proposal, confirmation and correction flow was edited and saved in **PyCharm 2026.3.1 (build 263.8311.194)**. The Chrome replay ran from PyCharm’s integrated terminal. The build completed **80 scripted rounds** with clean resets: 20 matched decks in each mode in each of Chrome and Edge. Additional checks covered keyboard input, correction, stale replies, coach rejoin and timeout with a pending proposal. These are software checks; first-time player preference and event throughput have not been measured.

To rerun the checks with Python and Playwright 1.64.1 installed, pass the path to an existing Chrome or Edge executable:

```sh
python replay.py "/path/to/browser"
```

## License

[MIT](LICENSE).
