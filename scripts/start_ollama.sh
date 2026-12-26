# Used by setup.sh and start.sh. Starts Ollama if it isn't running yet.

ollama_answers() { curl -s -o /dev/null --max-time 2 "${OLLAMA_URL:-http://127.0.0.1:11434}"; }

start_ollama() {
  ollama_answers && return 0
  if [ -d /Applications/Ollama.app ]; then
    open -a Ollama
  elif command -v ollama >/dev/null; then
    nohup ollama serve >/dev/null 2>&1 &
  else
    return 1
  fi
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    ollama_answers && return 0
    sleep 1
  done
  return 1
}
