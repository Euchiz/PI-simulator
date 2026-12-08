#!/usr/bin/env bash
# Install the `lab` CLI by symlinking bin/ onto your PATH. Data lives in $LAB_HOME, not here.
set -euo pipefail
SELF="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
DEST="${1:-$HOME/.local/bin}"
mkdir -p "$DEST"
n=0
for f in "$SELF"/bin/*; do
  [ -f "$f" ] || continue
  [[ "$f" == *.py ]] && continue   # modules are imported beside the symlinked commands
  chmod +x "$f"
  ln -sf "$f" "$DEST/$(basename "$f")"
  n=$((n+1))
done
echo "linked $n commands -> $DEST"
case ":$PATH:" in
  *":$DEST:"*) ;;
  *) echo "NOTE: $DEST is not on your PATH. Add:  export PATH=\"$DEST:\$PATH\"" ;;
esac
# user-level skills (available from EVERY project dir, like the SessionStart hook)
if [ -d "$SELF/skills" ]; then
  for d in "$SELF"/skills/*/; do
    n="$(basename "$d")"
    for root in "$HOME/.claude/skills" "$HOME/.agents/skills"; do
      mkdir -p "$root"
      target="$root/$n"
      if [[ ! -e "$target" && ! -L "$target" ]]; then
        ln -s "${d%/}" "$target"
      elif [[ -d "$target" && ! -L "$target" ]]; then
        # Existing installations can have a copied entrypoint.
        if ! cmp -s "$d/SKILL.md" "$target/SKILL.md"; then
          cp "$d/SKILL.md" "$target/SKILL.md"
        fi
      elif [[ ! "$target" -ef "$d" ]]; then
        echo "Existing skill at $target points elsewhere. Check it before installing $n." >&2
        exit 1
      fi
      echo "installed skill: $target"
    done
  done
fi

echo
echo "next:"
echo "  lab init ~/lab                 # create the blackboard"
echo "  export LAB_HOME=~/lab          # add to your shell rc"
echo "  lab register <name> [path]     # one per session"
echo "  lab help"
