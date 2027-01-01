const UI = {
    // ── Cached DOM refs ──

    gameContent: () => document.getElementById("game-content"),
    chatMessages: () => document.getElementById("chat-messages"),
    phaseBadge: () => document.getElementById("phase-badge"),
    timerEl: () => document.getElementById("timer"),
    gameIdEl: () => document.getElementById("game-id-display"),

    // ── Lobby ──

    renderLobby(data) {
        this.gameIdEl().textContent = data.game_id;
        const container = this.gameContent();

        let html = "";

        if (state.isHost) {
            html += `
                <div class="lobby-settings">
                    <h3>Game Settings</h3>
                    <div class="settings-grid">
                        <div class="form-group">
                            <label>Undercovers</label>
                            <input type="number" id="setting-undercover" min="0" max="10"
                                value="${data.settings.num_undercover}"
                                onchange="updateSettings('num_undercover', this.value)">
                        </div>
                        <div class="form-group">
                            <label>Mr. Whites</label>
                            <input type="number" id="setting-mrwhite" min="0" max="10"
                                value="${data.settings.num_mr_white}"
                                onchange="updateSettings('num_mr_white', this.value)">
                        </div>
                        <div class="form-group">
                            <label>Vote Type</label>
                            <select id="setting-votetype"
                                onchange="updateSettings('vote_type', this.value)">
                                <option value="simultaneous" ${data.settings.vote_type === "simultaneous" ? "selected" : ""}>Simultaneous</option>
                                <option value="sequential" ${data.settings.vote_type === "sequential" ? "selected" : ""}>Sequential</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label>Turn Timer (sec)</label>
                            <input type="number" id="setting-turntimer" min="0" max="300"
                                value="${data.settings.turn_timer || ""}"
                                placeholder="Off"
                                onchange="updateSettings('turn_timer', this.value)">
                        </div>
                        <div class="form-group">
                            <label>Discussion Timer (sec)</label>
                            <input type="number" id="setting-disctimer" min="0" max="600"
                                value="${data.settings.discussion_timer || ""}"
                                placeholder="Off"
                                onchange="updateSettings('discussion_timer', this.value)">
                        </div>
                    </div>
                </div>`;
        } else {
            html += `
                <div class="lobby-settings">
                    <h3>Game Settings</h3>
                    <div style="color: var(--text-muted); font-size: 0.85rem;">
                        Undercovers: ${data.settings.num_undercover} ·
                        Mr. Whites: ${data.settings.num_mr_white} ·
                        Voting: ${data.settings.vote_type} ·
                        Turn Timer: ${data.settings.turn_timer || "Off"} ·
                        Discussion Timer: ${data.settings.discussion_timer || "Off"}
                    </div>
                </div>`;
        }

        html += `<h3 style="margin-bottom: 8px; font-size: 0.9rem; color: var(--text-muted); text-transform: uppercase;">Players (${data.players.length})</h3>`;
        html += `<ul class="player-list">`;
        for (const p of data.players) {
            const hostBadge = p.is_host ? `<span class="host-badge">Host</span>` : "";
            const disconnected = !p.is_connected ? " disconnected" : "";
            const kickBtn = state.isHost && !p.is_host
                ? `<button class="btn btn-secondary btn-small" onclick="kickPlayer('${escapeHtml(p.name)}')">Kick</button>`
                : "";
            html += `<li class="${disconnected}">${escapeHtml(p.name)} ${hostBadge} ${kickBtn}</li>`;
        }
        html += `</ul>`;

        if (state.isHost) {
            html += `<button class="btn btn-primary" style="margin-top: 16px;" onclick="startGame()">Start Game</button>`;
        } else {
            html += `<p class="status-msg">Waiting for host to start the game...</p>`;
        }

        container.innerHTML = html;
    },

    // ── Role Banner ──

    renderRoleBanner() {
        const banner = document.getElementById("role-banner");
        if (!banner) return;

        let label, wordDisplay;
        if (state.role === Role.MR_WHITE) {
            label = "Mr. White";
            wordDisplay = "You have no word. Bluff!";
        } else if (state.role === Role.UNDERCOVER) {
            label = "Undercover";
            wordDisplay = state.word;
        } else {
            label = "Civilian";
            wordDisplay = state.word;
        }

        banner.className = `role-banner ${state.role}`;
        banner.innerHTML = `
            <div class="role-header">
                <span>${label}</span>
                <button class="btn btn-secondary btn-small role-toggle" onclick="UI.toggleRoleBanner()">Hide</button>
            </div>
            <div class="role-word" id="role-word-display">${escapeHtml(wordDisplay)}</div>`;
        banner.style.display = "block";
        state.roleHidden = false;
    },

    toggleRoleBanner() {
        const wordEl = document.getElementById("role-word-display");
        const btn = document.querySelector(".role-toggle");
        if (!wordEl || !btn) return;

        state.roleHidden = !state.roleHidden;
        if (state.roleHidden) {
            wordEl.dataset.originalText = wordEl.textContent;
            wordEl.textContent = "••••••••";
            wordEl.classList.add("hidden-word");
            btn.textContent = "Show";
        } else {
            wordEl.textContent = wordEl.dataset.originalText;
            wordEl.classList.remove("hidden-word");
            btn.textContent = "Hide";
        }
    },

    // ── Clue Phase ──

    renderCluePhase(round) {
        const container = this.gameContent();
        let html = "";

        if (round) {
            html += `<h3 style="margin-bottom: 12px; color: var(--text-muted); font-size: 0.85rem; text-transform: uppercase;">Round ${round} — Clue Phase</h3>`;
        }

        html += `<ul class="turn-list" id="turn-list">`;
        for (const name of state.turnOrder) {
            html += `<li id="turn-${this._slugify(name)}"><span>${escapeHtml(name)}</span><span class="clue-text" id="clue-${this._slugify(name)}"></span></li>`;
        }
        html += `</ul>`;

        html += `<div id="clue-input-container"></div>`;
        html += `<div id="timer" style="text-align: center; margin-top: 12px; display: none;"></div>`;

        container.innerHTML = html;

        for (const entry of state.clueHistory) {
            this._markClueInTurnList(entry.player_name, entry.clue);
        }
    },

    updateCurrentTurn(playerName) {
        document.querySelectorAll(".turn-list li").forEach(li => li.classList.remove("active"));
        const el = document.getElementById(`turn-${this._slugify(playerName)}`);
        if (el) el.classList.add("active");

        const container = document.getElementById("clue-input-container");
        if (!container) return;

        if (playerName === state.playerName && state.isAlive) {
            container.innerHTML = `
                <div class="clue-input-area">
                    <input type="text" id="clue-input" placeholder="Enter your clue..." maxlength="100" autocomplete="off">
                    <button class="btn btn-primary" onclick="submitClue()">Submit</button>
                </div>`;
            const input = document.getElementById("clue-input");
            input.focus();
            input.addEventListener("keydown", (e) => {
                if (e.key === "Enter") submitClue();
            });
        } else {
            container.innerHTML = `<p class="status-msg">Waiting for ${escapeHtml(playerName)} to submit a clue...</p>`;
        }
    },

    addClueEntry(data) {
        this._markClueInTurnList(data.player_name, data.clue);
    },

    _markClueInTurnList(playerName, clue) {
        const clueEl = document.getElementById(`clue-${this._slugify(playerName)}`);
        if (clueEl) clueEl.textContent = `"${clue}"`;
        const turnEl = document.getElementById(`turn-${this._slugify(playerName)}`);
        if (turnEl) {
            turnEl.classList.remove("active");
            turnEl.classList.add("done");
        }
    },

    // ── Discussion Phase ──

    renderDiscussionPhase() {
        const container = this.gameContent();
        let html = `
            <div class="status-msg">
                <h3 style="margin-bottom: 8px;">Discussion Phase</h3>
                <p>Use the chat to discuss who you suspect.</p>
                <div id="timer" style="margin-top: 12px; display: none;"></div>
            </div>`;

        html += this._renderClueHistorySummary();

        if (state.isHost) {
            html += `<button class="btn btn-primary" style="margin-top: 16px;" onclick="endDiscussion()">End Discussion → Vote</button>`;
        } else {
            html += `<p class="status-msg">Waiting for host to end discussion...</p>`;
        }

        container.innerHTML = html;
    },

    // ── Voting Phase ──

    renderVotingPhase(voteType, revote) {
        const container = this.gameContent();
        let html = "";

        if (revote) {
            html += `<div class="error-msg" style="margin-bottom: 12px;">Vote was tied! Revote in progress.</div>`;
        }

        html += `<h3 style="margin-bottom: 12px; color: var(--text-muted); font-size: 0.85rem; text-transform: uppercase;">Vote to Eliminate</h3>`;

        if (!state.isAlive) {
            html += `<p class="status-msg">You are eliminated. Watching the vote...<span class="spectator-badge">Spectating</span></p>`;
        }

        html += `<ul class="vote-list" id="vote-list">`;
        for (const p of state.players) {
            if (!p.is_alive) continue;
            if (p.name === state.playerName) continue;
            html += `<li data-name="${escapeHtml(p.name)}" onclick="castVote('${escapeHtml(p.name)}')">${escapeHtml(p.name)}</li>`;
        }
        html += `</ul>`;

        if (state.isAlive) {
            html += `<button class="btn btn-primary" id="confirm-vote-btn" style="margin-top: 12px;" onclick="confirmVote()" disabled>Confirm Vote</button>`;
        }

        html += `<div class="vote-tally" id="vote-tally"></div>`;

        container.innerHTML = html;
    },

    highlightVoteTarget(targetName) {
        document.querySelectorAll(".vote-list li").forEach(li => li.classList.remove("selected"));
        const li = document.querySelector(`.vote-list li[data-name="${CSS.escape(targetName)}"]`);
        if (li) li.classList.add("selected");
        const btn = document.getElementById("confirm-vote-btn");
        if (btn) btn.disabled = false;
    },

    updateVoteProgress(voted, total) {
        let el = document.getElementById("vote-progress");
        if (!el) {
            const tally = document.getElementById("vote-tally");
            if (!tally) return;
            el = document.createElement("div");
            el.id = "vote-progress";
            el.style.cssText = "text-align: center; margin-top: 12px; color: var(--text-muted); font-size: 0.85rem;";
            tally.parentNode.insertBefore(el, tally);
        }
        el.textContent = `${voted} of ${total} players have voted`;
    },

    disableVoting() {
        document.querySelectorAll(".vote-list li").forEach(li => {
            li.style.pointerEvents = "none";
            li.style.opacity = "0.5";
        });
        const btn = document.getElementById("confirm-vote-btn");
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Vote cast. Waiting...";
        }
    },

    addVoteCast(voterName, targetName) {
        const tally = document.getElementById("vote-tally");
        if (!tally) return;
        tally.innerHTML += `<div class="vote-row"><span>${escapeHtml(voterName)}</span><span>→ ${escapeHtml(targetName)}</span></div>`;
    },

    renderVoteResult(data) {
        const container = this.gameContent();
        let html = `<h3 style="margin-bottom: 12px; color: var(--text-muted); font-size: 0.85rem; text-transform: uppercase;">Vote Results</h3>`;

        html += `<div class="vote-tally">`;
        for (const [voter, target] of Object.entries(data.votes)) {
            html += `<div class="vote-row"><span>${escapeHtml(voter)}</span><span>→ ${escapeHtml(target)}</span></div>`;
        }
        html += `</div>`;

        if (data.tied) {
            const names = data.tied_players.map(p => escapeHtml(p.name)).join(", ");
            html += `<div class="error-msg" style="margin-top: 12px;">Tie between: ${names}</div>`;
        } else if (data.eliminated) {
            html += `
                <div style="text-align: center; margin-top: 16px;">
                    <p style="font-size: 1.1rem; font-weight: 600;">${escapeHtml(data.eliminated.name)} was eliminated</p>
                    <p style="color: var(--text-muted);">They were <strong>${escapeHtml(data.eliminated.role.replace("_", " "))}</strong></p>
                </div>`;

            if (data.eliminated.name === state.playerName) {
                state.isAlive = false;
            }
        }

        container.innerHTML = html;
    },

    // ── Mr. White Guess ──

    renderMrWhiteGuessPhase() {
        const container = this.gameContent();
        let html = `<div class="guess-area">`;

        if (state.role === Role.MR_WHITE && state.isAlive === false) {
            html += `
                <h3>You've been caught!</h3>
                <p style="color: var(--text-muted); margin-bottom: 12px;">Guess the Civilian word to win.</p>
                <div class="clue-input-area">
                    <input type="text" id="guess-input" placeholder="Your guess..." maxlength="50" autocomplete="off">
                    <button class="btn btn-primary" onclick="submitMrWhiteGuess()">Guess</button>
                </div>`;
        } else {
            html += `
                <h3>Mr. White is Guessing...</h3>
                <p style="color: var(--text-muted);">Waiting for Mr. White to guess the Civilian word.</p>`;
        }

        html += `</div>`;
        container.innerHTML = html;

        const input = document.getElementById("guess-input");
        if (input) {
            input.focus();
            input.addEventListener("keydown", (e) => {
                if (e.key === "Enter") submitMrWhiteGuess();
            });
        }
    },

    showMrWhiteGuessInput() {
        this.renderMrWhiteGuessPhase();
    },

    renderMrWhiteResult(data) {
        const container = this.gameContent();
        let html = `<div class="guess-area">`;

        if (data.correct) {
            html += `
                <h3 style="color: var(--success);">Mr. White guessed correctly!</h3>
                <p style="font-size: 1.2rem; margin-top: 8px;">"${escapeHtml(data.guess)}"</p>`;
        } else {
            html += `
                <h3>Mr. White guessed wrong!</h3>
                <p style="color: var(--text-muted); margin-top: 8px;">Guessed: "${escapeHtml(data.guess)}"</p>`;
        }

        html += `</div>`;
        container.innerHTML = html;
    },

    // ── Game Over ──

    renderGameOver(data) {
        const container = this.gameContent();
        const winnerLabels = {
            civilians: "Civilians Win!",
            undercover: "Undercover Wins!",
            mr_white: "Mr. White Wins!",
        };

        let html = `<div class="game-over">`;
        html += `<div class="winner-text">${winnerLabels[data.winner] || data.winner}</div>`;
        html += `<div class="word-reveal">Civilian word: <strong>${escapeHtml(data.word_pair.civilian)}</strong> · Undercover word: <strong>${escapeHtml(data.word_pair.undercover)}</strong></div>`;

        html += `<ul class="final-players">`;
        for (const p of data.players) {
            const eliminated = p.is_alive ? "" : " eliminated";
            const roleLabel = p.role.replace("_", " ");
            const wordText = p.word ? ` — "${escapeHtml(p.word)}"` : " — no word";
            html += `<li class="${eliminated}"><span>${escapeHtml(p.name)}</span><span>${roleLabel}${wordText}</span></li>`;
        }
        html += `</ul>`;

        if (state.isHost) {
            html += `<button class="btn btn-primary" style="margin-top: 20px; max-width: 300px;" onclick="newGame()">New Game</button>`;
        }

        html += `</div>`;
        container.innerHTML = html;
    },

    // ── Chat ──

    loadChatHistory(messages) {
        const container = this.chatMessages();
        container.innerHTML = "";
        for (const msg of messages) {
            this._appendChatMsg(msg);
        }
        this._scrollChat();
    },

    addChatMessage(data) {
        this._appendChatMsg(data);
        this._scrollChat();
    },

    addSystemChat(text) {
        this._appendChatMsg({
            player_name: "System",
            message: text,
            type: "system",
        });
        this._scrollChat();
    },

    _appendChatMsg(msg) {
        const container = this.chatMessages();
        const div = document.createElement("div");
        const isSystem = msg.type === "system";
        div.className = `chat-msg${isSystem ? " system" : ""}`;
        div.innerHTML = `<span class="chat-name">${escapeHtml(msg.player_name)}:</span> ${escapeHtml(msg.message)}`;
        container.appendChild(div);
    },

    _scrollChat() {
        const container = this.chatMessages();
        container.scrollTop = container.scrollHeight;
    },

    // ── Timer ──

    updateTimer(seconds) {
        const el = document.getElementById("timer");
        if (!el) return;
        el.style.display = "block";
        el.className = `timer${seconds <= 10 ? " urgent" : ""}`;
        const mins = Math.floor(seconds / 60);
        const secs = seconds % 60;
        el.textContent = mins > 0 ? `${mins}:${String(secs).padStart(2, "0")}` : `${secs}s`;
    },

    hideTimer() {
        const el = document.getElementById("timer");
        if (el) el.style.display = "none";
    },

    // ── Phase Badge ──

    updatePhaseBadge(phase) {
        const el = this.phaseBadge();
        if (!el) return;
        const labels = {
            lobby: "Lobby",
            clue: "Clue Phase",
            discussion: "Discussion",
            voting: "Voting",
            mr_white_guess: "Mr. White Guess",
            finished: "Game Over",
        };
        el.textContent = labels[phase] || phase;
    },

    // ── Errors ──

    showError(msg) {
        let el = document.getElementById("game-error");
        if (!el) {
            el = document.createElement("div");
            el.id = "game-error";
            const content = this.gameContent();
            content.insertBefore(el, content.firstChild);
        }
        el.className = "error-msg";
        el.textContent = msg;
        setTimeout(() => { if (el) el.remove(); }, 5000);
    },

    // ── Clue History Summary ──

    _renderClueHistorySummary() {
        if (state.clueHistory.length === 0) return "";
        let html = `<div class="clue-history"><h3>Clues This Game</h3>`;
        for (const entry of state.clueHistory) {
            html += `<div class="clue-entry"><span class="player-name">${escapeHtml(entry.player_name)}</span><span class="clue-text">"${escapeHtml(entry.clue)}"</span></div>`;
        }
        html += `</div>`;
        return html;
    },

    // ── Helpers ──

    _slugify(name) {
        return name.replace(/[^a-zA-Z0-9]/g, "-").toLowerCase();
    },
};
