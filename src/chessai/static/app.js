import {Chessboard, INPUT_EVENT_TYPE, POINTER_EVENTS} from "./vendor/cm-chessboard/src/Chessboard.js"
import {Arrows, ARROW_TYPE} from "./vendor/cm-chessboard/src/extensions/arrows/Arrows.js"
import {Markers, MARKER_TYPE} from "./vendor/cm-chessboard/src/extensions/markers/Markers.js"
import {PromotionDialog} from "./vendor/cm-chessboard/src/extensions/promotion-dialog/PromotionDialog.js"

const $ = id => document.getElementById(id)
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
const ASSETS = "vendor/cm-chessboard/assets/"

// --- State -------------------------------------------------------------------

const saved = JSON.parse(localStorage.getItem("chessai") || "null")
let game = saved || {start: START, moves: [], student: "white", level: "Club", coach: true}
let position = null   // what /api/position says about the game
let line = null       // the line being played back: {frames, index, timer}
let editing = false
let busy = false      // the tutor is thinking, so moves are locked
let task = 0          // goes up when the user moves on, so that late answers are dropped

const board = new Chessboard($("board"), {
    position: game.start,
    assetsUrl: ASSETS,
    style: {pieces: {file: "pieces/standard.svg"}, animationDuration: 250},
    extensions: [{class: Arrows}, {class: Markers, props: {autoMarkers: null}}, {class: PromotionDialog}],
})

async function api(path, body) {
    const response = await fetch(`api/${path}`, body && {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
    }).catch(() => { throw new Error("chessai has stopped. Start it again in the terminal.") })
    const data = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Check the terminal.")
    return data
}

/** Run a job, show any error, and ignore it if the user has moved on since. */
async function run(job) {
    const mine = ++task
    const current = () => mine === task
    $("error").hidden = true
    try {
        await job(current)
    } catch (error) {
        if (!current()) return
        setBusy(false)
        $("error").textContent = error.message
        $("error").hidden = false
    }
}

// --- The game ----------------------------------------------------------------

const played = () => ({start: game.start, moves: game.moves})
const studentsTurn = () => game.student === "both" || game.student === position.turn

async function refresh(current = () => true) {
    const fresh = await api("position", played())
    if (!current()) return
    position = fresh
    localStorage.setItem("chessai", JSON.stringify(game))
    drawGame()
}

function drawGame() {
    board.setPosition(position.fen, true)
    drawMarks(game.moves.at(-1), [])
    if (position.check) board.addMarker(MARKER_TYPE.circleDanger, position.check)
    drawHistory()
    drawStatus()
}

function drawStatus(text) {
    $("status").textContent = text || position.over || (
        game.student === "both" ? `${position.turn === "white" ? "White" : "Black"} to move`
        : !$("decision").hidden && !$("lesson").hidden ? "Take it back, or play on?"
        : studentsTurn() ? "Your move" : "The tutor's move")
    $("hint").disabled = busy || editing || !!position.over || !studentsTurn()
    $("actions").hidden = editing
    $("undo").disabled = editing || !game.moves.length
    $("review").disabled = busy || editing || !game.moves.length
    allowMoves()
}

function setBusy(on, text) {
    busy = on
    drawStatus(on ? text : undefined)
}

function drawHistory() {
    $("history").replaceChildren(...position.history.map((move, index) => {
        const item = document.createElement("li")
        if (move.white || index === 0) item.append(element("span", `${move.number}${move.white ? "." : "..."}`))
        const button = element("button", move.san)
        button.title = "Explain this move"
        button.onclick = () => explainPast(index)
        item.append(button)
        return item
    }))
}

