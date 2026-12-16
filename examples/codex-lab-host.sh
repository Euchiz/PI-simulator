# Interactive lab sessions share one Codex daemon on the active Slurm node.
if [[ $- == *i* ]]; then
    codex() {
        local lab_node
        if ! lab_node=$(python3 -I -c 'import json, sys; print(json.load(sys.stdin)["node"])' < "${LAB_HOME:-$HOME/lab}/host.json") || [[ -z $lab_node ]]; then
            printf '%s\n' 'Cannot read the active Codex host. Check lab node status.' >&2
            return 1
        fi
        if [[ $(hostname -s) != "${lab_node%%.*}" ]]; then
            printf 'Codex runs on %s. Run lab node enter first.\n' "$lab_node" >&2
            return 1
        fi
        command codex "$@"
    }
fi
