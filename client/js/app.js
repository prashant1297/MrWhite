const socket = io();

const state = {
    gameId: null,
    playerName: null,
    token: null,
    isHost: false,
    role: null,
    word: null,
    phase: GamePhase.LOBBY,
    isAlive: true,
    turnOrder: [],
    currentTurn: null,
    clueHistory: [],
    players: [],
    settings: {},
    selectedVoteTarget: null,
    timer: null,
    timerInterval: null,
};

function init() {
    const pathParts = window.location.pathname.split("/");
    state.gameId = pathParts[pathParts.length - 1].toUpperCase();
    state.token = sessionStorage.getItem("mr_white_token");
    state.playerName = sessionStorage.getItem("mr_white_name");
    state.isHost = sessionStorage.getItem("mr_white_host") === "true";

    if (!state.gameId || !state.playerName) {
        window.location.href = "/";
        return;
    }

    setupSocketListeners();
    setupUIListeners();

    socket.emit(ClientEvent.JOIN_GAME, {
        game_id: state.gameId,
        player_name: state.playerName,
        token: state.token,
    });
}

// ── Socket Listeners ──

function setupSocketListeners() {
    socket.on(ServerEvent.JOIN_SUCCESS, (data) => {
        state.token = data.token;
        state.playerName = data.player_name;
        state.isHost = data.is_host;
        sessionStorage.setItem("mr_white_token", data.token);
    });

    socket.on(ServerEvent.LOBBY_UPDATE, (data) => {
        state.players = data.players;
        state.settings = data.settings;
        UI.renderLobby(data);
    });

    socket.on(ServerEvent.GAME_START, (data) => {
        state.role = data.role;
        state.word = data.word;
        state.turnOrder = data.turn_order;
        state.isAlive = true;
        state.clueHistory = [];
        UI.renderRoleBanner();
    });

    socket.on(ServerEvent.PHASE_CHANGE, (data) => {
        state.phase = data.phase;
        clearTimer();

        switch (data.phase) {
            case GamePhase.CLUE:
                UI.renderCluePhase(data.round);
                break;
            case GamePhase.DISCUSSION:
                UI.renderDiscussionPhase();
                if (data.timer) startTimer(data.timer, () => {});
                break;
            case GamePhase.VOTING:
                state.selectedVoteTarget = null;
                UI.renderVotingPhase(data.vote_type, data.revote);
                break;
            case GamePhase.MR_WHITE_GUESS:
                UI.renderMrWhiteGuessPhase();
                break;
            case GamePhase.LOBBY:
                state.role = null;
                state.word = null;
                state.clueHistory = [];
                state.turnOrder = [];
                break;
        }

        UI.updatePhaseBadge(data.phase);
    });

    socket.on(ServerEvent.TURN_UPDATE, (data) => {
        state.currentTurn = data.current_player;
        clearTimer();
        if (data.timer) {
            startTimer(data.timer, () => {});
        }
        if (data.current_voter) {
            UI.updateCurrentVoter(data.current_voter);
        } else {
            UI.updateCurrentTurn(data.current_player);
        }
    });

    socket.on(ServerEvent.CLUE_SUBMITTED, (data) => {
        state.clueHistory.push(data);
        UI.addClueEntry(data);
    });

    socket.on(ServerEvent.VOTE_CAST, (data) => {
        UI.addVoteCast(data.voter_name, data.target_name);
    });

    socket.on("vote_progress", (data) => {
        UI.updateVoteProgress(data.voted, data.total);
    });

    socket.on(ServerEvent.VOTE_RESULT, (data) => {
        if (data.eliminated) {
            const p = state.players.find(p => p.name === data.eliminated.name);
            if (p) p.is_alive = false;
            if (data.eliminated.name === state.playerName) {
                state.isAlive = false;
            }
        }
        UI.renderVoteResult(data);
    });

    socket.on(ServerEvent.MR_WHITE_PROMPT, () => {
        UI.showMrWhiteGuessInput();
    });

    socket.on(ServerEvent.MR_WHITE_RESULT, (data) => {
        UI.renderMrWhiteResult(data);
    });

    socket.on(ServerEvent.GAME_OVER, (data) => {
        state.phase = GamePhase.FINISHED;
        state.isAlive = false;
        UI.renderGameOver(data);
        UI.updatePhaseBadge(GamePhase.FINISHED);
    });

    socket.on(ServerEvent.CHAT_HISTORY, (data) => {
        UI.loadChatHistory(data.messages);
    });

    socket.on(ServerEvent.CHAT_MESSAGE, (data) => {
        UI.addChatMessage(data);
    });

    socket.on(ServerEvent.PLAYER_DISCONNECTED, (data) => {
        UI.addSystemChat(`${data.player_name} disconnected`);
    });

    socket.on(ServerEvent.PLAYER_RECONNECTED, (data) => {
        UI.addSystemChat(`${data.player_name} reconnected`);
    });

    socket.on(ServerEvent.ERROR, (data) => {
        UI.showError(data.message);
    });

    socket.on("disconnect", () => {
        UI.showError("Connection lost. Reconnecting...");
    });

    socket.on("connect", () => {
        if (state.token && state.gameId) {
            socket.emit(ClientEvent.JOIN_GAME, {
                game_id: state.gameId,
                player_name: state.playerName,
                token: state.token,
            });
        }
    });
}