async function studentMoves(move) {
    await run(async current => {
        const before = played()
        before.moves = [...game.moves]
        game.moves.push(move)
        hideLesson()
        await refresh(current)
        if (!current()) return
        if (game.coach) {
            setBusy(true, "Checking your move…")
            const lesson = await api("analyze", {...before, move})
            if (!current()) return
            setBusy(false)
            const bad = ["mistake", "blunder"].includes(lesson.label)
            const pause = bad && game.student !== "both"
            showLesson(lesson, pause)
            if (bad || lesson.label === "inaccuracy") putIntoWords(lesson, current)
            if (pause) return
        }
        await tutorMoves(current)
    })
}

async function tutorMoves(current) {
    if (position.over || studentsTurn()) return
    setBusy(true, "The tutor is thinking…")
    const {move} = await api("reply", {...played(), level: game.level})
    if (!current()) return
    game.moves.push(move)
    busy = false
    await refresh(current)
}

function takeBack() {
    leaveLine()
    busy = false
    run(async current => {
        // Go back to the student's own previous turn, not to the tutor's.
        game.moves.pop()
        if (game.student !== "both") {
            const whiteStarts = game.start.split(" ")[1] === "w"
            const turn = () => (game.moves.length % 2 === 0) === whiteStarts ? "white" : "black"
            if (turn() !== game.student && game.moves.length) game.moves.pop()
        }
        hideLesson()
        await refresh(current)
        await tutorMoves(current)
    })
}

function startGame(next) {
    leaveLine()
    busy = false
    game = {...game, ...next}
    turnBoard()
    hideLesson()
    drawChance(null)
    return run(async current => {
        await refresh(current)
        if (current()) await tutorMoves(current)
    })
}

// --- Lessons -----------------------------------------------------------------

const TITLES = {
    best: ["is the best move", "good"],
    good: ["is a good move", "good"],
    inaccuracy: ["is a bit inaccurate", "warn"],
    mistake: ["is a mistake", "bad"],
    blunder: ["is a blunder", "bad"],
}

function showLesson(lesson, pause = false) {
    $("moments").hidden = true
    $("lesson").hidden = false
    $("decision").hidden = !pause
    drawStatus()
    const [words, tone] = TITLES[lesson.label] || ["is best here", "good"]
    $("lesson-title").textContent = `${(lesson.played || lesson.lines[0]).move} ${words}`
    $("lesson-title").className = tone
    setText(lesson.plain)
    $("lesson-source").textContent = ""
    drawChance((lesson.played || lesson.lines[0]).white_chance)

    const choices = lesson.lines.map((option, index) => [option, index ? "Another option" : "Best"])
    if (lesson.played && lesson.label !== "best") choices.unshift([lesson.played, "Your move"])
    $("lines").replaceChildren(...choices.map(([option, role]) => {
        const button = element("button")
        button.append(element("b", option.move), element("span", `${role} · ${option.verdict}`))
        button.onclick = () => {
            $("lines").querySelectorAll(".on").forEach(other => other.classList.remove("on"))
            button.classList.add("on")
            playLine(option.frames)
        }
        return button
    }))
}

/** Swap the plain facts for the model's wording once it is ready. */
async function putIntoWords(lesson, current) {
    $("lesson-source").textContent = "Putting it into words…"
    const {text, problem} = await api("explain", {brief: lesson.brief}).catch(error => ({problem: error.message}))
    if (!current()) return
    if (text) {
        setText(text)
        const facts = element("details")
        facts.append(element("summary", "The checked facts behind this"), ...paragraphs(lesson.plain))
        $("lesson-text").append(facts)
    }
    $("lesson-source").textContent = problem ? `Showing the plain facts. ${problem}` : ""
}

function hideLesson() {
    $("lesson").hidden = true
    $("decision").hidden = true
    $("moments").hidden = true
}

function suggest() {
    leaveLine()
    return run(async current => {
        setBusy(true, "Looking for the best move…")
        const lesson = await api("analyze", played())
        if (!current()) return
        setBusy(false)
        showLesson(lesson)
        await putIntoWords(lesson, current)
    })
}

