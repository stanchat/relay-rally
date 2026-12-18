"use strict";

const find = (id) => document.getElementById(id);
const coachId = new URLSearchParams(location.hash.slice(1)).get("coach");
const lobbyId = coachId || crypto.randomUUID();
const channel = new BroadcastChannel(`relay-rally-${lobbyId}`);

if (coachId) {
  runCoachDesk();
} else {
  runPilotDesk();
}

function runCoachDesk() {
  find("desk").hidden = true;
  find("coach").hidden = false;
  document.title = "Coach | Relay Rally";

  const message = find("coach-message");
  const clue = find("coach-clue");
  const proposal = find("coach-proposal");
  const actions = find("coach-actions");
  const confirm = find("coach-confirm");
  const correct = find("coach-correct");
  let proposalId = null;

  channel.onmessage = ({ data }) => {
    if (data.type !== "coach-view") return;
    const restoreFocus = actions.contains(document.activeElement);
    message.textContent = data.message;
    clue.textContent = data.clue;
    clue.hidden = !data.clue;
    proposalId = data.proposal?.id ?? null;
    proposal.textContent = data.proposal ? `Pilot proposes: ${data.proposal.gate}` : "";
    proposal.hidden = actions.hidden = !data.proposal;
    confirm.hidden = data.proposal?.gate !== data.clue;
    correct.hidden = !confirm.hidden;
    confirm.disabled = correct.disabled = false;
    if (restoreFocus && actions.hidden) message.focus();
  };

  function respond(action) {
    if (proposalId === null) return;
    channel.postMessage({ type: "coach-decision", proposalId, action });
    proposalId = null;
    confirm.disabled = correct.disabled = true;
    message.focus();
  }

  confirm.addEventListener("click", () => respond("confirm"));
  correct.addEventListener("click", () => respond("correct"));
  window.addEventListener("pageshow", () => channel.postMessage({ type: "coach-ready" }));
  window.addEventListener("pagehide", () => channel.postMessage({ type: "coach-closed" }));
}

