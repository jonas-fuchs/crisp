#!/usr/bin/env bash
#
# CRISP — Coding Research Infrastructure for Scientific Python
# Dual-target installer for GitHub Copilot and Antigravity.
#
# Usage:
#   ./scripts/install.sh [options]
#
# Options:
#   --target <copilot|agy|all>  Which system(s) to install for (default: all)
#   --link                      Symlink portable files/dirs instead of copying
#   --backup                    Backup existing Copilot files before overwriting
#   --hook                      Install .git/hooks/post-merge to auto-sync Antigravity on git pull
#   --check                     Validate CRISP rules, agents, skills, and plugin.json (no writes)
#   --dry-run                   Show what would happen without modifying files
#   --uninstall                 Remove installed customizations for the selected target(s)
#   --copilot-dir <path>        Override Copilot target (default: $CRISP_COPILOT_TARGET or ~/.copilot)
#   --agy-dir <path>            Override Antigravity target (default: $CRISP_AGY_TARGET or ~/.gemini/config/plugins/crisp)
#   -h, --help                  Show this help message
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COPILOT_TARGET="${CRISP_COPILOT_TARGET:-${CRISP_TARGET:-$HOME/.copilot}}"
AGY_TARGET="${CRISP_AGY_TARGET:-$HOME/.gemini/config/plugins/crisp}"

TARGET="all"
DRY_RUN=false
BACKUP=false
LINK=false
UNINSTALL=false
CHECK_ONLY=false
INSTALL_HOOK=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --target)
            [[ $# -ge 2 ]] || { echo "Missing value for --target" >&2; exit 1; }
            TARGET="$2"
            shift 2
            ;;
        --target=*)
            TARGET="${1#*=}"
            shift
            ;;
        --copilot-dir)
            [[ $# -ge 2 ]] || { echo "Missing value for --copilot-dir" >&2; exit 1; }
            COPILOT_TARGET="$2"
            shift 2
            ;;
        --agy-dir)
            [[ $# -ge 2 ]] || { echo "Missing value for --agy-dir" >&2; exit 1; }
            AGY_TARGET="$2"
            shift 2
            ;;
        --dry-run)    DRY_RUN=true; shift ;;
        --backup)     BACKUP=true; shift ;;
        --link)       LINK=true; shift ;;
        --hook)       INSTALL_HOOK=true; shift ;;
        --check)      CHECK_ONLY=true; shift ;;
        --uninstall)  UNINSTALL=true; shift ;;
        --help|-h)
            grep '^#' "$0" | sed 's/^# \?//'
            exit 0
            ;;
        *)
            echo "Unknown flag: $1" >&2
            echo "Run with --help for usage." >&2
            exit 1
            ;;
    esac
done

case "$TARGET" in
    copilot|agy|all) ;;
    *)
        echo "Invalid --target '$TARGET' (expected: copilot, agy, or all)" >&2
        exit 1
        ;;
esac

if $CHECK_ONLY; then
    exec python3 "$SCRIPT_DIR/sync_agy.py" --source-dir "$SOURCE_DIR" --check
fi

discover_copilot_files() {
    (
        cd "$SOURCE_DIR"
        for dir in instructions agents skills templates; do
            [[ -d "$dir" ]] || continue
            find "$dir" -type f ! -name '*.pyc' ! -path '*/__pycache__/*' | sort
        done
    )
}

same_dir() {
    local a="$1" b="$2"
    [[ -e "$a" && -e "$b" ]] || return 1
    [[ "$(cd "$a" && pwd -P)" == "$(cd "$b" && pwd -P)" ]]
}

install_copilot() {
    if same_dir "$SOURCE_DIR" "$COPILOT_TARGET"; then
        echo "Copilot target ($COPILOT_TARGET) is the CRISP source checkout itself — already active."
        return 0
    fi

    if $UNINSTALL; then
        echo "Uninstalling CRISP Copilot customizations from $COPILOT_TARGET ..."
        while IFS= read -r rel; do
            target="$COPILOT_TARGET/$rel"
            if [[ -e "$target" || -L "$target" ]]; then
                if $DRY_RUN; then
                    echo "  [dry-run] rm $target"
                else
                    rm -f "$target"
                    rmdir "$(dirname "$target")" 2>/dev/null || true
                fi
            fi
        done < <(discover_copilot_files)
        echo "Done (copilot uninstall)."
        return 0
    fi

    local installed=0
    echo "Installing CRISP Copilot customizations -> $COPILOT_TARGET ($($LINK && echo symlink || echo copy) mode)..."
    while IFS= read -r rel; do
        src="$SOURCE_DIR/$rel"
        dst="$COPILOT_TARGET/$rel"

        if $BACKUP && [[ -e "$dst" && ! -L "$dst" ]] && ! $DRY_RUN; then
            backup="${dst}.bak.$(date +%Y%m%d%H%M%S)"
            cp "$dst" "$backup"
            echo "  backup: $dst -> $backup"
        fi

        if ! $DRY_RUN; then
            mkdir -p "$(dirname "$dst")"
        fi

        if $LINK; then
            if $DRY_RUN; then
                echo "  [dry-run] ln -sf $src $dst"
            else
                ln -sf "$src" "$dst"
            fi
        else
            if $DRY_RUN; then
                echo "  [dry-run] cp $src $dst"
            else
                cp "$src" "$dst"
            fi
        fi
        ((installed++)) || true
    done < <(discover_copilot_files)

    echo "Done (copilot): $installed files $($LINK && echo linked || echo copied)."
}

install_agy() {
    local py_args=(
        "--source-dir" "$SOURCE_DIR"
        "--target-dir" "$AGY_TARGET"
    )
    $LINK && py_args+=("--link")
    $DRY_RUN && py_args+=("--dry-run")
    $UNINSTALL && py_args+=("--uninstall")
    python3 "$SCRIPT_DIR/sync_agy.py" "${py_args[@]}"
}

install_git_hook() {
    local git_dir="$SOURCE_DIR/.git"
    if [[ ! -d "$git_dir" ]]; then
        echo "WARN: $SOURCE_DIR is not a git repository; skipping --hook." >&2
        return 0
    fi

    local hook_path="$git_dir/hooks/post-merge"
    local mode_flag=""
    $LINK && mode_flag="--link"

    if $UNINSTALL; then
        if [[ -f "$hook_path" ]] && grep -q 'CRISP_AUTO_SYNC' "$hook_path"; then
            if $DRY_RUN; then
                echo "  [dry-run] rm $hook_path"
            else
                rm -f "$hook_path"
                echo "Removed CRISP post-merge hook ($hook_path)."
            fi
        fi
        return 0
    fi

    if $DRY_RUN; then
        echo "  [dry-run] write $hook_path (auto-sync Antigravity on git pull)"
        return 0
    fi

    cat > "$hook_path" <<EOF
#!/usr/bin/env bash
# CRISP_AUTO_SYNC — keep Antigravity CRISP plugin synced after git pull.
set -euo pipefail
"\$(git rev-parse --show-toplevel)/scripts/install.sh" --target agy ${mode_flag} --agy-dir "$AGY_TARGET"
EOF
    chmod +x "$hook_path"
    echo "Installed git post-merge hook -> $hook_path"
}

if [[ "$TARGET" == "copilot" || "$TARGET" == "all" ]]; then
    install_copilot
fi

if [[ "$TARGET" == "agy" || "$TARGET" == "all" ]]; then
    install_agy
fi

if $INSTALL_HOOK; then
    install_git_hook
fi

$DRY_RUN && echo "(dry run — nothing was actually changed)" || true
