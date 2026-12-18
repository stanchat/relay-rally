"""Replay both Relay Rally modes in an existing Chromium browser on loopback."""

import argparse
import functools
import hashlib
import json
import statistics
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


GAME = Path(__file__).resolve().parent / "game"
PAIRS = 20


class GameFiles(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start(pilot, mode, seed):
    pilot.evaluate("seed => window.replaySeed = seed", seed)
    pilot.locator(f"#{mode}").click()
    expect(pilot.locator("#progress")).to_have_text("Call 1 of 3")
    expect(pilot.locator("#feedback")).to_have_text("")
    expect(pilot.locator("#timer")).to_have_text("24 seconds")
    expect(pilot.locator("#pilot-title")).to_be_focused()


def reset(pilot, coach, control="next"):
    pilot.locator(f"#{control}").click()
    expect(pilot.locator("#desk-title")).to_be_focused()
    expect(pilot.locator("#score")).to_have_text("")
    expect(pilot.locator("#feedback")).to_have_text("")
    expect(pilot.locator("#pilot-clue")).to_have_text("")
    expect(pilot.locator("#coach-summary")).to_have_text("")
    expect(coach.locator("#coach-message")).to_have_text("Waiting for pilot to start.")
    expect(coach.locator("#coach-clue")).to_have_text("")
    expect(coach.locator("#coach-proposal")).to_have_text("")
    expect(coach.locator("#coach-actions")).to_be_hidden()


def play(pilot, coach, mode, seed):
    start_time = time.perf_counter()
    start(pilot, mode, seed)
    clues = []
    for call in range(1, 4):
        expect(coach.locator("#coach-message")).to_have_text(f"Call {call} of 3")
        clue = coach.locator("#coach-clue").inner_text()
        clues.append(clue)
        if mode == "split":
            expect(pilot.locator("#pilot-clue")).to_be_hidden()
            expect(pilot.locator("#pilot-clue")).to_have_text("")
        else:
            expect(pilot.locator("#pilot-clue")).to_have_text(clue)
            expect(pilot.locator("#pilot-clue")).to_be_visible()
            clue = pilot.locator("#pilot-clue").inner_text()
        pilot.get_by_role("button", name=clue, exact=True).click()
        if mode == "split":
            expect(pilot.locator("#progress")).to_have_text(f"Call {call} of 3")
            expect(pilot.locator("#feedback")).to_have_text(f"Proposed {clue}. Waiting for coach.")
            expect(coach.locator("#coach-proposal")).to_have_text(f"Pilot proposes: {clue}")
            expect(coach.locator("#coach-correct")).to_be_hidden()
            coach.get_by_role("button", name="Confirm gate", exact=True).click()
        else:
            expect(coach.locator("#coach-actions")).to_be_hidden()
        if call == 1:
            reply = "Coach confirmed. Gate cleared" if mode == "split" else "Gate cleared"
            expect(pilot.locator("#feedback")).to_have_text(f"Call 1: {reply}.")
            first = time.perf_counter() - start_time
    expect(pilot.locator("#score")).to_have_text("3 / 3 gates cleared")
    if mode == "split":
        expect(pilot.locator("#coach-summary")).to_have_text("3 confirmed · 0 corrected")
    else:
        expect(pilot.locator("#coach-summary")).to_be_hidden()
    elapsed = time.perf_counter() - start_time
    reset(pilot, coach)
    assert len(set(clues)) == 3
    return clues, first, elapsed


def test_edges(pilot, coach):
    start(pilot, "split", 123)
    expect(coach.locator("#coach-message")).to_have_text("Call 1 of 3")
    coach.evaluate("""() => channel.addEventListener('message', ({ data }) => {
      if (data.proposal) window.replayProposal = data.proposal.id;
    })""")
    pilot.locator("#pilot-title").press("Tab")
    expect(pilot.get_by_role("button", name="High Ring", exact=True)).to_be_focused()
    first = coach.locator("#coach-clue").inner_text()
    wrong = "Low Kite" if first == "High Ring" else "High Ring"
    pilot.get_by_role("button", name=wrong, exact=True).press("Enter")
    expect(pilot.locator("#feedback")).to_be_focused()
    expect(pilot.locator("[data-gate]:disabled")).to_have_count(4)
    expect(coach.locator("#coach-proposal")).to_have_text(f"Pilot proposes: {wrong}")
    expect(coach.locator("#coach-confirm")).to_be_hidden()
    first_proposal = coach.evaluate("window.replayProposal")
    coach.get_by_role("button", name="Send correction", exact=True).press("Enter")
    expect(pilot.locator("#feedback")).to_have_text("Call 1: Coach corrected. Gate cleared.")
    expect(pilot.locator("#progress")).to_be_focused()

    for call in (2, 3):
        expect(coach.locator("#coach-message")).to_have_text(f"Call {call} of 3")
        clue = coach.locator("#coach-clue").inner_text()
        pilot.get_by_role("button", name=clue, exact=True).click()
        expect(coach.locator("#coach-proposal")).to_have_text(f"Pilot proposes: {clue}")
        if call == 2:
            coach.evaluate("""oldId => {
              channel.postMessage({ type: 'coach-decision', proposalId: oldId, action: 'confirm' });
              channel.postMessage({ type: 'coach-decision', proposalId: window.replayProposal, action: 'correct' });
            }""", first_proposal)
        coach.get_by_role("button", name="Confirm gate", exact=True).click()
    expect(pilot.locator("#score")).to_have_text("3 / 3 gates cleared")
    expect(pilot.locator("#coach-summary")).to_have_text("2 confirmed · 1 corrected")
    reset(pilot, coach)

    start(pilot, "split", 123)
    pilot.get_by_role("button", name=first, exact=True).click()
    expect(coach.locator("#coach-proposal")).to_have_text(f"Pilot proposes: {first}")
    cancelled_proposal = coach.evaluate("window.replayProposal")
    reset(pilot, coach, "cancel")

    start(pilot, "split", 123)
    pilot.get_by_role("button", name=first, exact=True).click()
    expect(coach.locator("#coach-proposal")).to_have_text(f"Pilot proposes: {first}")
    coach.evaluate("proposalId => channel.postMessage({type: 'coach-decision', proposalId, action: 'confirm'})",
                   cancelled_proposal)
    coach.close()
    expect(pilot.locator("#coach-rejoin")).to_be_visible()
    expect(pilot.locator("#progress")).to_have_text("Call 1 of 3")
    with pilot.expect_popup() as popup:
        pilot.get_by_role("link", name="Reopen coach screen").click()
    coach = popup.value
    pilot.bring_to_front()
    expect(coach.locator("#coach-proposal")).to_have_text(f"Pilot proposes: {first}")
    expect(pilot.locator("#coach-rejoin")).to_be_hidden()
    coach.get_by_role("button", name="Confirm gate", exact=True).click()
    expect(pilot.locator("#progress")).to_have_text("Call 2 of 3")
    reset(pilot, coach, "cancel")

    # The shared-clue control remains a playable solo mode, including wrong answers.
    coach.close()
    expect(pilot.locator("#split")).to_be_disabled()
    start(pilot, "shared", 123)
    pilot.get_by_role("button", name=wrong, exact=True).click()
    expect(pilot.locator("#feedback")).to_have_text("Call 1: Wrong gate.")
    pilot.locator("#cancel").click()
    with pilot.expect_popup() as popup:
        pilot.get_by_role("link", name="Open coach screen").click()
    coach = popup.value
    pilot.bring_to_front()
    expect(pilot.locator("#split")).to_be_enabled()
    return coach


def run(browser, origin):
    context = browser.new_context(viewport={"width": 320, "height": 800}, reduced_motion="reduce")
    context.set_default_timeout(5_000)
    attempts_outside_origin = []
    errors = []

    def loopback_only(route):
        if route.request.url.startswith(origin + "/"):
            route.continue_()
        else:
            attempts_outside_origin.append(route.request.url)
            route.abort()

    context.route("**/*", loopback_only)
    context.on("weberror", lambda error: errors.append(str(error.error)))
    context.add_init_script("""
      Math.random = () => {
        window.replaySeed = (1664525 * window.replaySeed + 1013904223) >>> 0;
        return window.replaySeed / 4294967296;
      };
    """)
    pilot = context.new_page()
    pilot.goto(origin)
    expect(pilot.get_by_text("Coach calls two words. Pilot proposes a gate. Coach confirms or corrects.")).to_be_visible()
    expect(pilot.locator("#split")).to_be_disabled()
    with pilot.expect_popup() as popup:
        pilot.get_by_role("link", name="Open coach screen").click()
    coach = popup.value
    pilot.bring_to_front()
    expect(pilot.locator("#split")).to_be_enabled()

    times = {mode: [] for mode in ["split", "shared"]}
    for index in range(PAIRS):
        seed = (index + 1) * 1013904223 % 2**32
        order = ("split", "shared") if index % 2 == 0 else ("shared", "split")
        decks = []
        for mode in order:
            try:
                deck, first, elapsed = play(pilot, coach, mode, seed)
            except Exception as error:
                raise RuntimeError(f"Replay failed on pair {index + 1}, {mode}, seed {seed}") from error
            decks.append(deck)
            times[mode].append((first, elapsed))
        assert decks[0] == decks[1]

    coach = test_edges(pilot, coach)
    start_time = time.perf_counter()
    start(pilot, "split", 456)
    expect(coach.locator("#coach-clue")).to_be_visible()
    clue = coach.locator("#coach-clue").inner_text()
    pilot.get_by_role("button", name=clue, exact=True).click()
    expect(coach.locator("#coach-confirm")).to_be_visible()
    for page in (pilot, coach):
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    expect(pilot.locator("#result-title")).to_have_text("Time’s up", timeout=26_000)
    timeout = time.perf_counter() - start_time
    assert 24 <= timeout < 26, timeout
    expect(pilot.locator("#score")).to_have_text("0 / 3 gates cleared")
    expect(pilot.locator("#summary")).to_have_text("0 of 3 calls answered.")
    expect(pilot.locator("#coach-summary")).to_have_text("0 confirmed · 0 corrected")
    reset(pilot, coach)
    assert not attempts_outside_origin, attempts_outside_origin
    assert not errors, errors
    context.close()
    return {
        "browser": browser.version,
        "matched_decks": PAIRS,
        "runs": {
            mode: {
                "first_call_cleared": len(samples),
                "completed_3_of_3_with_clean_reset": len(samples),
                "median_first_call_wall_seconds": round(statistics.median(s[0] for s in samples), 3),
                "median_complete_wall_seconds": round(statistics.median(s[1] for s in samples), 3),
                "max_complete_wall_seconds": round(max(s[1] for s in samples), 3),
            }
            for mode, samples in times.items()
        },
        "narrow_viewport_width_px": 320,
        "edge_checks": ["keyboard", "wrong gate and coach correction", "stale and mismatched decisions",
                        "reset with proposal pending", "coach close and rejoin with proposal pending",
                        "solo shared-clue wrong gate", "timeout with proposal pending"],
        "timeout_wall_seconds": round(timeout, 3),
        "off_origin_requests": len(attempts_outside_origin),
        "javascript_errors": len(errors),
        "sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(GAME.iterdir()) if path.is_file()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", help="Path to an existing Chrome or Edge executable")
    args = parser.parse_args()
    handler = functools.partial(GameFiles, directory=str(GAME))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as playwright:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = playwright.chromium.launch(executable_path=args.browser)
            try:
                receipt = run(browser, f"http://127.0.0.1:{server.server_port}")
            finally:
                browser.close()
        finally:
            server.shutdown()
            thread.join()
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