function explainPast(index) {
    if (editing) return
    leaveLine()
    busy = false
    return run(async current => {
        setBusy(true, `Looking at ${position.history[index].san}…`)
        const lesson = await api("analyze", {
            start: game.start, moves: game.moves.slice(0, index), move: game.moves[index],
        })
        if (!current()) return
        setBusy(false)
        showLesson(lesson)
        playLine(lesson.played.frames, false)
        await putIntoWords(lesson, current)
    }).then(resumeTutor)
}

/** Looking at an old move may have interrupted the tutor's turn. */
function resumeTutor() {
    if (!busy && !line && !editing && $("decision").hidden && !studentsTurn()) run(tutorMoves)
}

function reviewGame() {
    leaveLine()
    return run(async current => {
        setBusy(true, "Reviewing your game…")
        const students = game.student === "both" ? ["white", "black"] : [game.student]
        const found = []
        for (const student of students) found.push(...(await api("review", {...played(), student})).moments)
        if (!current()) return
        setBusy(false)
        hideLesson()
        $("moments").hidden = false
        found.sort((a, b) => b.drop - a.drop)
        $("moment-list").replaceChildren(...found.slice(0, 3).map(moment => {
            const button = element("button")
            const {number, white} = position.history[moment.ply]
            button.append(element("b", `${number}${white ? "." : "..."} ${moment.san}`), element("span", `${moment.label}: see why`))
            button.onclick = () => explainPast(moment.ply)
            return button
        }))
        if (!found.length) $("moment-list").textContent = "No real mistakes found. Try a stronger tutor."
    })
}

// --- Playing a line back -----------------------------------------------------

function playLine(frames, autoplay = true) {
    stopTimer()
    line = {frames, index: 0, timer: null}
    $("player").hidden = false
    drawFrame()
    if (autoplay) togglePlay()
    else if (frames.length > 1) step(1)
}

function drawFrame() {
    const {frames, index} = line
    const frame = frames[index]
    board.setPosition(frame.fen, true)
    drawMarks(frame.uci, frame.arrows)
    $("counter").textContent = `${index} of ${frames.length - 1}`
    $("caption").replaceChildren(element("strong", frame.san || "The position before the move"), ...frame.notes.map(note => element("div", note)))
    $("player").querySelector("[data-step=play]").textContent = line.timer ? "⏸ Pause" : "▶ Play"
    allowMoves()
}

function step(by) {
    line.index = Math.min(Math.max(line.index + by, 0), line.frames.length - 1)
    drawFrame()
}

/** Stay longer on a move that has more to read. */
function schedule() {
    const wait = 1300 + 1500 * line.frames[line.index].notes.length
    line.timer = setTimeout(() => {
        step(1)
        if (line.index === line.frames.length - 1) stopTimer()
        else schedule()
        drawFrame()
    }, wait)
}

function togglePlay() {
    if (line.timer) stopTimer()
    else {
        if (line.index === line.frames.length - 1) line.index = 0
        schedule()
    }
    drawFrame()
}

function stopTimer() {
    if (line?.timer) clearTimeout(line.timer)
    if (line) line.timer = null
}

function leaveLine() {
    if (!line) return
    stopTimer()
    line = null
    $("player").hidden = true
    $("lines").querySelectorAll(".on").forEach(button => button.classList.remove("on"))
    drawGame()
}

// --- The board ---------------------------------------------------------------

function drawMarks(move, arrows) {
    board.removeArrows()
    board.removeMarkers()
    if (move) for (const square of [move.slice(0, 2), move.slice(2, 4)]) board.addMarker(MARKER_TYPE.square, square)
    for (const [from, to] of arrows) board.addArrow(ARROW_TYPE.danger, from, to)
}

function turnBoard() {
    const black = game.student === "black"
    if (board.getOrientation() !== (black ? "b" : "w")) board.setOrientation(black ? "b" : "w")
    $("chance").classList.toggle("turned", black)
}

