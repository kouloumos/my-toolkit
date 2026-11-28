# tools.nix — SINGLE SOURCE OF TRUTH for every my-toolkit command.
# Adding a command = adding an entry here + dropping in the script. Nothing else.
{
  # ---- shell commands ----
  video2gif = {
    lang = "shell";
    src = ./shell_scripts/video2gif.sh;
    runtimeInputs = p: [ p.ffmpeg ];
    app = true;
    summary = "Convert a video to a GIF";
  };
  merge-videos = {
    lang = "shell";
    src = ./shell_scripts/merge_videos.sh;
    runtimeInputs = p: [ p.ffmpeg ];
    app = true;
    summary = "Concatenate multiple videos into one";
  };
  upload-to-remarkable = {
    lang = "shell";
    src = ./shell_scripts/upload_to_remarkable.sh;
    runtimeInputs = p: [ ];
    app = true;
    summary = "Upload a document to a reMarkable tablet";
  };
  download-torrent = {
    lang = "shell";
    src = ./shell_scripts/download-torrent.sh;
    runtimeInputs = p: [ (if p ? transmission_3 then p.transmission_3 else p.transmission) ];
    app = false;
    summary = "Download a torrent by file or magnet link";
  };

  # ---- service scripts (shell; not user-facing apps) ----
  media-renamer = {
    lang = "shell";
    src = ./systemd_services/media-renamer.sh;
    runtimeInputs = p: [ p.inotify-tools ];
    app = false;
    backsService = true;
    summary = "Media library renamer service";
  };
  ebook-organizer = {
    lang = "shell";
    src = ./systemd_services/ebook-organizer.sh;
    runtimeInputs = p: [ p.procps p.dbus p.glib ];
    app = false;
    backsService = true;
    summary = "Ebook organizer service";
  };

  # ---- python commands (interim: wrapped via pythonEnv; a later task swaps to buildPythonApplication) ----
  torrent = {
    lang = "python";
    src = ./python_scripts/torrent.py;
    runtimeInputs = p: [ p.bubblewrap p.vlc (if p ? transmission_3 then p.transmission_3 else p.transmission) ];
    app = true;
    summary = "Search and download movies via YTS";
  };
  proxy-setup = {
    lang = "python";
    src = ./python_scripts/proxy-setup.py;
    runtimeInputs = p: [ p.squid ];
    app = true;
    summary = "Configure the residential proxy";
  };
  find-subtitles = {
    lang = "python";
    src = ./python_scripts/find-subtitles.py;
    runtimeInputs = p: [ ];
    app = true;
    summary = "Find and download subtitles for a video";
  };
  book-downloader = {
    lang = "python";
    src = ./python_scripts/book-downloader.py;
    runtimeInputs = p: [ ];
    app = true;
    summary = "Download books";
  };
  txt-to-docx = {
    lang = "python";
    src = ./python_scripts/txt-to-docx.py;
    runtimeInputs = p: [ ];
    app = true;
    summary = "Convert a text file to .docx";
  };
  thermal-print = {
    lang = "python";
    src = ./python_scripts/thermal-print.py;
    runtimeInputs = p: [ p.bluez p.systemd ];   # bluetoothctl, busctl: force the LE connection
    app = true;
    summary = "Print an image on the MXW01 Bluetooth thermal printer";
  };
  health-check = {
    lang = "python";
    src = ./python_scripts/health-check.py;
    runtimeInputs = p: [ ];
    app = true;
    summary = "Run toolkit health checks";
  };
  worktree = {
    lang = "python";
    src = ./python_scripts/worktree.py;
    runtimeInputs = p: [ p.git p.wl-clipboard ];
    app = true;
    summary = "Manage git worktrees";
  };
  wt = {
    lang = "python";
    src = ./python_scripts/wt.py;
    runtimeInputs = p: [ p.git p.fzf p.wl-clipboard ];
    app = true;
    summary = "Interactive worktree project picker";
  };
}
