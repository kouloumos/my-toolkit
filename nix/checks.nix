# nix/checks.nix
{ pkgs, manifest, package }:

let
  lib = pkgs.lib;

  # Markers that mean the tool did not merely exit non-zero, but actually failed to run.
  # Deliberately NOT matching "no such file or directory": the Python interpreter/scripts
  # are guaranteed store paths (a missing module shows as ModuleNotFoundError), and some
  # tools (e.g. video2gif, which lacks --help handling) pass "--help" to ffmpeg as a
  # filename and legitimately print that string — it would be a false positive.
  fatalGrep = "unbound variable|command not found|" +
              "modulenotfounderror|importerror|traceback \\(most recent";

  smoke = lib.mapAttrs' (name: _:
    lib.nameValuePair "smoke-${name}" (
      pkgs.runCommand "smoke-${name}" { } ''
        output=$(timeout 30 ${package}/bin/${name} --help 2>&1 || true)
        if printf '%s' "$output" | grep -qiE '${fatalGrep}'; then
          echo "FAIL: '${name} --help' produced a fatal error (missing dep/interpreter or crash):"
          printf '%s\n' "$output"
          exit 1
        fi
        touch $out
      ''
    )) manifest;

  dispatch = lib.mapAttrs' (name: _:
    lib.nameValuePair "dispatch-${name}" (
      pkgs.runCommand "dispatch-${name}" { } ''
        output=$(timeout 30 ${package}/bin/my-toolkit ${name} --help 2>&1 || true)
        if printf '%s' "$output" | grep -qiE 'unknown command|${fatalGrep}'; then
          echo "FAIL: 'my-toolkit ${name}' did not route/resolve or crashed:"
          printf '%s\n' "$output"
          exit 1
        fi
        touch $out
      ''
    )) manifest;

  coverage = {
    manifest-coverage = pkgs.runCommand "manifest-coverage" { } ''
      missing=""
      for n in ${lib.concatStringsSep " " (lib.attrNames manifest)}; do
        [ -x "${package}/bin/$n" ] || missing="$missing $n"
      done
      if [ -n "$missing" ]; then
        echo "FAIL: manifest commands with no built binary:$missing"; exit 1
      fi
      touch $out
    '';
  };
in
smoke // dispatch // coverage