function drawChance(white) {
    $("chance").classList.toggle("unknown", white === null)
    const share = Math.round((white ?? 0.5) * 100)
    $("chance").firstElementChild.style.height = `${share}%`
    $("chance").setAttribute("aria-label", white === null ? "Winning chances: not checked yet" : `White's winning chances: ${share}%`)
}

function allowMoves() {
    const allowed = position && !busy && !line && !editing && !position.over && studentsTurn() && $("decision").hidden
    if (board.isMoveInputEnabled()) board.disableMoveInput()
    if (allowed) board.enableMoveInput(onMoveInput, position.turn === "white" ? "w" : "b")
}

function onMoveInput(event) {
    const options = position.legal.filter(move => move.startsWith(event.squareFrom))
    const clearDots = () => { board.removeMarkers(MARKER_TYPE.dot); board.removeMarkers(MARKER_TYPE.bevel) }
    if (event.type === INPUT_EVENT_TYPE.moveInputStarted) {
        clearDots()
        for (const move of options) {
            const to = move.slice(2, 4)
            board.addMarker(board.getPiece(to) ? MARKER_TYPE.bevel : MARKER_TYPE.dot, to)
        }
        return options.length > 0
    }
    if (event.type === INPUT_EVENT_TYPE.validateMoveInput) {
        return options.some(move => move.slice(2, 4) === event.squareTo)
    }
    if (event.type === INPUT_EVENT_TYPE.moveInputCanceled) clearDots()
    if (event.type === INPUT_EVENT_TYPE.moveInputFinished) {
        clearDots()
        if (!event.legalMove) return
        const matches = options.filter(move => move.slice(2, 4) === event.squareTo)
        // Wait a moment, because the board is still finishing its own drawing.
        setTimeout(() => matches.length > 1 ? promote(event.squareTo, matches) : studentMoves(matches[0]))
    }
}

function promote(square, matches) {
    board.showPromotionDialog(square, position.turn === "white" ? "w" : "b", result => {
        if (result.piece) studentMoves(matches.find(move => move.endsWith(result.piece.charAt(1))))
        else drawGame()
    })
}

// --- Setting up a position ---------------------------------------------------

let brush = "wp"

function buildPalette() {
    const pieces = ["w", "b"].flatMap(color => [..."kqrbnp"].map(kind => color + kind))
    $("palette").replaceChildren(...[...pieces, null].map(piece => {
        const button = element("button", piece ? "" : "Erase")
        button.type = "button"
        button.role = "radio"
        if (piece) {
            button.ariaLabel = piece
            button.innerHTML = `<svg viewBox="0 0 40 40"><use href="${ASSETS}pieces/standard.svg#${piece}"/></svg>`
        } else button.className = "eraser"
        button.onclick = () => {
            brush = piece
            for (const other of $("palette").children) other.ariaChecked = other === button
        }
        button.ariaChecked = piece === brush
        return button
    }))
}

function openEditor() {
    leaveLine()
    task++  // drop anything still on its way
    busy = false
    editing = true
    hideLesson()
    $("editor").hidden = false
    $("history").hidden = true
    $("editor-turn").value = position.fen.split(" ")[1]
    drawMarks(null, [])
    drawStatus("Set up a position")
    board.enableSquareSelect(POINTER_EVENTS.pointerdown, ({square}) => {
        if (!square) return
        board.setPiece(square, board.getPiece(square) === brush ? null : brush)
        describeEditor()
    })
    describeEditor()
}

function closeEditor() {
    editing = false
    $("editor").hidden = true
    $("history").hidden = false
    board.disableSquareSelect(POINTER_EVENTS.pointerdown)
}

