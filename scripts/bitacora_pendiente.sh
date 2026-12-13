#!/usr/bin/env bash
# Lista lo que falta registrar en las bitacoras (docs/Bitacoras/).
#
#   bash scripts/bitacora_pendiente.sh            lista commits y archivos pendientes
#   bash scripts/bitacora_pendiente.sh --marcar   guarda HEAD y el estado actual como "ya registrado"
#   bash scripts/bitacora_pendiente.sh --hook     modo hook Stop: pide a Claude invocar al agente "bitacora"
#
# La marca vive en docs/Bitacoras/Bitácora conjunta.md:
#   <!-- bitacora:ultimo-commit=<hash> arbol=<huella> -->
# Se ignoran los cambios dentro de docs/Bitacoras/ (son las propias bitacoras).

cd "$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
ARCHIVO="docs/Bitacoras/Bitácora conjunta.md"
EXCLUIR=(':(exclude)docs/Bitacoras' ':(exclude)__pycache__')

huella() {
  git status --porcelain -- . "${EXCLUIR[@]}" 2>/dev/null | cut -c4- | git hash-object --stdin
}

marca_commit() { sed -n 's/.*bitacora:ultimo-commit=\([^ ]*\) .*/\1/p' "$ARCHIVO" 2>/dev/null | head -1; }
marca_arbol()  { sed -n 's/.*arbol=\([^ ]*\) .*/\1/p' "$ARCHIVO" 2>/dev/null | head -1; }

if [ "$1" = "--marcar" ]; then
  [ -f "$ARCHIVO" ] || { echo "No existe $ARCHIVO"; exit 1; }
  nuevo="<!-- bitacora:ultimo-commit=$(git rev-parse --short HEAD) arbol=$(huella) (lo actualiza scripts/bitacora_pendiente.sh --marcar; no editar a mano) -->"
  sed -i "s|<!-- bitacora:ultimo-commit=.*-->|$nuevo|" "$ARCHIVO"
  echo "Marca actualizada: $(marca_commit) / $(marca_arbol)"
  exit 0
fi

ultimo="$(marca_commit)"
arbol="$(marca_arbol)"
commits=""
if [ -n "$ultimo" ] && [ "$ultimo" != "SIN_MARCAR" ] && git cat-file -e "$ultimo^{commit}" 2>/dev/null; then
  commits="$(git log --format='%h %ad %an: %s' --date=short "$ultimo"..HEAD -- . "${EXCLUIR[@]}")"
else
  commits="(sin marca valida: revisar el historial completo con git log --since=2026-08-21)"
fi
cambios=""
if [ "$(huella)" != "$arbol" ]; then
  cambios="$(git status --short -- . "${EXCLUIR[@]}")"
fi

if [ -z "$commits" ] && [ -z "$cambios" ]; then
  [ "$1" = "--hook" ] || echo "Bitacoras al dia."
  exit 0
fi

if [ "$1" = "--hook" ]; then
  # Evita el bucle: si Claude ya fue reactivado por este hook, no insiste.
  if grep -q '"stop_hook_active" *: *true' 2>/dev/null < /dev/stdin; then exit 0; fi
  echo '{"decision":"block","reason":"Hay cambios sin registrar en las bitacoras (docs/Bitacoras/). Invoca el subagente bitacora para actualizarlas antes de dar la tarea por terminada; el detalle sale de: bash scripts/bitacora_pendiente.sh"}'
  exit 0
fi

echo "== Commits posteriores a la ultima marca ($ultimo) =="
[ -n "$commits" ] && echo "$commits" || echo "(ninguno)"
echo
echo "== Cambios sin commit (fuera de docs/Bitacoras/) =="
[ -n "$cambios" ] && echo "$cambios" || echo "(ninguno)"