function runPilotDesk() {
  const CALLS = 3;
  const SECONDS = 24;
  const gates = [...document.querySelectorAll("[data-gate]")];
  const link = find("coach-link");
  const rejoin = find("coach-rejoin");
  const split = find("split");
  const progress = find("progress");
  const feedback = find("feedback");
  let run = null;
  let timer = null;
  let proposalId = 0;
  let coachView = { type: "coach-view", message: "Waiting for pilot to start.", clue: "" };

  for (const coachLink of [link, rejoin]) {
    coachLink.href = `#coach=${lobbyId}`;
    coachLink.target = `relay-coach-${lobbyId}`;
    coachLink.addEventListener("click", (event) => {
      const coachWindow = window.open(coachLink.href, coachLink.target, "popup,width=720,height=600");
      if (coachWindow) event.preventDefault();
    });
  }
  channel.onmessage = ({ data }) => {
    if (data.type === "coach-ready") {
      split.disabled = false;
      rejoin.hidden = true;
      find("connection").textContent = "Coach connected. Keep the coach screen separate from the pilot.";
      channel.postMessage(coachView);
    } else if (data.type === "coach-closed") {
      split.disabled = true;
      rejoin.hidden = !run || run.shared;
      find("connection").textContent = "Coach screen closed. Shared-clue mode also works solo.";
    } else if (data.type === "coach-decision") {
      resolveProposal(data);
    }
  };
  window.addEventListener("pagehide", () => sendCoach("Pilot desk closed. Reopen the coach screen from the pilot desk."));

  function sendCoach(message, clue = "", proposal = null) {
    coachView = { type: "coach-view", message, clue, proposal };
    channel.postMessage(coachView);
  }

  function show(stage, focusId) {
    for (const section of ["desk", "pilot", "result"]) {
      find(section).hidden = section !== stage;
    }
    find(focusId).focus();
  }

  function start(shared) {
    const choices = gates.map((button) => button.dataset.gate);
    const deck = Array.from({ length: CALLS }, () => {
      const index = Math.floor(Math.random() * choices.length);
      return choices.splice(index, 1)[0];
    });
    run = { shared, deck, answered: 0, correct: 0, corrections: 0, proposal: null, start: performance.now() };
    feedback.textContent = "";
    find("pilot-instruction").textContent = shared
      ? "Pick the gate that matches the clue. You can play this mode solo."
      : "Listen for the coach’s two words. Pick a gate, then wait for the reply.";
    tick();
    nextCall();
    show("pilot", "pilot-title");
    timer = setInterval(tick, 100);
  }

  function nextCall() {
    const clue = run.deck[run.answered];
    progress.textContent = `Call ${run.answered + 1} of ${CALLS}`;
    find("pilot-clue").textContent = run.shared ? clue : "";
    find("pilot-clue").hidden = !run.shared;
    gates.forEach((button) => { button.disabled = false; });
    sendCoach(progress.textContent, clue);
  }

  function resolveProposal({ proposalId, action }) {
    if (!run?.proposal || run.proposal.id !== proposalId || !tick()) return;
    const matched = run.proposal.gate === run.deck[run.answered];
    if (action !== (matched ? "confirm" : "correct")) return;

    run.proposal = null;
    run.corrections += Number(!matched);
    finishCall(true, matched ? "Coach confirmed. Gate cleared" : "Coach corrected. Gate cleared");
    if (run) progress.focus();
  }

  function finishCall(cleared, message) {
    run.answered += 1;
    run.correct += Number(cleared);
    feedback.textContent = `Call ${run.answered}: ${message}.`;
    if (run.answered === CALLS) finish("Run complete");
    else nextCall();
  }

  function tick() {
    const remaining = SECONDS - (performance.now() - run.start) / 1000;
    if (remaining <= 0) {
      finish("Time’s up");
      return false;
    }
    const label = find("timer");
    label.textContent = `${Math.ceil(remaining)} seconds`;
    label.classList.toggle("ending", remaining <= 5);
    return true;
  }

  function finish(title) {
    clearInterval(timer);
    find("result-title").textContent = title;
    find("score").textContent = `${run.correct} / ${CALLS} gates cleared`;
    find("summary").textContent = `${run.answered} of ${CALLS} calls answered.`;
    const summary = find("coach-summary");
    summary.hidden = run.shared;
    summary.textContent = run.shared ? "" : `${run.answered - run.corrections} confirmed · ${run.corrections} corrected`;
    find("pilot-clue").textContent = "";
    rejoin.hidden = true;
    run = null;
    sendCoach(title + ". Wait for the next team.");
    show("result", "result-title");
  }

  function reset() {
    clearInterval(timer);
    run = null;
    for (const id of ["progress", "pilot-clue", "feedback", "result-title", "score", "summary", "coach-summary"]) {
      find(id).textContent = "";
    }
    find("pilot-clue").hidden = true;
    find("coach-summary").hidden = true;
    rejoin.hidden = true;
    find("timer").classList.remove("ending");
    find("timer").textContent = `${SECONDS} seconds`;
    sendCoach("Waiting for pilot to start.");
    show("desk", "desk-title");
  }

  split.addEventListener("click", () => start(false));
  find("shared").addEventListener("click", () => start(true));
  find("cancel").addEventListener("click", reset);
  find("next").addEventListener("click", reset);
  for (const button of gates) {
    button.addEventListener("click", () => {
      if (!run || run.proposal || !tick()) return;
      const gate = button.dataset.gate;
      const clue = run.deck[run.answered];
      if (run.shared) {
        const matched = gate === clue;
        finishCall(matched, matched ? "Gate cleared" : "Wrong gate");
        return;
      }
      run.proposal = { id: ++proposalId, gate };
      feedback.textContent = `Proposed ${gate}. Waiting for coach.`;
      feedback.focus();
      gates.forEach((gateButton) => { gateButton.disabled = true; });
      sendCoach(progress.textContent, clue, run.proposal);
    });
  }
}