// ── UI Event Listeners ──

function setupUIListeners() {
    document.getElementById("chat-input").addEventListener("keydown", (e) => {
        if (e.key === "Enter") sendChat();
    });
    document.getElementById("chat-send-btn").addEventListener("click", sendChat);
}

// ── Actions ──

function sendChat() {
    const input = document.getElementById("chat-input");
    const message = input.value.trim();
    if (!message) return;
    socket.emit(ClientEvent.SEND_CHAT, { message });
    input.value = "";
    input.focus();
}

function submitClue() {
    const input = document.getElementById("clue-input");
    const clue = input.value.trim();
    if (!clue) return;
    socket.emit(ClientEvent.SUBMIT_CLUE, { clue });
    input.value = "";
    input.disabled = true;
}

function castVote(targetName) {
    state.selectedVoteTarget = targetName;
    UI.highlightVoteTarget(targetName);
}

function confirmVote() {
    if (!state.selectedVoteTarget) return;
    socket.emit(ClientEvent.CAST_VOTE, { target_name: state.selectedVoteTarget });
    state.selectedVoteTarget = null;
    UI.disableVoting();
}

function submitMrWhiteGuess() {
    const input = document.getElementById("guess-input");
    const guess = input.value.trim();
    if (!guess) return;
    socket.emit(ClientEvent.MR_WHITE_GUESS, { guess });
    input.disabled = true;
}

function startGame() {
    socket.emit(ClientEvent.START_GAME, {});
}

function endDiscussion() {
    socket.emit(ClientEvent.END_DISCUSSION, {});
}

function updateSettings(key, value) {
    socket.emit(ClientEvent.UPDATE_SETTINGS, { [key]: value });
}

function kickPlayer(targetName) {
    socket.emit(ClientEvent.KICK_PLAYER, { target_name: targetName });
}

function newGame() {
    socket.emit(ClientEvent.NEW_GAME, {});
}

// ── Timer ──

function startTimer(seconds, onExpire) {
    state.timer = seconds;
    UI.updateTimer(seconds);
    state.timerInterval = setInterval(() => {
        state.timer--;
        UI.updateTimer(state.timer);
        if (state.timer <= 0) {
            clearTimer();
            onExpire();
        }
    }, 1000);
}

function clearTimer() {
    if (state.timerInterval) {
        clearInterval(state.timerInterval);
        state.timerInterval = null;
    }
    state.timer = null;
    UI.hideTimer();
}

// ── Utility ──

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// ── Init ──

document.addEventListener("DOMContentLoaded", init);
