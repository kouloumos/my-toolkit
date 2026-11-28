# nix/mk-toolkit.nix
{ pkgs, manifest }:

let
  lib = pkgs.lib;

  # Interim Python environment (a later task replaces this with buildPythonApplication).
  # Always built via the flake's pinned nixpkgs, where subliminal is not broken.
  pythonEnv = pkgs.python313.withPackages (ps: with ps; [
    requests python-docx subliminal certifi
    bleak pillow   # thermal-print (mxw01.py)
  ]);

  # Directory holding the shared Python modules + all entry scripts.
  pythonSrc = pkgs.runCommand "my-toolkit-pysrc" { } ''
    mkdir -p $out
    cp ${./../python_scripts}/*.py $out/
  '';

  # Build one derivation for a shell tool.
  # bashOptions = [] preserves the original #!/bin/sh runtime behavior: these
  # scripts predate strict mode and rely on unset positionals (e.g. bare $1 for
  # the "no args -> show help" pattern) and non-zero exit codes mid-flow.
  # shellcheck still runs at build time (it is independent of bashOptions).
  # Deliberately hardening the scripts for `set -euo pipefail` is a follow-up.
  mkShellTool = name: e:
    pkgs.writeShellApplication {
      inherit name;
      runtimeInputs = e.runtimeInputs pkgs;
      bashOptions = [ ];
      text = builtins.readFile e.src;
    };

  # Build one derivation for a python tool (interim wrapper).
  mkPythonTool = name: e:
    pkgs.writeShellApplication {
      inherit name;
      runtimeInputs = e.runtimeInputs pkgs;
      text = ''
        export PYTHONPATH="${pythonSrc}''${PYTHONPATH:+:$PYTHONPATH}"
        exec ${pythonEnv}/bin/python3 "${pythonSrc}/${baseNameOf (toString e.src)}" "$@"
      '';
    };

  mkTool = name: e:
    if e.lang == "shell" then mkShellTool name e
    else if e.lang == "python" then mkPythonTool name e
    else throw "tools.nix: unknown lang '${e.lang}' for '${name}'";

  tools = lib.mapAttrs mkTool manifest;

  names = lib.concatStringsSep " " (lib.attrNames manifest);

  dispatcher = pkgs.writeShellApplication {
    name = "my-toolkit";
    runtimeInputs = [ pkgs.coreutils ];   # dirname/readlink/pwd used by the router
    text = builtins.replaceStrings [ "@NAMES@" ] [ names ]
      (builtins.readFile ./dispatcher.sh);
  };

  package = pkgs.symlinkJoin {
    name = "my-toolkit";
    paths = (lib.attrValues tools) ++ [ dispatcher ];
    nativeBuildInputs = [ pkgs.makeWrapper ];
    postBuild = ''
      # git-style self-reference: every command (and the dispatcher) can call any
      # sibling by bare name because the toolkit's own bin/ is on PATH.
      for f in $out/bin/*; do
        wrapProgram "$f" --prefix PATH : "$out/bin"
      done
    '';
  };
in
{
  inherit tools pythonEnv package dispatcher;
}