/** Write the board as a FEN. Castling is allowed where king and rook are at home. */
function describeEditor() {
    const at = (square, piece) => board.getPiece(square) === piece
    const castling = [
        at("e1", "wk") && at("h1", "wr") && "K", at("e1", "wk") && at("a1", "wr") && "Q",
        at("e8", "bk") && at("h8", "br") && "k", at("e8", "bk") && at("a8", "br") && "q",
    ].filter(Boolean).join("")
    $("editor-fen").value = `${board.getPosition()} ${$("editor-turn").value} ${castling || "-"} - 0 1`
}

$("editor").onsubmit = event => {
    event.preventDefault()
    run(async current => {
        const start = $("editor-fen").value.trim()
        await api("position", {start})  // complain before the old game is replaced
        if (!current()) return
        closeEditor()
        await startGame({start, moves: [], student: "both"})
        if (!position.over) await suggest()
    })
}
$("editor-cancel").onclick = () => { closeEditor(); $("error").hidden = true; drawGame(); resumeTutor() }
$("editor-start").onclick = () => { board.setPosition(START); describeEditor() }
$("editor-clear").onclick = () => { board.setPosition("8/8/8/8/8/8/8/8"); describeEditor() }
$("editor-turn").onchange = describeEditor
$("editor-fen").oninput = event => {
    const [pieces, turn] = event.target.value.trim().split(/\s+/)
    if (pieces.split("/").length !== 8) return
    board.setPosition(pieces)
    if (turn === "w" || turn === "b") $("editor-turn").value = turn
}

// --- Buttons -----------------------------------------------------------------

$("new-game").onclick = () => {
    $("new-student").value = game.student
    $("new-level").value = game.level
    $("new-here").checked = false
    $("new-game-dialog").returnValue = ""
    $("new-game-dialog").showModal()
}
$("new-game-dialog").onclose = () => {
    if ($("new-game-dialog").returnValue !== "start") return
    const start = $("new-here").checked ? (editing ? $("editor-fen").value : line ? line.frames[line.index].fen : position.fen) : START
    if (editing) closeEditor()
    startGame({start, moves: [], student: $("new-student").value, level: $("new-level").value})
}
$("set-up").onclick = () => editing || openEditor()
$("review").onclick = reviewGame
$("hint").onclick = suggest
$("undo").onclick = takeBack
$("retry").onclick = takeBack
$("carry-on").onclick = () => {
    $("decision").hidden = true
    leaveLine()
    // The model may still be writing about this move. Its answer is no longer needed.
    run(tutorMoves)
    $("lesson-source").textContent = ""
}
$("coach").onchange = event => {
    game.coach = event.target.checked
    localStorage.setItem("chessai", JSON.stringify(game))
}
$("leave-line").onclick = () => { leaveLine(); resumeTutor() }
$("player").onclick = event => {
    const action = event.target.dataset.step
    if (!action) return
    if (action === "play") return togglePlay()
    stopTimer()
    step({first: -Infinity, back: -1, next: 1}[action])
}
document.addEventListener("keydown", event => {
    if (!line || event.target.matches("input, select")) return
    if (event.key === "ArrowLeft") { stopTimer(); step(-1) }
    if (event.key === "ArrowRight") { stopTimer(); step(1) }
    if (event.key === "Escape") { leaveLine(); resumeTutor() }
})

// --- Small helpers -----------------------------------------------------------

function element(tag, text = "") {
    const made = document.createElement(tag)
    made.textContent = text
    return made
}

const paragraphs = text => text.split(/\n\s*\n/).map(part => element("p", part))
const setText = text => $("lesson-text").replaceChildren(...paragraphs(text))

// --- Start -------------------------------------------------------------------

run(async current => {
    const {levels} = await api("config")
    $("new-level").replaceChildren(...levels.map(level => element("option", level)))
    $("coach").checked = game.coach
    buildPalette()
    drawChance(null)
    turnBoard()
    await refresh(current).catch(() => {
        game = {...game, start: START, moves: []}  // the saved game was unreadable
        return refresh(current)
    })
    await tutorMoves(current)
})
