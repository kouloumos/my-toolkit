#!/bin/sh

# Configuration
DOWNLOAD_DIR="${TORRENT_DOWNLOAD_DIR:-$HOME/Downloads/torrents}"
AUTO_SUBTITLES="${TORRENT_AUTO_SUBTITLES:-true}"
# Toolkit-owned transmission config dir. Its settings.json sets a seed ratio
# limit of 0, so transmission stops the torrent as soon as it completes and
# transmission-cli exits instead of seeding forever.
TRANSMISSION_CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/my-toolkit/transmission"

show_help() {
    cat << EOF
Usage: download-torrent.sh [OPTIONS] <torrent-file-or-magnet-link>

Downloads a torrent file using transmission-cli.

OPTIONS:
    -d, --dir <directory>       Download directory (default: $DOWNLOAD_DIR)
    -s, --subtitles             Automatically find subtitles after download (default: enabled)
    -S, --no-subtitles          Don't automatically find subtitles
    -w, --watch                 Watch download progress
    -h, --help                  Show this help message

EXAMPLES:
    download-torrent.sh movie.torrent
    download-torrent.sh -d ~/Videos "magnet:?xt=urn:btih:..."
    download-torrent.sh --no-subtitles movie.torrent

ENVIRONMENT VARIABLES:
    TORRENT_DOWNLOAD_DIR        Default download directory
    TORRENT_AUTO_SUBTITLES      Auto-find subtitles (true/false)

DEPENDENCIES:
    - transmission-cli          For downloading torrents
    - find-subtitles.py         For automatic subtitle discovery (optional)
EOF
}

check_dependencies() {
    if ! command -v transmission-cli >/dev/null 2>&1; then
        echo "Error: transmission-cli is not installed"
        echo "Install it with: nix-shell -p transmission"
        exit 1
    fi
}

find_video_files() {
    local dir="$1"
    find "$dir" -type f \( -iname "*.mkv" -o -iname "*.mp4" -o -iname "*.avi" -o -iname "*.mov" -o -iname "*.wmv" -o -iname "*.flv" -o -iname "*.webm" \) 2>/dev/null
}

write_transmission_settings() {
    mkdir -p "$TRANSMISSION_CONFIG_DIR"
    # Drop per-torrent state from earlier runs. If transmission remembers a
    # torrent as complete it treats the start as a manual restart and disables
    # the seed ratio ("Restarted manually -- disabling its seed ratio"), so it
    # would seed forever. Without it, data on disk is re-verified (partial
    # pieces are kept), the torrent completes, and the ratio stops it.
    rm -rf "$TRANSMISSION_CONFIG_DIR/resume" "$TRANSMISSION_CONFIG_DIR/torrents"
    # Rewritten on every run: transmission-cli saves its full settings on exit,
    # and this keeps the no-seeding keys authoritative.
    cat > "$TRANSMISSION_CONFIG_DIR/settings.json" << EOF
{
    "ratio-limit-enabled": true,
    "ratio-limit": 0
}
EOF
}

download_torrent() {
    local torrent="$1"
    local download_dir="$2"
    local watch="$3"

    echo "Starting torrent download..."
    echo "Download directory: $download_dir"
    echo "Torrent: $torrent"
    echo ""

    # Create download directory if it doesn't exist
    mkdir -p "$download_dir"

    write_transmission_settings

    # Finish hook: transmission runs it on completion with the torrent's exact
    # location in TR_TORRENT_DIR / TR_TORRENT_NAME.
    local hook path_file
    hook=$(mktemp) || return 1
    path_file=$(mktemp) || { rm -f "$hook"; return 1; }
    cat > "$hook" << EOF
#!/bin/sh
printf '%s/%s\n' "\$TR_TORRENT_DIR" "\$TR_TORRENT_NAME" > "$path_file"
EOF
    chmod +x "$hook"

    # Build transmission-cli command
    local cmd="transmission-cli"
    cmd="$cmd -g \"$TRANSMISSION_CONFIG_DIR\""
    cmd="$cmd -w \"$download_dir\""
    cmd="$cmd -f \"$hook\""

    if [ "$watch" = "false" ]; then
        cmd="$cmd -D"  # Run in background without progress display
    fi

    cmd="$cmd \"$torrent\""

    # Execute download. transmission-cli exits 0 both when the seed ratio stops
    # the finished torrent and when it is interrupted (Ctrl+C), so completion is
    # decided by whether the finish hook ran.
    eval "$cmd"
    local cli_exit=$?
    local finished_path
    finished_path=$(cat "$path_file" 2>/dev/null)
    rm -f "$hook" "$path_file"

    if [ "$cli_exit" -eq 0 ] && [ -n "$finished_path" ]; then
        echo ""
        echo "Download completed successfully!"
        echo "TORRENT_DOWNLOAD_PATH=$finished_path"
        DOWNLOADED_PATH="$finished_path"
        return 0
    else
        echo ""
        echo "Download did not complete."
        return 1
    fi
}

auto_find_subtitles() {
    local download_dir="$1"

    echo ""
    echo "Searching for video files..."

    local video_files
    video_files=$(find_video_files "$download_dir")

    if [ -z "$video_files" ]; then
        echo "No video files found in download directory"
        return 0
    fi

    local video_count
    video_count=$(echo "$video_files" | wc -l)
    echo "Found $video_count video file(s)"

    # Check if find-subtitles.py is available
    if command -v my-toolkit >/dev/null 2>&1; then
        echo "Automatically searching for subtitles..."
        echo ""

        echo "$video_files" | while IFS= read -r video_file; do
            echo "Processing: $(basename "$video_file")"
            my-toolkit find-subtitles "$video_file"
            echo ""
        done
    else
        echo "Note: my-toolkit command not found, skipping automatic subtitle search"
        echo "You can manually search for subtitles using: my-toolkit find-subtitles <video-file>"
    fi
}

main() {
    local torrent=""
    local download_dir="$DOWNLOAD_DIR"
    local auto_subs="$AUTO_SUBTITLES"
    local watch="false"

    # Parse arguments
    while [ $# -gt 0 ]; do
        case "$1" in
            -h|--help)
                show_help
                exit 0
                ;;
            -d|--dir)
                download_dir="$2"
                shift 2
                ;;
            -s|--subtitles)
                auto_subs="true"
                shift
                ;;
            -S|--no-subtitles)
                auto_subs="false"
                shift
                ;;
            -w|--watch)
                watch="true"
                shift
                ;;
            -*)
                echo "Error: Unknown option: $1"
                echo "Use --help for usage information"
                exit 1
                ;;
            *)
                torrent="$1"
                shift
                ;;
        esac
    done

    # Validate input
    if [ -z "$torrent" ]; then
        echo "Error: No torrent file or magnet link provided"
        echo "Use --help for usage information"
        exit 1
    fi

    # Check if torrent file exists (skip check for magnet links and URLs)
    case "$torrent" in
        magnet:*|http://*|https://*)
            # Magnet links and URLs are handled by transmission-cli directly
            ;;
        *)
            if [ ! -f "$torrent" ]; then
                echo "Error: Torrent file not found: $torrent"
                exit 1
            fi
            ;;
    esac

    # Check dependencies
    check_dependencies

    # Run directly (not in a pipeline) so its exit status is what we test and
    # DOWNLOADED_PATH, set on success, is visible here.
    if download_torrent "$torrent" "$download_dir" "$watch"; then
        if [ "$auto_subs" = "true" ]; then
            auto_find_subtitles "$DOWNLOADED_PATH"
        fi
        exit 0
    else
        exit 1
    fi
}

main "$@"
