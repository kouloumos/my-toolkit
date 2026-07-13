{ pkgs ? import <nixpkgs> {} }:

let
  # Define dependencies once in a variable we can reference later
  dependencies = with pkgs; [
    ffmpeg
    # Use transmission_3 if available (unstable), otherwise transmission (stable)
    (if (builtins.hasAttr "transmission_3" pkgs) then transmission_3 else transmission)
    bubblewrap # for torrent-watch.py isolation
    vlc # for torrent-watch.py video playback
    cacert # SSL certificates for HTTPS requests
    git # for worktree.py
    wl-clipboard # for worktree.py clipboard support
    fzf # for wt.py interactive project picker
    squid # for residential-proxy service (marked insecure, to be replaced later)
    libnotify # for desktop notifications (claude session monitor)
    # Add other dependencies your scripts need
  ];

  # Create Python environment with required packages
  pythonEnv = pkgs.python313.withPackages (ps: with ps; [
    requests # for book-downloader.py
    python-docx # for txt-to-docx.py
    subliminal # for find-subtitles.py
    certifi # SSL certificates for Python requests
  ]);

  # Define script directories
  scriptDirs = [
    ./shell_scripts
    ./systemd_services
  ];

  # Convert scriptDirs to a shell-compatible string
  scriptDirsStr = pkgs.lib.concatStringsSep " " (map (dir: "\"${dir}\"") scriptDirs);

  # Create the my-toolkit command
  mytoolkit = pkgs.writeScriptBin "my-toolkit" ''
    #!${pkgs.bash}/bin/bash

    # Set SSL certificate paths for Python requests
    # Use certifi's certificate bundle which is included in the Python environment
    export SSL_CERT_FILE="${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt"
    export NIX_SSL_CERT_FILE="${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt"
    export REQUESTS_CA_BUNDLE="${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt"
    export CURL_CA_BUNDLE="${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt"

    # Check if we're in development mode
    if [ "''${MY_TOOLKIT_DEV_MODE:-}" = "1" ]; then
      # Development mode: use source files directly
      SCRIPT_DIRS=("./shell_scripts" "./systemd_services")
      PYTHON_SCRIPTS_DIR="./python_scripts"
    else
      # Production mode: use installed files
      SCRIPT_DIR="$(dirname "$(readlink -f "$0")")"
      PYTHON_SCRIPTS_DIR="$SCRIPT_DIR/../lib/python-scripts"
      # Define script directories
      SCRIPT_DIRS=(${scriptDirsStr})
    fi

    function list_scripts() {
      echo "Available scripts:"
      echo
      echo "Shell scripts:"
      for dir in "''${SCRIPT_DIRS[@]}"; do
        for script in "$dir"/*; do
          if [ -x "$script" ] && [ "$(basename "$script")" != "my-toolkit" ]; then
            echo "  $(basename "$script")"
          fi
        done
      done
      echo
      echo "Python scripts:"
      for script in "$PYTHON_SCRIPTS_DIR"/*.py; do
        if [ -f "$script" ]; then
          echo "  $(basename "$script" .py)"
        fi
      done
      echo
      echo "Systemd services:"
      if systemctl --user is-active media-renamer >/dev/null 2>&1; then
        echo "  media-renamer (active)"
      else
        echo "  media-renamer (inactive)"
      fi
      if systemctl --user is-active ebook-organizer >/dev/null 2>&1; then
        echo "  ebook-organizer (active)"
      else
        echo "  ebook-organizer (inactive)"
      fi
    }

    function run_script() {
      local script_name="$1"
      shift

      # Try shell script first
      for dir in "''${SCRIPT_DIRS[@]}"; do
        if [ -x "$dir/$script_name" ]; then
          exec "$dir/$script_name" "$@"
        fi
      done

      # Then try Python script
      if [ -f "$PYTHON_SCRIPTS_DIR/$script_name.py" ]; then
        exec ${pythonEnv}/bin/python3 "$PYTHON_SCRIPTS_DIR/$script_name.py" "$@"
      else
        echo "Error: Script '$script_name' not found"
        exit 1
      fi
    }

    # Main command handling
    if [ $# -eq 0 ]; then
      list_scripts
      exit 1
    fi

    case "$1" in
      list)
        list_scripts
        ;;
      *)
        run_script "$@"
        ;;
    esac
  '';
in
pkgs.stdenv.mkDerivation {
  name = "my-toolkit";
  version = "1.0.0";
  
  # Define runtime dependencies
  buildInputs = dependencies ++ [ pythonEnv ];
  
  # We need makeWrapper to ensure scripts can find dependencies
  nativeBuildInputs = [ pkgs.makeWrapper ];
  
  # No build needed
  dontBuild = true;
  
  # Skip the unpack phase
  dontUnpack = true;
  
  installPhase = ''
    mkdir -p $out/bin
    mkdir -p $out/lib/python-scripts
    
    # Copy all shell scripts and make them executable
    for dir in ${scriptDirsStr}; do
      for file in $(find $dir -type f -name "*.sh"); do
        script_name=$(basename $file .sh)
        cp $file $out/bin/$script_name
        chmod +x $out/bin/$script_name
        
        # Wrap the script with necessary runtime dependencies
        wrapProgram $out/bin/$script_name --prefix PATH : ${pkgs.lib.makeBinPath dependencies}
      done
    done

    # Copy Python scripts
    cp ${./python_scripts}/*.py $out/lib/python-scripts/

    # Create standalone wrappers for Python scripts
    for file in ${./python_scripts}/*.py; do
      script_name=$(basename $file .py)
      # Skip internal modules (like toolkit_utils)
      if [[ "$script_name" != "toolkit_utils" ]]; then
        cat > $out/bin/$script_name << EOF
#!/bin/sh
exec ${pythonEnv}/bin/python3 $out/lib/python-scripts/$script_name.py "\$@"
EOF
        chmod +x $out/bin/$script_name
        wrapProgram $out/bin/$script_name --prefix PATH : ${pkgs.lib.makeBinPath dependencies}
      fi
    done

    # Install my-toolkit command
    cp ${mytoolkit}/bin/my-toolkit $out/bin/
    chmod +x $out/bin/my-toolkit

    # Wrap the dispatcher so scripts it execs inherit the bundled runtime
    # dependencies (transmission-cli, vlc, bubblewrap, etc.). Without this,
    # child scripts only see the ambient PATH and fail to find their tools.
    wrapProgram $out/bin/my-toolkit --prefix PATH : ${pkgs.lib.makeBinPath dependencies}
  '';
  
  meta = with pkgs.lib; {
    description = "An opinionated collection of utility scripts";
    license = licenses.mit;
    platforms = platforms.linux;
    maintainers = [ "kouloumos" ];
  };
}